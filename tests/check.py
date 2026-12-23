"""Offline regression checks. Runs a real Mihomo with one local dummy HTTP upstream."""
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True


class LocalUpstream(BaseHTTPRequestHandler):
    def do_CONNECT(self):
        self.connection.settimeout(3)
        self.send_response(200)
        self.end_headers()
        self.handle_one_request()

    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length', '9')
        self.end_headers()
        self.wfile.write(b'proxy-ok!')

    def log_message(self, *_):
        pass


def request(addr, path):
    conn = http.client.HTTPConnection(addr, timeout=3)
    try:
        conn.request('GET', path)
        return conn.getresponse().status
    finally:
        conn.close()


def test():
    import server_init as si
    import deploy
    os.umask(0o077)
    base = Path.home()
    assert base in si.BASE.parents
    manifest = (ROOT/'mihomo/SHA256SUMS').read_text().splitlines()
    for line in manifest:
        sha, name = line.split('  ')
        si.verify(ROOT/name, sha)
    for label, n, sha, *_ in si.TARGETS.values():
        hashes = hashlib.sha256()
        for i in range(n):
            hashes.update((ROOT/'mihomo/dist'/f'mihomo-linux-{label}-v{si.MVER}.gz.{i:02d}').read_bytes())
        assert hashes.hexdigest() == sha
    print('PASS: both official release hashes and manifest')
    with tempfile.TemporaryFile() as buf:
        deploy.pack(buf, b'placeholder', '--nodes')
        buf.seek(0)
        with tarfile.open(fileobj=buf) as tar:
            for filename in ('codex/release.json', 'git/linux-64.lock', 'git/linux-aarch64.lock',
                             'tmux/gpu-tmux', 'codex/gpu-codex', 'git/gpu-git-id', 'tmux/tmux.conf',
                             'tmux/linux-64.lock', 'tmux/linux-aarch64.lock', 'bashrc/env.sh', 'bashrc/hook.sh'):
                assert tar.extractfile(filename).read() == (ROOT/filename).read_bytes()
            assert tar.getmember('input.private').mode == 0o600
            assert tar.extractfile('input.private').read() == b'placeholder'
            assert not any('.git' in n or '..' in n for n in tar.getnames())
    print('PASS: deploy payload and private permissions')
    with ThreadingHTTPServer(('127.0.0.1', 0), LocalUpstream) as upstream:
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        nodes = base/'sample.yml'
        nodes.write_text(json.dumps({'proxies': [{'type': 'http', 'server':'127.0.0.1',
                                       'name':'fixture', 'port':upstream.server_port}]}))
        si.PROBE = 'http://fixture.invalid/probe'

        def probe(c, url, *_):
            assert url == si.PROBE
            return subprocess.run(['curl','-q','--noproxy','','-fsS','--max-time','5',url],
                                  env=si.environment(c), capture_output=True).stdout == b'proxy-ok!'

        def run(*args):
            with mock.patch.object(sys, 'argv', ['gpu-init', *args]):
                si.main()

        try:
            with mock.patch.object(si, 'run_download', probe):
                run('install','--nodes',str(nodes),'--proxy-only')
                c = si.read_config()
                p = si.alive()
                assert p and si.control(c, '/version').get('version')
                assert request(c['external-controller'], '/version') == 401
                assert request(c['external-controller'], '/ui/') == 200
                assert request('127.0.0.1:'+str(c['mixed-port']), si.PROBE) == 407
                assert not si.CLI.exists()
                assert all(q.stat().st_mode & 0o077 == 0 for q in (si.CFG,si.ENV,si.LOG,si.DATA,si.BASE/'proxy.sh'))
                assert c['secret'] not in (base/'.bashrc').read_text()
                run('install','--proxy-only')
                assert p == si.alive()
                assert (base/'.bashrc').read_text().count((ROOT/'bashrc/hook.sh').read_text().strip()) == 1
                with socket.socket() as s:
                    s.bind(('127.0.0.1',0))
                    s.listen()
                    try:
                        run('install','--replace','--nodes',str(nodes),'--port',str(s.getsockname()[1]))
                    except si.Failure as exc:
                        assert '端口' in str(exc)
                    else:
                        raise AssertionError('port conflict missed')
                assert si.alive() and si.read_config() == c
                run('restart')
                assert si.alive() != p
                run('check')
            print('PASS: proxy, UI, auth, private files, re-run, port conflict rollback, restart')
            with mock.patch.object(si, 'run_download', return_value=False), \
                 mock.patch.object(si, 'install_codex') as install:
                try:
                    run('install')
                except si.Failure as exc:
                    assert 'GitHub' in str(exc)
                else:
                    raise AssertionError('probe failure ignored')
                install.assert_not_called()
            print('PASS: failed network check prevents Codex installation')
            try:
                si.install_codex(c, base, nodes)
            except si.Failure as exc:
                assert 'SHA-256' in str(exc)
            else:
                raise AssertionError('invalid archive accepted')
            print('PASS: tampered CLI archive rejected')
        finally:
            si.stop()
            upstream.shutdown()
            assert not si.alive()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        os.environ['HOME'] = folder
        test()

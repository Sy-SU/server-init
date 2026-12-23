#!/usr/bin/env python3
"""Upload a fixed allowlist over one SSH session. Never upload your worktree."""
import argparse
import getpass
import io
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent


def pack(out, source, kind):
    with tarfile.open(fileobj=out, mode='w|') as tar:
        files = ['install.sh', 'server_init.py', 'codex/release.json', 'codex/gpu-codex',
                 'git/gpu-git-id', 'tmux/tmux.conf', 'tmux/gpu-tmux', 'bashrc/env.sh', 'bashrc/hook.sh',
                 'git/linux-64.lock', 'git/linux-aarch64.lock', 'tmux/linux-64.lock', 'tmux/linux-aarch64.lock',
                 'mihomo/LICENSE', 'mihomo/LICENSE.metacubexd',
                 'mihomo/SHA256SUMS', 'mihomo/metacubexd-v1.281.1.tgz', 'mihomo/mihomo-src-v1.19.35.tar.gz']
        for name, count in [('amd64-compatible', 5), ('arm64', 4)]:
            files.extend(f'mihomo/dist/mihomo-linux-{name}-v1.19.35.gz.{i:02d}' for i in range(count))
        for item in files:
            path = HERE/item
            if path.is_symlink() or not path.is_file():
                raise ValueError('Missing or invalid file: ' + item)
            tar.add(str(path), arcname=item, recursive=False)
        if kind:
            private = tarfile.TarInfo('input.private')
            private.mode = 0o600
            private.size = len(source)
            tar.addfile(private, io.BytesIO(source))


def main():
    p = argparse.ArgumentParser(description='Deploy from macOS, Windows or Linux with OpenSSH.')
    p.add_argument('host', help='user@hostname or SSH alias')
    p.add_argument('-p', '--port', type=int)
    p.add_argument('-i', '--identity')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--nodes', type=Path, help='local YAML containing proxies')
    g.add_argument('--url-file', type=Path, help='local text file containing the HTTPS URL')
    g.add_argument('--reuse', action='store_true', help='use the stored profile on an existing machine')
    p.add_argument('--replace', action='store_true')
    p.add_argument('--proxy-only', action='store_true')
    p.add_argument('--no-rc', action='store_true')
    p.add_argument('--system-tools', '--tools', action='store_true')
    for component in ('codex', 'git', 'tmux'):
        p.add_argument('--skip-' + component, action='store_true')
    a = p.parse_args()
    if not shutil.which('ssh'):
        p.error('OpenSSH client required')
    if not a.host or a.host.startswith('-') or any(c.isspace() for c in a.host):
        p.error('use a single SSH destination')
    if a.reuse and a.replace:
        p.error('--reuse and --replace cannot be combined')
    ssh = ['ssh', '-T', '-o', 'ClearAllForwardings=yes', '-o', 'RemoteCommand=none',
           '-o', 'ServerAliveInterval=20', '-o', 'ServerAliveCountMax=4']
    if a.port is not None:
        ssh += ['-p', str(a.port)]
    if a.identity:
        ssh += ['-i', a.identity]
    opts = []
    data, kind = b'', ''
    if not a.reuse:
        if a.nodes:
            if not 0 < a.nodes.stat().st_size <= 16777216:
                p.error('invalid node file size')
            data, kind = a.nodes.read_bytes(), '--nodes'
        else:
            if a.url_file:
                url = a.url_file.read_text(encoding='utf-8-sig').strip()
            else:
                if not sys.stdin.isatty():
                    p.error('run interactively or provide --nodes / --url-file')
                url = getpass.getpass('Subscription URL (HTTPS, hidden)> ').strip()
            if not url.startswith('https://') or not urlsplit(url).hostname:
                p.error('HTTPS subscription required')
            data, kind = url.encode(), '--url-file'
        opts += [kind, 'input.private']
    for flag in ['replace', 'proxy-only', 'no-rc', 'system-tools', 'skip-codex', 'skip-git', 'skip-tmux']:
        if getattr(a, flag.replace('-', '_')):
            opts.append('--' + flag)
    remote = ('set -eu; umask 077; d=$(mktemp -d); '
              'trap \'rm -rf -- "$d"\' EXIT; '
              'tar -xf - -C "$d"; cd "$d"; bash install.sh ' + shlex.join(opts))
    print('Sending the bootstrap package over SSH...', flush=True)
    with subprocess.Popen(ssh + [a.host, remote], stdin=subprocess.PIPE) as proc:
        try:
            with proc.stdin:
                pack(proc.stdin, data, kind)
        except BrokenPipeError:
            pass
        rc = proc.wait()
    if rc:
        sys.exit(rc)
    print('Done. Open a new SSH terminal. Run gpu-init check and codex login --device-auth if needed.')


if __name__ == '__main__':
    main()

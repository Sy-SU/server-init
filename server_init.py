#!/usr/bin/env python3
"""Per-user proxy bootstrap for disposable Linux instances. Python 3.8+, no pip."""
import argparse
import fcntl
import getpass
import gzip
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import secrets
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
BASE = Path.home() / '.local/share/server-init'
BIN, DATA = BASE / 'bin', BASE / 'runtime'
CFG, PID = DATA / 'config.yaml', BASE / 'process.json'
ENV, LOG = BASE / 'env.sh', BASE / 'mihomo.log'
MH = BIN / 'mihomo'
CLI = BIN / 'codex'
HOST = '127.0.0.1'
PROBE = 'https://github.com/robots.txt'
MVER = '1.19.35'
UI = 'metacubexd-v1.281.1.tgz'
UI_SHA = 'fc9da9bdeebfad817584379cb955d38188417a961e3ba2f0a345de1cdf9b0b1e'
TARGETS = {
    'x86_64': ('amd64-compatible', 5, '798912cbd19709af3851cfa774870c60750f6475d78dbf3379b56c68cd81ed6f'),
    'aarch64': ('arm64', 4, 'c905e5b269be631c0b0335ea23e26693d168f01ffc6bedcd818f6e7fa86fcf94'),
}
PROXY_KEYS = ('http_proxy', 'https_proxy', 'all_proxy', 'no_proxy')


class Failure(Exception):
    pass


def say(msg):
    print(msg, flush=True)


def check(condition, msg):
    if not condition:
        raise Failure(msg)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def verify(path, expected):
    check(path.is_file() and digest(path) == expected, '文件缺失或 SHA-256 不匹配，拒绝运行 ' + path.name)


def private(p):
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    check(not p.is_symlink() and p.stat().st_uid == os.geteuid(), '目录所有者不匹配或为软链接')
    p.chmod(0o700)


def save(path, data, mode=0o600):
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data.encode() if isinstance(data, str) else data)
            os.fchmod(f.fileno(), mode)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def put_exe(src, dst):
    src.chmod(0o700)
    if not dst.exists() or digest(src) != digest(dst):
        os.replace(src, dst)


def unpack_core(dist, tmp, target):
    arch, count, sha = target[:3]
    name = f'mihomo-linux-{arch}-v{MVER}.gz'
    packed = tmp / name
    with packed.open('wb') as out:
        for i in range(count):
            part = dist / 'dist' / f'{name}.{i:02d}'
            check(part.is_file(), f'缺少 {part.name}，请完整克隆仓库或使用离线包。')
            with part.open('rb') as f:
                shutil.copyfileobj(f, out)
    verify(packed, sha)
    with gzip.open(packed, 'rb') as gz, (tmp/'core').open('wb') as out:
        shutil.copyfileobj(gz, out)
    (tmp/'core').chmod(0o700)
    return tmp / 'core'


def install_ui(dist, tmp):
    verify(dist/UI, UI_SHA)
    dest = DATA / ('ui-' + UI_SHA[:12])
    if not (dest/'index.html').is_file():
        stage = tmp / 'ui'
        stage.mkdir()
        with tarfile.open(dist/UI, 'r:gz') as tar:
            for item in tar:
                p = Path(item.name)
                check(not p.is_absolute() and '..' not in p.parts, '管理面板路径无效')
                if item.isdir():
                    continue
                check(item.isfile(), '管理面板含非常规文件')
                q = stage / p
                q.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(item) as f, q.open('wb') as out:
                    shutil.copyfileobj(f, out)
        check((stage/'index.html').is_file(), '面板入口缺失')
        os.replace(stage, dest)
    return dest.name


def free_port(start, exact=False, avoid=None):
    check(1024 <= start <= 65535, '端口须在 1024–65535 之间')
    for port in range(start, min(65536, start + (1 if exact else 100))):
        if port == avoid:
            continue
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((HOST, port))
                return port
            except OSError:
                continue
    raise Failure(f'端口 {start} 不可用，请换用 --port 或 --api-port。')


def fetch_profile(args):
    if args.nodes:
        check(args.nodes.is_file() and 0 < args.nodes.stat().st_size <= 16777216,
              '节点文件需在 1 B 到 16 MiB 之间')
        return None, args.nodes.read_bytes()
    if args.url_file:
        check(args.url_file.stat().st_mode & 0o077 == 0, '请先将订阅文件权限设为 600')
        url = args.url_file.read_text().strip()
    else:
        check(sys.stdin.isatty(), '没有交互终端，请传入 --nodes 文件或 --url-file 私有文件')
        url = getpass.getpass('粘贴 HTTPS 订阅地址（隐藏输入，回车确认）> ').strip()
    try:
        valid = urlsplit(url).scheme == 'https' and urlsplit(url).hostname
    except ValueError:
        valid = False
    check(valid and not any(c.isspace() for c in url), '请输入有效的 HTTPS 订阅地址')
    return url, None


def make_config(args, ui, old):
    url, nodes = fetch_profile(args)
    src = {'type': 'file', 'path': 'nodes-' + secrets.token_hex(8) + '.yaml',
           'exclude-type': 'direct|reject|dns|pass|compatible',
           'health-check': {'enable': True, 'url': PROBE, 'interval': 600, 'timeout': 6000, 'lazy': True}}
    if url:
        src.update(type='http', url=url, interval=86400, proxy='DIRECT',
                   header={'User-Agent': ['clash.meta/' + MVER]})
        src['size-limit'] = 16777216
    port = free_port(args.port if args.port is not None else old.get('mixed-port', 7890), args.port is not None)
    api = free_port(args.api_port if args.api_port is not None else int(old.get(
        'external-controller', '127.0.0.1:9090').split(':')[1]), args.api_port is not None, port)
    cfg = {
        'mixed-port': port, 'bind-address': HOST, 'allow-lan': False,
        'authentication': old.get('authentication', ['gpu:' + secrets.token_hex(20)]),
        'mode': 'rule', 'log-level': 'warning', 'ipv6': False,
        'external-controller': f'{HOST}:{api}', 'external-ui': ui, 'external-ui-url': '',
        'secret': old.get('secret', secrets.token_hex(24)),
        'profile': {'store-selected': True}, 'proxy-providers': {'Nodes': src},
        'proxy-groups': [
            {'name': 'Outbound', 'type': 'select', 'proxies': ['Automatic'], 'use': ['Nodes']},
            {'name': 'Automatic', 'type': 'url-test', 'use': ['Nodes'], 'url': PROBE,
             'interval': 600, 'tolerance': 80, 'lazy': True}],
        'rules': ['MATCH,Outbound']}
    if nodes is not None:
        save(DATA/src['path'], nodes)
    return cfg


def read_config():
    check(CFG.is_file(), '尚未安装，请先运行 bash install.sh')
    return json.loads(CFG.read_text())


def proxy_env(c):
    dest = f"{c['authentication'][0]}@{HOST}:{c['mixed-port']}"
    https = 'http://' + dest
    vals = [https, https, 'socks5h://' + dest, '127.0.0.1,localhost,::1']
    return {key: val for k, val in zip(PROXY_KEYS, vals) for key in (k, k.upper())}


def environment(c=None):
    env = {k: v for k, v in os.environ.items() if k.lower() not in PROXY_KEYS}
    if c:
        env.update(proxy_env(c))
    return env


def write_env(c, rc):
    lines = ['# Private, machine-generated credentials. Never share.']
    for key, value in proxy_env(c).items():
        lines.append('export ' + key + '=' + shlex.quote(value))
    save(BASE/'proxy.sh', '\n'.join(lines) + '\n')
    save(ENV, (ROOT/'bashrc/env.sh').read_bytes())
    hook = (ROOT/'bashrc/hook.sh').read_text().strip()
    if rc:
        bashrc = Path.home()/'.bashrc'
        if not bashrc.exists() or hook.encode() not in bashrc.read_bytes().splitlines():
            with bashrc.open('a') as f:
                f.write('\n' + hook + '\n')


def control(c, path):
    conn = http.client.HTTPConnection(c['external-controller'], timeout=2)
    try:
        conn.request('GET', path, headers={'Authorization': 'Bearer ' + c['secret']})
        response = conn.getresponse()
        if response.status == 200:
            return json.load(response)
    except (OSError, http.client.HTTPException, ValueError):
        pass
    finally:
        conn.close()
    return {}


def proc_start(pid):
    # Linux /proc/<pid>/stat field 22, after the parenthesized command.
    return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[19]


def alive():
    try:
        p, stamp = json.loads(PID.read_text())
        if p > 1 and proc_start(p) == stamp and MH.samefile(f'/proc/{p}/exe'):
            return p
    except (OSError, ValueError, IndexError, TypeError):
        pass
    return None


def stop():
    p = alive()
    if p:
        os.kill(p, signal.SIGTERM)
        for _ in range(100):
            if alive() != p:
                break
            time.sleep(0.05)
        check(alive() != p, 'Mihomo 未及时退出，请稍后重试')
    PID.unlink(missing_ok=True)


def start(c):
    if alive():
        check(control(c, '/version').get('version'), '进程存在但控制接口无响应，试试 gpu-init restart')
        return
    free_port(c['mixed-port'], True)
    free_port(int(c['external-controller'].split(':')[1]), True)
    with LOG.open('wb') as log:
        p = subprocess.Popen([str(MH), '-d', str(DATA), '-f', str(CFG)],
                             cwd=DATA, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             start_new_session=True, env=environment(), close_fds=True)
    try:
        save(PID, json.dumps([p.pid, proc_start(p.pid)]))
        for _ in range(120):
            if p.poll() is not None:
                break
            if control(c, '/providers/proxies/Nodes').get('proxies'):
                # The controller may be ready slightly before mixed-port.
                with socket.socket() as sock:
                    sock.settimeout(0.3)
                    if sock.connect_ex((HOST, c['mixed-port'])) == 0:
                        return
            time.sleep(0.25)
        raise Failure('启动失败或没有可用节点。请检查端口和订阅。若订阅无法直连，改用 --nodes 导出的节点文件。私有日志在 ' + str(LOG))
    except BaseException:
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=5)
        PID.unlink(missing_ok=True)
        raise


def run_download(c, url, path, timeout, retries):
    # Use the environment so local credentials never appear in the command line.
    for attempt in range(retries + 1):
        ret = subprocess.run(['curl', '-q', '-fsSL', '--proto', '=https', '--proto-redir', '=https',
                              '--noproxy', '', '--connect-timeout', '20', '--max-time', str(timeout),
                              '--output', str(path), url],
                             env=environment(c), stderr=subprocess.PIPE).returncode
        if ret == 0:
            return True
        if ret == 60:
            raise Failure('HTTPS 证书验证失败。请检查系统时钟、CA 证书及可信网络设置。')
        if ret not in (5, 6, 7, 16, 18, 22, 28, 35, 52, 55, 56, 92, 97) or attempt == retries:
            break
        time.sleep(2 ** attempt)
    return False


def check_net(c):
    check(alive() and control(c, '/providers/proxies/Nodes').get('proxies'),
          'Mihomo 未就绪，请检查 gpu-init status')
    for _ in range(3):
        if run_download(c, PROBE, os.devnull, 15, 0):
            say('✓ 已通过本机代理访问 GitHub')
            return
        time.sleep(1)
    raise Failure('代理访问 GitHub 失败，已停止后续下载。可用面板检查节点，再重跑安装。')


def install_codex(c, tmp, local=None):
    info = json.loads((ROOT/'codex/release.json').read_text())
    version = info['version']
    arch = platform.machine()
    sha = info['sha256'][arch]
    name = f'codex-{arch}-unknown-linux-musl'
    if not local and CLI.is_file() and (BASE/'codex.json').exists() and tool_version('codex', CLI):
        meta = json.loads((BASE/'codex.json').read_text())
        if meta.get('release') == sha and digest(CLI) == meta.get('binary'):
            say('✓ 已安装并复核 Codex CLI ' + version)
            return
    if local:
        archive = local
    else:
        archive = tmp / (name + '.tar.gz')
        url = f'https://github.com/openai/codex/releases/download/rust-v{version}/' + archive.name
        check(run_download(c, url, archive, 600, 2), 'Codex 下载失败，请重试，或使用 --codex-archive 本地文件')
    verify(archive, sha)
    exe = tmp/'codex'
    with tarfile.open(archive, 'r:gz') as tar:
        item = tar.getmember(name)
        check(item.isfile(), 'Codex 压缩包内容不符合预期')
        with tar.extractfile(item) as f, exe.open('wb') as out:
            shutil.copyfileobj(f, out)
    exe.chmod(0o700)
    result = subprocess.run([str(exe), '--version'], env=environment(c), capture_output=True, text=True)
    check(result.returncode == 0 and version in result.stdout, 'Codex 版本检查失败')
    put_exe(exe, CLI)
    save(BASE/'codex.json', json.dumps({'binary': digest(CLI), 'release': sha}))
    say('✓ ' + result.stdout.strip())


MAMBA_VERSION = '2.10.0-1'
MAMBA = {
    'x86_64': ('linux-64', '73ffc9f5294c552c6abf3c647a014e3076a19e6dccd01286302e923a1cba9d1d'),
    'aarch64': ('linux-aarch64', '5f052d6b83c48b49cadd4a1819600835e8d9d33052879a9b68c9880de90e4b07')
}


def tool_version(name, exe):
    try:
        flag = '--version' if name != 'tmux' else '-V'
        p = subprocess.run([str(exe), flag], capture_output=True, text=True, timeout=15)
        return p.stdout.strip().splitlines()[0] if p.returncode == 0 and p.stdout.strip() else ''
    except (OSError, subprocess.TimeoutExpired):
        return ''


def find_tool(name):
    for exe in (BIN/name, shutil.which(name)):
        if exe and tool_version(name, exe):
            return str(exe)
    return None


def fetch_verified(c, url, path, sha):
    if path.is_file() and digest(path) == sha:
        return path
    partial = path.with_suffix(path.suffix + '.part')
    try:
        check(run_download(c, url, partial, 240, 3), '无法下载 ' + path.name + '，可重跑安装复用缓存。')
        verify(partial, sha)
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)
    return path


def local_tools(c, missing, tmp):
    from concurrent.futures import ThreadPoolExecutor
    arch, msha = MAMBA[platform.machine()]
    cache = BASE/'downloads'/arch
    private(cache)
    name = 'micromamba-' + arch
    url = f'https://github.com/mamba-org/micromamba-releases/releases/download/{MAMBA_VERSION}/{name}'
    micro = fetch_verified(c, url, cache/name, msha)
    micro.chmod(0o700)
    records = {}
    for tool in missing:
        for line in (ROOT/tool/(arch+'.lock')).read_text().splitlines():
            sha, rel = line.split()
            sub, filename = rel.split('/')
            check(sub in (arch, 'noarch') and filename.endswith('.conda') and
                  records.get(rel, sha) == sha, '依赖清单错误')
            records[rel] = sha

    def download(rel):
        return fetch_verified(c, 'https://conda.anaconda.org/conda-forge/' + rel,
                              cache/Path(rel).name, records[rel])

    say('  通过代理校验并下载 ' + str(len(records)) + ' 个固定版本的软件包')
    with ThreadPoolExecutor(3) as pool:
        packages = list(pool.map(download, records))
    spec = tmp/'explicit.txt'
    save(spec, '@EXPLICIT\n' + ''.join(p.as_uri() + '#' + sha + '\n' for p, sha in zip(packages, records.values())))
    # Conda paths may be embedded in the binaries. Do not relocate the prefix.
    prefix = BASE/('tools-' + secrets.token_hex(6))
    cmd = [str(micro), 'create', '--offline', '--no-rc', '--no-env', '--always-copy', '-y',
           '-r', str(tmp/'manager'), '-p', str(prefix), '-f', str(spec)]
    try:
        with (BASE/'tools.log').open('wb') as log:
            status = subprocess.run(cmd, env=environment(), stdout=log, stderr=log).returncode
        check(status == 0, '本地解包失败，请检查 ~/.local/share/server-init/tools.log')
        for tool in missing:
            check(tool_version(tool, prefix/'bin'/tool), '无法运行 ' + tool + '，请检查 glibc 和磁盘空间')
    except BaseException:
        if prefix.is_dir():
            shutil.rmtree(prefix)
        raise
    for tool in missing:
        # Export exactly these tools without shadowing Python, Perl, curl or OpenSSL.
        path = shlex.quote(str(prefix/'bin'/tool))
        save(BIN/tool, '#!/bin/sh\nexec ' + path + ' "$@"\n', 0o700)


def tools(c, requested, tmp, system=False):
    missing = [t for t in requested if not find_tool(t)]
    if missing:
        say('正在补装 ' + ', '.join(missing))
        if system:
            check(os.geteuid() == 0 and shutil.which('apt-get'), '--system-tools 需要 root 和 apt-get。')
            env = environment(c)
            env['DEBIAN_FRONTEND'] = 'noninteractive'
            for cmd in [['apt-get', 'update'], ['apt-get', 'install', '-y', '--no-install-recommends', *missing]]:
                with (BASE/'apt.log').open('ab') as out:
                    check(subprocess.run(cmd, env=env, stdout=out, stderr=out).returncode == 0,
                          'apt 操作失败。请查看私有 apt.log，或去掉 --system-tools 重试。')
        else:
            local_tools(c, missing, tmp)
    for t in requested:
        exe = find_tool(t)
        check(exe, f'{t} 安装后检查失败')
        say('✓ ' + tool_version(t, exe))
    if 'git' in requested:
        save(BIN/'gpu-git-id', (ROOT/'git/gpu-git-id').read_bytes(), 0o700)
    if 'tmux' in requested:
        save(BASE/'tmux.conf', (ROOT/'tmux/tmux.conf').read_bytes())
        save(BIN/'gpu-tmux', (ROOT/'tmux/gpu-tmux').read_bytes(), 0o700)
        if CLI.is_file():
            save(BIN/'gpu-codex', (ROOT/'codex/gpu-codex').read_bytes(), 0o700)


def show(c):
    p = alive()
    count = len(control(c, '/providers/proxies/Nodes').get('proxies') or []) if p else 0
    say('Mihomo ' + ('PID ' + str(p) if p else '未运行') + f' · {count} 个节点')
    say(f"代理 {HOST}:{c['mixed-port']}   面板 {c['external-controller']}/ui/")
    if p:
        say('当前终端加载环境请运行  source ~/.local/share/server-init/env.sh')


def clean_nodes(c):
    src = c.get('proxy-providers', {}).get('Nodes', {}).get('path', '')
    if src.startswith('nodes-') and Path(src).name == src:
        (DATA / src).unlink(missing_ok=True)


def setup(args, tmp, target):
    old = read_config() if CFG.exists() else {}
    had_process = bool(alive())
    if old and not args.replace:
        check(not (args.nodes or args.url_file or args.port is not None or args.api_port is not None),
              '已有配置，请省略配置参数以复用，或加 --replace 确认更换节点和端口。')
    say('[1/4] 校验离线 Mihomo 和 MetaCubeXD')
    core = unpack_core(ROOT/'mihomo', tmp, target)
    ui = install_ui(ROOT/'mihomo', tmp)
    if had_process:
        check(digest(core) == digest(MH), '更换内核前请先执行 gpu-init stop')
    put_exe(core, MH)
    save(BIN/'gpu-init', Path(__file__).read_bytes(), 0o700)
    if old and not args.replace:
        say('[2/4] 复用已有配置')
        c = old
        start(c)
    else:
        say('[2/4] 本地配置并启动代理')
        if had_process:
            stop()
        c = {}
        try:
            c = make_config(args, ui, old)
            save(CFG, json.dumps(c, ensure_ascii=False, indent=2))
            start(c)
        except BaseException:
            clean_nodes(c)
            if old:
                save(CFG, json.dumps(old, ensure_ascii=False, indent=2))
                if had_process:
                    start(old)
            else:
                CFG.unlink(missing_ok=True)
            raise
        clean_nodes(old)
    write_env(c, not args.no_rc)
    show(c)
    say('[3/4] 验证实际 HTTPS 请求')
    check_net(c)
    if args.proxy_only:
        say('[4/4] 已按要求仅安装代理和 Shell 环境')
        return
    say('[4/4] 配置 Codex、Git 和 tmux')
    errors = []
    if not args.skip_codex:
        try:
            install_codex(c, tmp, args.codex_archive)
            say('首次登录请在加载环境后运行  codex login --device-auth')
        except (Failure, OSError, tarfile.TarError) as exc:
            errors.append(str(exc) if isinstance(exc, Failure) else 'Codex 安装失败，检查磁盘空间和文件权限')
    requested = [t for t in ('git', 'tmux') if not getattr(args, 'skip_' + t)]
    try:
        tools(c, requested, tmp, args.system_tools)
    except Failure as exc:
        errors.append(str(exc))
    if errors:
        raise Failure(' / '.join(errors))
    if CLI.is_file() and 'tmux' in requested:
        say('使用 gpu-codex 创建或重新连接 Codex 会话，gpu-tmux ls 查看会话。')


def main():
    check(sys.version_info >= (3, 8) and sys.platform.startswith('linux'), '需要 Linux 和 Python 3.8+')
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='cmd', required=True)
    inst = actions.add_parser('install')
    src = inst.add_mutually_exclusive_group()
    src.add_argument('--nodes', type=Path, help='Local Clash YAML with proxies')
    src.add_argument('--url-file', type=Path, help='Private file containing an HTTPS subscription URL')
    inst.add_argument('--port', type=int)
    inst.add_argument('--api-port', type=int)
    inst.add_argument('--no-rc', action='store_true', help='Do not append a line to ~/.bashrc')
    inst.add_argument('--proxy-only', action='store_true')
    inst.add_argument('--system-tools', '--tools', action='store_true', help='Opt in to apt-get as root for missing Git and tmux')
    for component in ('codex', 'git', 'tmux'):
        inst.add_argument('--skip-' + component, action='store_true')
    inst.add_argument('--replace', action='store_true', help='Reconfigure an existing installation')
    inst.add_argument('--codex-archive', type=Path, help='Use the matching official Codex release tarball')
    for cmd in ['start', 'stop', 'status', 'restart', 'check', 'ui-key']:
        actions.add_parser(cmd)
    args = parser.parse_args()
    os.umask(0o077)
    for directory in [BASE, BIN, DATA]:
        private(directory)
    with (BASE/'lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Failure('安装或管理命令正在执行，请稍后再试')
        if args.cmd in ['install', 'check']:
            check(shutil.which('curl'), '需要 curl 和系统 CA 证书，请先通过系统软件源安装。')
        if args.cmd == 'install':
            target = TARGETS.get(platform.machine())
            check(target, '目前支持 x86_64 / aarch64 Linux')
            with tempfile.TemporaryDirectory(dir=BASE) as folder:
                setup(args, Path(folder), target)
            return
        c = read_config()
        if args.cmd == 'ui-key':
            check(sys.stdout.isatty(), '仅在交互式终端显示面板密钥')
            say(c['secret'])
            return
        if args.cmd in ['stop', 'restart']:
            stop()
        if args.cmd in ['start', 'restart']:
            start(c)
        if args.cmd == 'check':
            check_net(c)
        if args.cmd in ['status', 'check']:
            for t in ('codex', 'git', 'tmux'):
                path = find_tool(t)
                say(tool_version(t, path) if path else t + ' 未找到')
        show(c)


if __name__ == '__main__':
    try:
        main()
    except Failure as exc:
        sys.exit('错误：' + str(exc))
    except KeyboardInterrupt:
        sys.exit('已取消')
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.SubprocessError) as exc:
        sys.exit('操作失败（' + type(exc).__name__ + '）。检查文件、权限和磁盘空间。为保护订阅，未打印原始内容。')

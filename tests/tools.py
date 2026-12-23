"""Online Linux smoke test. Needs HTTPS, PTYs and Unix domain sockets, no subscription."""
import fcntl
import os
from pathlib import Path
import pty
import shutil
import struct
import subprocess
import sys
import tempfile
import termios
import time
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True


def check_output(*args):
    return subprocess.check_output(args, text=True).strip()


def tmux(*args):
    return check_output('tmux', '-L', 'server-init', *args)


def attach(command, name):
    pid, fd = pty.fork()
    if not pid:
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', 33, 120, 0, 0))
        os.execvp(command, [command, name])
    try:
        for _ in range(80):
            time.sleep(0.1)
            result = subprocess.run(['tmux','-L','server-init','list-clients','-F','#{session_name}'],
                                    capture_output=True, text=True)
            if name in result.stdout.splitlines():
                break
        else:
            raise AssertionError('no attached tmux client')
        time.sleep(0.4)
        os.write(fd, b'\x02d')
        for _ in range(50):
            time.sleep(0.1)
            child, status = os.waitpid(pid, os.WNOHANG)
            if child:
                assert status == 0, status
                break
        else:
            raise AssertionError('could not detach')
    finally:
        os.close(fd)
    return tmux('display-message', '-p', '-t', name, '#{pane_pid}')


def run(home):
    import server_init as si
    for path in (si.BASE, si.BIN, si.DATA):
        si.private(path)
    si.write_env({'authentication':['fixture:local-test'], 'mixed-port':7890}, True)
    # Force the local fallback even on images with preinstalled Git and tmux.
    with tempfile.TemporaryDirectory(dir=si.BASE) as temp:
        si.install_codex(None, Path(temp))
        with mock.patch('shutil.which', return_value=None):
            si.tools(None, ['git', 'tmux'], Path(temp))
    os.environ['PATH'] = str(si.BIN) + os.pathsep + os.environ['PATH']
    for name in ['git','tmux','codex']:
        assert shutil.which(name) == str(si.BIN/name)
    check_output('git', 'init', '-q', str(home/'test-repo'))
    os.chdir(home/'test-repo')
    check_output('gpu-git-id', 'Test Runner', 'test@example.com')
    assert check_output('git','config','--local','user.name') == 'Test Runner'
    assert not (home/'.gitconfig').exists()
    print('PASS: user-only tools and repository-local Git identity')
    try:
        for cmd, name in [('gpu-tmux','shelltest'), ('gpu-codex','codextest')]:
            before = attach(cmd, name)
            after = attach(cmd, name)
            assert before and before == after, (before, after)
            if cmd == 'gpu-codex':
                assert 'codex' in tmux('display-message','-p','-t',name,'#{pane_current_command}')
            print('PASS: detach and reattach', cmd, before)
    finally:
        subprocess.run(['tmux', '-L', 'server-init', 'kill-server'], check=False)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(HOME=tmp, TMUX_TMPDIR=tmp, TERM='xterm-256color', SHELL='/bin/bash')
        for key in ['TMUX', 'CODEX_HOME', 'GIT_DIR', 'GIT_WORK_TREE', 'GIT_CONFIG_GLOBAL']:
            os.environ.pop(key, None)
        run(Path(tmp))

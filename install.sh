#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")" >/dev/null
# Keep relative paths supplied by the caller relative to the original directory.
root=$PWD
cd - >/dev/null
command -v python3 >/dev/null || { echo '需要 Python 3.8+。可先用云平台的系统软件源安装 python3。' >&2; exit 1; }
exec python3 -I "$root/server_init.py" install "$@"

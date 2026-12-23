# server-init

给经常更换 IP 和 SSH 端口的 Linux 云主机用。首次运行先用仓库自带的 Mihomo 建立本地代理，实际访问 GitHub 成功后，再下载并校验 Codex CLI。配置和进程都留在远端，电脑合盖后无需维持 SSH 反向隧道。

**推荐从本地部署。** 在 Mac 或 Windows 上保留一份本项目，每次换机器只需修改 SSH 地址和端口。云主机启动代理前无需访问任何代码托管网站。只有订阅地址需要能直连，若不通请使用 `--nodes`。

## 从 Mac 或 Windows 部署

首次在本地下载并解压项目，或运行以下命令。

```bash
git clone --depth 1 https://github.com/Sy-SU/server-init.git
cd server-init
```

假设云平台提供的登录命令是 `ssh -p 34567 root@gpu.example.com`。在项目目录运行下方对应的一条，按提示粘贴自己的 HTTPS 订阅链接。输入时不显示字符。请核对首次连接的 SSH 主机指纹。

```bash
# macOS / Linux
python3 deploy.py -p 34567 root@gpu.example.com
```

```powershell
# Windows PowerShell
py -3 deploy.py -p 34567 root@gpu.example.com
```

如果云主机无法直接下载订阅，先在自己电脑上导出含 `proxies:` 的 Clash YAML 节点文件。把它放在仓库外，用下列命令代替上一步。此模式由本地提供节点快照，不会定期向订阅站请求更新。配置只包含 `proxy-providers` 时请先导出实际节点列表。

```bash
python3 deploy.py -p 34567 root@gpu.example.com --nodes ~/private/nodes.yaml
```

部署通过 SSH 标准输入传输约 45 MiB。只发送固定清单及选定的订阅资料，不复制工作目录、SSH 私钥或本地 Codex 凭据。远端临时目录会在正常退出时清理。支持 `-i 私钥路径` 或 SSH 别名。连接部署时禁用配置中已有的端口转发和 RemoteCommand。后续登录也请移除与此机器冲突的旧 RemoteForward 和覆盖环境的 RemoteCommand。

## 登录并确认

```bash
ssh -p 34567 root@gpu.example.com
source ~/.local/share/server-init/env.sh
gpu-init check
codex --version
codex login --device-auth
```

登录码只在你自己的设备上输入。如果账号不支持设备码，按 [Codex 官方登录说明](https://developers.openai.com/codex/auth/) 操作。安装不会自动登录，也不会为你配置 API 密钥。

## 直接在云主机上运行

如果已取得仓库副本，进入目录后执行以下命令。Gitee 镜像和 GitHub 使用同一个目录结构。使用镜像时请从项目页复制 HTTPS 克隆地址，先核对所有者、提交和文件清单。

```bash
bash install.sh && source ~/.local/share/server-init/env.sh
```

| 场景 | 在云主机的项目目录运行 |
| --- | --- |
| 只部署代理与面板 | `bash install.sh --proxy-only` |
| 复用已保存的配置，继续上次未完成的安装 | `bash install.sh` |
| 自选端口，不修改 Bash 配置 | `bash install.sh --port 17890 --api-port 19090 --no-rc` |
| 从权限为 600 的文本文件读取 HTTPS 订阅 | `bash install.sh --url-file ~/private/sub.url` |
| 替换订阅或节点，会重启代理 | `bash install.sh --replace --nodes ~/private/nodes.yaml` |
| 使用已下载的同版本官方 Codex 压缩包，仍检查代理 | `bash install.sh --codex-archive ~/codex-x86_64-unknown-linux-musl.tar.gz` |
| Debian/Ubuntu 的 root 用户额外安装缺失的 Git 和 tmux | `bash install.sh --tools` |

`deploy.py` 也支持 `--nodes`、`--url-file`、`--proxy-only`、`--no-rc`、`--replace` 和 `--tools`。在本地再次部署到已有机器时用 `--reuse` 复用远端配置。第一次传入的 URL 每 24 小时更新节点。已有配置不会被不同的输入静默覆盖。更换前，建议先确认新节点能用。新进程启动失败会尝试恢复旧配置，联网自检失败则保留当前代理以便使用面板诊断。

## 远程面板与日常操作

默认代理端口为 `7890`，管理接口为 `9090`，两者只监听回环地址并分别要求凭据。若端口已占用，首次安装会自动尝试后面的端口。使用 `gpu-init status` 查看实际端口。

在个人电脑打开另一个终端，转发管理接口。末尾的 9090 需与服务器实际面板端口一致。

```bash
ssh -N -L 127.0.0.1:19090:127.0.0.1:9090 -p 34567 root@gpu.example.com
```

浏览器打开 [MetaCubeXD](http://127.0.0.1:19090/ui/)，后端地址填 `http://127.0.0.1:19090`。在云主机交互终端运行 `gpu-init ui-key` 查看密钥。不要公开密钥或转发面板到公网。可以在 Outbound 组中手动选节点或交给 Automatic 测速。关闭此 SSH 只会断开本地面板。

| 操作 | 云主机命令 |
| --- | --- |
| 本地状态、PID 和端口 | `gpu-init status` |
| 通过代理测试 GitHub HTTPS | `gpu-init check` |
| 停止 / 启动 / 重启 | `gpu-init stop` / `gpu-init start` / `gpu-init restart` |
| 在 tmux 中运行 Codex（已安装 tmux 时） | `tmux new -s work` 后执行 `codex` |
| 当前 Shell 临时停用代理 | `unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY` |

## 环境、限制和安全

- 云主机需 Linux x86_64 或 aarch64、Bash、Python 3.8+、curl 和 CA 证书。经本地部署还需远端 tar、mktemp 和本地 Python 3.8+、OpenSSH。建议预留 1 GiB 磁盘空间。无需 Node.js、pip、Docker 或 systemd。
- 默认使用独立目录 `~/.local/share/server-init/`，将其 bin 放在当前环境的 PATH 前面。已有 Codex 文件仍在原处。默认向当前用户的 `~/.bashrc` 末尾追加一条可重复执行的环境加载语句。其他 Shell、已开的终端和已有 tmux 窗口请手动 source。清理旧的硬编码代理，避免互相覆盖。
- 仅把遵守环境变量的程序导向代理。不开 TUN，不修改系统路由、Git 全局配置或防火墙。显式设置 `--tools` 后才可能运行 apt-get。脚本不会启动付费资源。
- Mihomo 脱离 SSH 会话运行。机器重启、容器回收或平台清理用户进程后需要重新执行 `gpu-init start`，也可以把该命令加入平台启动脚本。系统盘重置后需重新部署。
- 订阅、节点缓存、代理凭据、面板密钥和日志保存在远端私有目录中。订阅 URL 仅用于下载节点。请只使用可信订阅和可信实例。平台管理员或同一 Linux 账号的使用者仍可能读取这些内容。不要提交配置、打印代理环境或公开完整日志。环境变量会传给子进程。
- 如果代理已启动但无法访问 GitHub，请在面板上换节点，核对系统时钟和 CA，然后重跑安装。脚本不会关闭 TLS 校验。GitHub 连通只说明下载路径可用，无法保证账号登录或服务可用。
- 归还机器前，先在可信终端执行 `codex logout` 和 `gpu-init stop`，删除自己创建的 `~/.local/share/server-init/`、`.bashrc` 中标有 `# server-init` 的加载行以及额外上传的私有文件。确认无残留云盘或快照。怀疑订阅泄露时请及时更换。

## 校验和维护

```bash
sha256sum -c mihomo/SHA256SUMS
python3 -I tests/check.py
```

测试使用临时 HOME 和回环测试节点，覆盖内核校验、代理鉴权、网页入口、配置权限、重复安装、端口冲突恢复、进程重启、联网失败时停止安装、拒绝错误的 Codex 压缩包。测试不会使用你的订阅或登录凭据。

内核和面板来源见 [mihomo/README.md](mihomo/README.md)。[Codex CLI 0.180.0](https://github.com/openai/codex/releases/tag/rust-v0.180.0) 由安装脚本从官方发布页下载。两个架构分别固定压缩包 SHA-256。更新版本时请同时核对文件名、散列和测试。

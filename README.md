# server-init

给经常更换 IP 和 SSH 端口的 Linux 云主机用。首次运行先用仓库自带的 Mihomo 建立本地代理，实际访问 GitHub 成功后，再安装 Codex CLI 和缺失的 Git、tmux。配置和进程都留在远端，电脑合盖后无需维持 SSH 反向隧道。

**推荐从本地部署。** 在 Mac 或 Windows 上保留一份本项目，每次换机器只需修改 SSH 地址和端口。云主机启动代理前无需访问任何代码托管网站。只有订阅地址需要能直连，若不通请使用 `--nodes`。

## 默认安装内容

| 目录 | 做什么 | 安装后 |
| --- | --- | --- |
| [mihomo/](mihomo/) | 内置双架构 Mihomo 和 MetaCubeXD，校验后在用户目录运行 | `gpu-init status` 显示端口、进程、节点数和工具版本 |
| [codex/](codex/) | 锁定官方 CLI 版本和各架构 SHA-256，提供会话启动器 | `codex` 直接启动，`gpu-codex experiment` 新建或接回命名会话 |
| [git/](git/) | 复用可用的 Git，缺失时按平台安装 | `git --version`，可在指定仓库中运行 `gpu-git-id "Name" "email"` |
| [tmux/](tmux/) | 补装缺失的 tmux，提供独立配置，启用鼠标和 5 万行历史 | `gpu-tmux work` 新建或接回终端，`gpu-tmux ls` 查看会话 |
| [bashrc/](bashrc/) | 加载私有代理环境，保留原有 Bash 配置 | `gpu_proxy_on` 开启，`gpu_proxy_off` 临时关闭 |

不需要另外加 `--tools`。缺失的 Git 和 tmux 默认装在当前用户目录，普通用户也可以安装。已有 Git 作者信息、SSH 密钥、Codex 登录和 `~/.tmux.conf` 均保留。代理和工具安装会下载公开软件包，登录 Codex 需要你本人操作。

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
git --version
tmux -V
codex --version
codex login --device-auth
gpu-codex experiment
```

登录码只在你自己的设备上输入。如果账号不支持设备码，按 [Codex 官方登录说明](https://developers.openai.com/codex/auth/) 操作。安装不会自动登录，也不会为你配置 API 密钥。

### 断开 SSH 后接回任务

在项目目录执行 `gpu-codex experiment`。先按 **Ctrl+B**，松开后按 **D** 即可离开。再次 SSH 登录后执行同一个命令，已有会话会被接回。想保留普通 Shell 就用 `gpu-tmux work`，再在里面运行 `codex`。直接关闭 Codex 会结束以它为唯一进程的窗格。会话名由字母、数字、下划线和短横线组成，请避免让两种任务重名。

这两个启动器使用独立的 `server-init` socket。可通过 `gpu-tmux ls` 或 `tmux -L server-init ls` 查看。普通 `tmux` 保留你的默认配置和会话。平台需允许 Unix 域套接字并保留退出 SSH 后的进程。

## 直接在云主机上运行

如果能访问 [Gitee 镜像](https://gitee.com/Sy-SU/server-init)，可以直接克隆。先查看 main 的提交号。若缺少模块，使用 GitHub 当前版或从本地部署。

```bash
git clone --depth 1 https://gitee.com/Sy-SU/server-init.git
cd server-init
git log -1 --oneline
```

在完整项目目录执行以下命令。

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
| 自选跳过的工具（可组合） | `bash install.sh --skip-git --skip-tmux` 或 `bash install.sh --skip-codex` |
| Debian/Ubuntu 的 root 用户选择系统安装 Git、tmux | `bash install.sh --system-tools`（旧参数 `--tools` 同义） |

`deploy.py` 也支持 `--nodes`、`--url-file`、`--proxy-only`、`--no-rc`、`--replace`、`--skip-git`、`--skip-tmux`、`--skip-codex` 和 `--system-tools`。在本地再次部署到已有机器时用 `--reuse` 复用远端配置。第一次传入的 URL 每 24 小时更新节点。已有配置不会被不同的输入静默覆盖。更换前，建议先确认新节点能用。新进程启动失败会尝试恢复旧配置，联网自检失败则保留当前代理以便使用面板诊断。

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
| 在专用 tmux 中使用 Codex | `gpu-codex experiment` |
| 当前 Shell 临时停用代理 | `gpu_proxy_off`，恢复用 `gpu_proxy_on` |

## 环境、限制和安全

- 云主机需 Linux x86_64 或 aarch64、Bash、Python 3.8+、curl 和 CA 证书。经本地部署还需远端 tar、mktemp 和本地 Python 3.8+、OpenSSH。建议预留 2 GiB 磁盘空间。无需 Node.js、pip、Docker 或 systemd。
- 默认使用独立目录 `~/.local/share/server-init/`，将其 bin 放在当前环境的 PATH 前面。已有 Codex 文件仍在原处。默认向当前用户的 `~/.bashrc` 末尾追加一条可重复执行的环境加载语句。其他 Shell、已开的终端和已有 tmux 窗口请手动 source。清理旧的硬编码代理，避免互相覆盖。
- 仅把遵守环境变量的程序导向代理。不开 TUN，不修改系统路由、Git 全局配置或防火墙。显式设置 `--system-tools` 或 `--tools` 后才可能运行 apt-get。脚本不会启动付费资源。
- Mihomo 脱离 SSH 会话运行。机器重启、容器回收或平台清理用户进程后需要重新执行 `gpu-init start`，也可以把该命令加入平台启动脚本。系统盘重置后需重新部署。
- 订阅、节点缓存、代理凭据、面板密钥和日志保存在远端私有目录中。订阅 URL 仅用于下载节点。请只使用可信订阅和可信实例。平台管理员或同一 Linux 账号的使用者仍可能读取这些内容。不要提交配置、打印代理环境或公开完整日志。环境变量会传给子进程。
- 如果代理已启动但无法访问 GitHub，请在面板上换节点，核对系统时钟和 CA，然后重跑安装。脚本不会关闭 TLS 校验。GitHub 连通只说明下载路径可用，无法保证账号登录或服务可用。
- 归还机器前，先在可信终端执行 `codex logout` 和 `gpu-init stop`，删除自己创建的 `~/.local/share/server-init/`、`.bashrc` 中标有 `# server-init` 的加载行以及额外上传的私有文件。确认无残留云盘或快照。怀疑订阅泄露时请及时更换。

## Git 和 tmux 的用户目录安装

默认检查 `git --version` 和 `tmux -V`。缺工具时，下载并校验 [micromamba 2.10.0-1](https://github.com/mamba-org/micromamba-releases/releases/tag/2.10.0-1)，从 [conda-forge](https://conda.anaconda.org/conda-forge/) 获取对应架构的锁定软件包。先通过 curl 逐个校验 SHA-256，再用 micromamba 离线解包，不修改你的 conda 环境。仅把 Git 和 tmux 的启动脚本放在项目 bin 目录。普通用户安装需要 glibc Linux，建议使用近期 Debian 或 Ubuntu 镜像。

下载中断时重跑安装，之前校验过的包会再次验证并复用。私有缓存位于 `~/.local/share/server-init/downloads/`。安装失败时可查看私有 `tools.log`。身份工具只在手动调用时修改当前仓库的本地 Git 配置。它没有上传或写入任何访问凭据。

## 校验和维护

```bash
sha256sum -c mihomo/SHA256SUMS
python3 -I tests/check.py
```

测试使用临时 HOME 和回环测试节点，覆盖内核校验、代理鉴权、网页入口、配置权限、重复安装、端口冲突恢复、进程重启、联网失败时停止安装、拒绝错误的 Codex 压缩包。测试不会使用你的订阅或登录凭据。可在支持 Unix 域套接字和伪终端的 Linux 上运行 `python3 -I tests/tools.py`，它会从官方源下载工具，在临时 HOME 中检查实际安装和会话重连。

内核和面板来源见 [mihomo/README.md](mihomo/README.md)。[Codex CLI 0.180.0](https://github.com/openai/codex/releases/tag/rust-v0.180.0) 由安装脚本从官方发布页下载。两个架构分别固定压缩包 SHA-256。更新版本时请同时核对文件名、散列和测试。

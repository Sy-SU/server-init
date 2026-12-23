# 离线启动资源

| 组件 | 官方来源 | 内容 |
| --- | --- | --- |
| Mihomo v1.19.35 | [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.35) | Linux amd64-compatible 和 arm64 的官方 gzip 文件，按 5 MiB 分片。按编号拼接后与官方文件逐字节相同。 |
| 对应版本源码 | [v1.19.35](https://github.com/MetaCubeX/mihomo/tree/v1.19.35) | `mihomo-src-v1.19.35.tar.gz` 包含源码、Go 模块说明和上游构建脚本。详见 [GPL-3.0](LICENSE)。 |
| MetaCubeXD v1.281.1 | [MetaCubeX/metacubexd](https://github.com/MetaCubeX/metacubexd/releases/tag/v1.281.1) | 官方 compressed-dist.tgz 改名为 metacubexd-v1.281.1.tgz，内容未改动。详见 [MIT](LICENSE.metacubexd)。 |

脚本离线合并适配当前主机的分片，在解压和运行前检查完整文件的 SHA-256。不要把订阅、登录状态或私有配置加入这个目录。

| 完整压缩包 | SHA-256 |
| --- | --- |
| mihomo-linux-amd64-compatible-v1.19.35.gz | `798912cbd19709af3851cfa774870c60750f6475d78dbf3379b56c68cd81ed6f` |
| mihomo-linux-arm64-v1.19.35.gz | `c905e5b269be631c0b0335ea23e26693d168f01ffc6bedcd818f6e7fa86fcf94` |
| metacubexd-v1.281.1.tgz | `fc9da9bdeebfad817584379cb955d38188417a961e3ba2f0a345de1cdf9b0b1e` |

在项目根目录运行 `sha256sum -c mihomo/SHA256SUMS` 可校验分片、源码包和面板。仓库中的哈希能检测传输损坏，独立核对官方发行记录可以帮助确认来源。

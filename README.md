# buildroot

使用 Buildroot 构建最小化 systemd、Nushell、Wayland、Niri 和 Zed 系统。设计约束见 [SPEC.md](SPEC.md)，剩余问题见 [TODO.md](TODO.md)。

## 当前状态

- M0–M2.2：最小系统与 Niri 会话已通过验收。
- M2.3：已修复 Linux Venus 默认 DMA-BUF 呈现和窗口销毁死锁，未使用 wl_shm 回退；Win32 PBO 路径仍包含一次 GPU 拷贝。
- Windows Guest：已恢复 SSH，Venera 原始 QEMU 卡死已解除；中间构建通过 D3D11/12、Vulkan 绘制及读回。最终构建冷启动和关机通过，但桌面黑屏、重启异常仍未解决，RDP 仅验证协议协商。
- M3 使用 Zed 1.33.0，GPUI 仅启用 Wayland 和 Vulkan。移除通话、屏幕共享、音频和协作面板，默认关闭 AI、遥测、更新和扩展自动安装。

- M4 无账号回归已通过。ChatGPT 认证、真实模型响应、Agent 文件修改与构建测试、认证持久化待用户手动验证。

## 构建与验收

先部署下节的 Windows 工具。在已有 smolvm 构建环境中复用工具链和缓存。

```powershell
task winq
task build STAGE=m22
task export STAGE=m22
task test STAGE=m22
```

### Windows 验收工具

在仓库根目录执行 `task winq`，从相邻 Core 项目的 `../core/dist/m20/winq.zip` 安装到 `dist/tools/winq-11.2.0/`。其他路径使用 `task winq ZIP=C:/path/to/winq.zip`。安装器校验整个归档、runtime.json 中的 EXE 和 DLL 及解压文件（含固件）。安装后不需要 Core 工作树或进程，不修改 Scoop、PATH 或旧版 WINQ。

| Core M2.0 | 固定版本或 SHA-256 |
| --- | --- |
| QEMU 11.2.0 上游 | `88504569ca0b866453260fbc01f7990bbbf40b47` |
| [winq-11.2](https://github.com/dsoyet/winq-emu-qemu/commit/6da210f0bc4863e38c8e52d7c1bb2a373e7eace9) | `6da210f0bc4863e38c8e52d7c1bb2a373e7eace9` |
| [virglrenderer m23](https://github.com/dsoyet/winq-emu-virglrenderer/commit/f6b2373b275eb7554d5ede1b898df338920066b3) | `f6b2373b275eb7554d5ede1b898df338920066b3` |
| winq.zip | `0816D40EF96B5C71E666278D8CCCB0445D9DAE2C1AF0CFE1A45514C67F52A162` |
| qemu-system-x86_64.exe | `D0A1309376890E130261B7B8FE989D9C9B5BA4332A1280E90465634685FA9F98` |
| libvirglrenderer-1.dll | `D5C4C48FB4EAED34BE421C9E1237DE8F27C426284FA52F08E898E122286E8F88` |

Linux 各阶段使用 WHPX 和 `-cpu host`。M0 导出到 `dist/m23/m0`，M1 到 `dist`，其余按阶段名分目录。依次对 `m0 m1 m2 m22` 执行 build 和 test。M2.3 复用 M2.2 系统盘，单独生成动态窗口探针。

```powershell
task m23:probe
task m23:linux
task m23:regress
```

原生路径使用 DMA-BUF。regress 中的 shm 单独验证兼容路径。旧版 `dist/winq`、`dist/m23/winq` 和 `task m23:host` 仅用于诊断，Windows 客体验证不在本轮范围。日志和镜像保存在 dist，历史镜像须重新生成并通过审计后才能用于测试。

### M3 精简 Zed

Zed 基于 [v1.33.0](https://github.com/zed-industries/zed/commit/3b41dc26161f439597e42a189131869c46775d8c)。构建固定使用 [dsoyet/zed 的 buildroot 分支提交 `a598cd8e7e9bba8f6ecbfd609c7ea34e623dcf47`](https://github.com/dsoyet/zed/commit/a598cd8e7e9bba8f6ecbfd609c7ea34e623dcf47)。编辑器源码、默认设置、Linux 快捷键、工作区清单和 `Cargo.lock` 均在 fork 中维护。

[构建脚本](external/zed/build.sh) 校验归档和锁文件，使用 Rust 1.100.0 和 Cargo `--locked` 交叉编译 Linux `zed`。两项独立上游修改保留在此仓库：

- [GPUI](external/zed/gpui.patch) 固定在 [72729192](https://github.com/zed-industries/gpui/commit/72729192efec27c9f1072f5fba3c272dc38ee2fa)，使用 cosmic-text 自带的字体匹配，仅启用 Vulkan 渲染后端。
- [wgpu-hal 31.0.1](external/zed/vulkan.patch) 删除 Vulkan 的 Xlib、XCB 扩展请求与窗口表面创建路径。

在已有的 `buildroot` smolvm 中复用 `/storage/brhello/m22`、SDK 和下载缓存。若缺少 M2.2 输出，先执行上面的 `task winq
task build STAGE=m22`。M3 在独立的 `m3` 目录生成镜像，保留原始 M2.2 镜像。Windows 验收工具由 `task winq` 部署。

```powershell
task build STAGE=m3
task export STAGE=m3
task test STAGE=m3
```

`task test` 包含导出和镜像审计，在 WHPX 快照中验证 Niri、项目与文件打开、键盘输入、复制粘贴、保存、退出和重新打开。报告、串口日志和窗口截图位于 `dist/m3/`。

验收范围限本地编辑。未部署用户会话总线、密钥环或 Portal，启动时可能出现凭据服务不可用、TLS 验证器回退和前台任务延迟日志。未验证在线服务、其他平台或上游测试目标。前序回归使用已有导出，依次运行 `task m23:linux` 和 `task m23:regress`。

### M4 开发环境

复用 M2.2 的 SDK、M3 安装的 Rust 1.100.0 以及下载缓存。先完成上面的 M3 构建，再执行以下任务。M4 使用独立的 `/storage/brhello/m4` 和 `dist/m4/`。

```powershell
task build STAGE=m4
task audit STAGE=m4
task export STAGE=m4
task test STAGE=m4
task m4:run
```

M4 使用 Zed 1.33.0，在 [Zed 9c3882a2](https://github.com/dsoyet/zed/commit/9c3882a219e124202f2ad9551ea839148ad66d0f) 恢复上游 `disable_ai: false`，沿用 M3 的 Wayland 精简和 Cargo.lock。此选项使用逻辑或合并，M3 内置的 true 无法通过用户设置关闭。M4 的 Cargo 输出在 `m4/zed-target`，不改动 M3 编辑器。

在仓库根目录执行 `task m4:run`。交互启动使用 WHPX、WINQ-EMU 11.2.0、只写快照的系统盘及独立的 `dist/m4/home.ext4`。首次启动从 `empty-home.ext4` 创建用户盘。**清理 dist 前备份 home.ext4**。自动验收只重建 `test-home.ext4`。用户盘标签为 `M4HOME`，挂载到 `/home/desktop`，UID/GID 为 1000。初始容量 128 MiB，适用于小型项目。串口 root 仅用于本地 VM，关机可执行 `systemctl poweroff`。

- Niri 会话启动时通过 `spawn-at-startup` 以 `desktop` 用户打开一次 Zed，项目恢复沿用 Zed 的设置。关闭后不会自动重启。可按 Alt+F2 或 Super+Z 再次打开，Windows 宿主机拦截 Super+Z 时请用 Alt+F2。
- Ctrl 加反引号打开 Nushell 终端，Ctrl+Shift+G 查看 Git，编辑区按 Ctrl+Alt+C 启动 Codex ACP。首次会话创建缺失的 Zed 设置和快捷键文件，保留已有文件。
- Zed 配置和数据分别存放于 `~/.config/zed`、`~/.local/share/zed`，Git 使用 `~/.config/git/config` 或 `~/.gitconfig`，SSH 使用 `~/.ssh`，Codex 默认使用 `~/.codex`。用户盘含敏感数据时须单独保护，不要分发或提交。
- [codex-acp 0.16.0](https://github.com/zed-industries/codex-acp/releases/tag/v0.16.0) 内嵌 Codex 0.137.0（`f221438b691b8f749d98f22077c93ebe01923fbe`），通过标准输入输出使用 ACP v1。GNU/Linux 归档和源依赖锁文件由 `external/m4/install.sh` 固定校验。随包的 bubblewrap 用于 Linux 沙箱。无需独立 Codex CLI、Node.js 或 npm。
- 使用 systemd-networkd、resolved 与虚拟 RTC。系统 CA、OpenSSL 和 libcurl 支持 Git HTTPS、证书验证和网络诊断。OpenSSH 仅保留 SSH 客户端。沿用 BusyBox ash 兼容 Git 脚本和命令管道，按 `external/m4/tools.seed` 启用文件、文本、进程工具。
- 自动验收临时启动本机回环 HTTP 入口，仅接受指定的 hello.c 变更。由 smolvm 普通用户使用 SDK 编译、运行并核对输出；不执行来宾提供的命令。仅在空白测试盘中用 tee 核对真实 ACP 消息。不要在自动验收环境中登录。

M4 无账号验收已到达真实的 Codex ACP 认证提示。查看 `dist/m4/report.txt`、`audit.json`、`boot.log` 和 `resume.log`。验收时从测试盘提取完整窗口可执行 `7z e -y -odist/m4 dist/m4/test-home.ext4 agent-window.png`。不要对交互用户盘执行该操作。

### 权限与验收边界

Buildroot 默认给 BusyBox 4755。M0 有 applet 降权，M1、M2.1、M2.2 的精简配置关闭了该机制，M2.3、M3 继承 M2.2。M4 早期复现提权，之后曾单独覆盖。现在 external.mk 统一声明 root:root 0755，串口 getty 以 root 启动 login。镜像审计直接读取 ext 文件 inode，拒绝文件 capabilities 和未授权的特殊权限。仅允许受 dbus 组限制的系统总线激活助手 4750。日志目录的组继承不授予进程特权。M1 串口普通账号仅在测试快照创建。

M4 仍未配置用户 D-Bus 或密钥环，内置模型提供方可能报告未配置；不影响本地外部 ACP 进入认证页。账号相关验收见 TODO.md。

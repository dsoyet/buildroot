# buildroot

使用 Buildroot 构建最小化 systemd、Nushell、Wayland、Niri 和 Zed 系统。设计约束见 [SPEC.md](SPEC.md)，剩余问题见 [TODO.md](TODO.md)。

## 当前状态

- M0–M2.2：最小系统与 Niri 会话已通过验收。
- M2.3：已修复 Linux Venus 默认 DMA-BUF 呈现和窗口销毁死锁，未使用 wl_shm 回退；Win32 PBO 路径仍包含一次 GPU 拷贝。
- Windows Guest：已恢复 SSH，Venera 原始 QEMU 卡死已解除；中间构建通过 D3D11/12、Vulkan 绘制及读回。最终构建冷启动和关机通过，但桌面黑屏、重启异常仍未解决，RDP 仅验证协议协商。
- M3 使用 Zed 1.33.0，GPUI 仅启用 Wayland 和 Vulkan。移除通话、屏幕共享、音频和协作面板，默认关闭 AI、遥测、更新和扩展自动安装。

## 构建与验收

在已有 smolvm 构建环境中复用工具链和缓存：

```powershell
task build STAGE=m22
task export STAGE=m22
task test STAGE=m22
```

M2.3 使用固定源码版本构建宿主机修复版，复用 `dist/winq` 的原始 Alpha 10 发布包及 M0–M2.2 导出：

```powershell
task m23:host
task m23:linux
task m23:regress
```

- [virglrenderer 修复](https://github.com/dsoyet/winq-emu-virglrenderer/commit/f6b2373b275eb7554d5ede1b898df338920066b3)：Linux 已实测通过。
- [QEMU scanout 实验补丁](https://github.com/dsoyet/winq-emu-qemu/commit/67fc0008da2d6d8816f8cf347456423d42dc98bc)：Windows 呈现仍未通过，与修复版 renderer 配套使用。

完整源码版本、构建参数与 UCRT64 校验值由 `m23-build.py` 和 `m23.sha256` 固定。构建和诊断产物及详细验收报告位于 `dist/`（不提交）。

### M3 精简 Zed

Zed 基于 [v1.33.0](https://github.com/zed-industries/zed/commit/3b41dc26161f439597e42a189131869c46775d8c)。构建固定使用 [dsoyet/zed 的 buildroot 分支提交 `a598cd8e7e9bba8f6ecbfd609c7ea34e623dcf47`](https://github.com/dsoyet/zed/commit/a598cd8e7e9bba8f6ecbfd609c7ea34e623dcf47)。编辑器源码、默认设置、Linux 快捷键、工作区清单和 `Cargo.lock` 均在 fork 中维护。

[构建脚本](external/zed/build.sh) 校验归档和锁文件，使用 Rust 1.100.0 和 Cargo `--locked` 交叉编译 Linux `zed`。两项独立上游修改保留在此仓库：

- [GPUI](external/zed/gpui.patch) 固定在 [72729192](https://github.com/zed-industries/gpui/commit/72729192efec27c9f1072f5fba3c272dc38ee2fa)，使用 cosmic-text 自带的字体匹配，仅启用 Vulkan 渲染后端。
- [wgpu-hal 31.0.1](external/zed/vulkan.patch) 删除 Vulkan 的 Xlib、XCB 扩展请求与窗口表面创建路径。

在已有的 `buildroot` smolvm 中复用 `/storage/brhello/m22`、SDK 和下载缓存。若缺少 M2.2 输出，先执行上面的 `task build STAGE=m22`。M3 在独立的 `m3` 目录生成镜像，保留原始 M2.2 镜像。Windows 验收需要已验证的 `dist/m23/winq`，请保留该目录，无需重新部署宿主工具。

```powershell
task build STAGE=m3
task export STAGE=m3
task test STAGE=m3
```

`task test` 包含导出和镜像审计，在 WHPX 快照中验证 Niri、项目与文件打开、键盘输入、复制粘贴、保存、退出和重新打开。报告、串口日志和窗口截图位于 `dist/m3/`。

验收范围限本地编辑。未部署用户会话总线、密钥环或 Portal，启动时可能出现凭据服务不可用、TLS 验证器回退和前台任务延迟日志。未验证在线服务、其他平台或上游测试目标。前序回归使用已有导出，依次运行 `task m23:linux` 和 `task m23:regress`。

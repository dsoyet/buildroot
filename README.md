# buildroot

使用 Buildroot 构建最小化 systemd、Nushell、Wayland 和 Niri 系统。设计约束见 [SPEC.md](SPEC.md)，剩余问题见 [TODO.md](TODO.md)。

## 当前状态

- M0–M2.2：最小系统与 Niri 会话已通过验收。
- M2.3：已修复 Linux Venus 默认 DMA-BUF 呈现和窗口销毁死锁，未使用 wl_shm 回退；Win32 PBO 路径仍包含一次 GPU 拷贝。
- Windows Guest：已恢复 SSH，Venera 原始 QEMU 卡死已解除；中间构建通过 D3D11/12、Vulkan 绘制及读回。最终构建冷启动和关机通过，但桌面黑屏、重启异常仍未解决，RDP 仅验证协议协商。
- M3 尚未开始。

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

- [ ] 在 Windows Server 2025 跟踪 DWM 提交、Venera 共享资源及 Win32 PBO 的同一帧，定位扫描输出全黑并验证桌面及 Vulkan 窗口实际呈现。
- [ ] 捕获 WHPX 重启失败时的 MMIO 地址、完整指令和寄存器，修复 0F 11 解码失败并验证连续重启。
- [ ] 追踪 Venera 多设备场景的 Vulkan 分配类型、预算和资源释放，定位间歇性 VK_ERROR_OUT_OF_DEVICE_MEMORY。
- [ ] 定位 WHPX 下 M0、M1、M2.1 和 M2.3 偶发的串口登录前启动停滞，区分内核调度、虚拟中断与串口等待。
- [ ] 用户在独立 M4 用户盘手动完成 ChatGPT 账号认证后，复测真实模型首响、会话关闭与重建、认证跨重启、Agent 工具权限和沙箱边界。在可丢弃项目和独立 buildroot 克隆中验证 Agent 自主修改、远程构建、测试与 Git Diff。

- [ ] 定位 Venus 导入 WebGPU Canvas DMA-BUF 时 Dawn DmaBufImporter::GatherMemoryRequirements 中的 SIGABRT，验证动态呈现、尺寸变化及 SDL 连续像素。
- [ ] 通过 task m51:extended 验证多窗口并发绘制、标签切换后 GPU 资源恢复、窗口重建、重复重启及完整浏览器生命周期。
- [ ] 跟踪 Chromium 与 Zed 并行运行的 GPU 资源泄漏、内存和帧率，开展性能优化并执行 M0–M4 大规模回归。

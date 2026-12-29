- [ ] 在 Windows Server 2025 跟踪 DWM 提交、Venera 共享资源及 Win32 PBO 的同一帧，定位扫描输出全黑并验证桌面及 Vulkan 窗口实际呈现。
- [ ] 捕获 WHPX 重启失败时的 MMIO 地址、完整指令和寄存器，修复 0F 11 解码失败并验证连续重启。
- [ ] 追踪 Venera 多设备场景的 Vulkan 分配类型、预算和资源释放，定位间歇性 VK_ERROR_OUT_OF_DEVICE_MEMORY。
- [ ] 定位 WHPX 下 M0、M1、M2.1 和 M2.3 偶发的串口登录前启动停滞，区分内核调度、虚拟中断与串口等待。
- [ ] 用户在独立 M4 用户盘手动完成 ChatGPT 账号认证后，复测真实模型首响、会话关闭与重建、认证跨重启、Agent 工具权限和沙箱边界。在可丢弃项目和独立 buildroot 克隆中验证 Agent 自主修改、远程构建、测试与 Git Diff。

## M5.2 后续独立任务

- [ ] 从 `task m52:test` 的 CDP 脚本扩展数小时 WebGPU 与 WebGL2 负载，按时间关联 GPU 进程和桌面帧。
- [ ] 使用独立测试盘批量重启 WHPX 和 Chromium，复查早期 Alt+F3 启动、关闭超时及退出时 VirGL sampler handle 错误。
- [ ] 将 `task m51:extended` 的并发场景移植到 M5.2，覆盖多窗口、多标签、Canvas 尺寸变化和资源重建。
- [ ] 从 `task m52:run` 跟踪 Chromium 与 Zed 并行运行时的长期显存增长、句柄及资源释放。
- [ ] 基于 `external/m52/venus-canvas.patch` 跟踪 SyncFD、Vulkan 布局转换与 Win32 PBO，评估同步及零拷贝优化。
- [ ] 以 `task m52:test` 为基线开展启动、帧率、延迟、CPU 和内存的全面性能基准。
- [ ] 使用 `task test STAGE=…`、`task m23:regress` 和 `task remote:test` 执行 M0–M5.1 完整回归。
- [ ] 从 `dist/m52-guest/audit.json` 的包清单及运行映射筛查可裁剪依赖，逐项验证。

## M6–M8 后续独立任务

- [ ] 使用有明确许可的更大拼音词库，评估候选质量并优化个人词频排序。
- [ ] 优化文件管理器目录读取与列表渲染，在大文件和超大目录上做压力测试。
- [ ] 按应用需求扩展完整 Portal 生态及沙箱文档授权。
- [ ] 测量音频延迟与长时间播放稳定性，验证多设备热插拔及输出切换。
- [ ] 实现麦克风与音频录制的授权和设备管理。
- [ ] 实现蓝牙音频。
- [ ] 接入并验证视频硬件解码。
- [ ] 在 M8 集成桌面执行数小时 GPU 稳定性测试。
- [ ] 在独立测试盘进行 M0–M8 完整回归。

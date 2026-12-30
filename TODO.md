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
- [ ] 在 M8 集成桌面执行数小时 GPU 稳定性测试。
- [ ] 在独立测试盘进行 M0–M8 完整回归。

## M10 后续独立任务

- [ ] 用 `task m10:test` 的 CDP 和双帧读回扩展长时 GPU、内存和混音稳定性测试，记录实际显示与 GPU 重置。
- [ ] 从 M10 的 networkd、resolved 和 Wi-Fi 日志排查间歇 DNS 超时，验证长期联网及重连。
- [ ] 以 `task m10:build` 和 `task m10:test` 为入口，在独立时段测量启动、交互、帧时及功耗，按瓶颈优化。
- [ ] 在固定屏幕亮度和工作负载下测量电池续航，逐项评估省电策略。
- [ ] 在授权的持续负载下验证温控、风扇和降频，评估散热策略。
- [ ] 在独立测试盘通过各阶段 test 入口执行完整历史回归，另用 Live 的 `task m10:update` 验证更新后用户数据和设备配置保留。

## M11–M13 后续独立任务

- [ ] 基于 `task m11:test` 扩展长时播放、音画同步和分辨率切换，结合 Xe 跟踪核对 DMA-BUF 内部复制及功耗。
- [ ] 用许可明确的 HEVC Main/Main10 短样本验证浏览器播放，另行评估 Vulkan Video 路径。
- [ ] 配合 `task m12:test` 实测 AC 插拔、低电提示和屏幕亮度键，结合固定工作负载开展续航测量。
- [ ] 在独立授权下评估休眠、充电阈值及风扇曲线支持。
- [ ] 基于 `task m13:test` 扩展常见 TUI 兼容性、百万行输出和字形缓存压力测试，测量交互延迟及帧率。
- [ ] 在独立测试时段用 `task ux:live-update`、`task ux:test` 做恢复演练和跨版本回归，现场确认内屏、实体输入与扬声器。

## M14–M17 后续独立任务（另行授权）

- [ ] 以 `task m14:test` 的样本生成和 Xe 计数为入口，扩展长时音画同步、8K 和高帧率测量，另测不兼容 modifier 时的 VA GPU 复制。
- [ ] 以 `task m15:test` 为入口，在有备用管理连接时实测新网络加入、断开、重连和遗忘，核对重启后的本机配置。
- [ ] 单独测量 `panel` 和 `panel settings` 长时空闲资源占用及高频界面更新。
- [ ] 在场时使用 `power suspend` 和 `task m16:test` 分别验证实体电源键、合盖、开盖和自动挂起策略，核对 intel-hid 按钮能力警告以及 S0ix 驻留计数。
- [ ] 独立安排多轮睡眠、整夜待机及电池耗电测量。
- [ ] 在本机 Terminal 中用 `os update`、`os rollback` 完成 tty2 人工确认及超时拒绝，另行验证 `os cancel`、`os resume` 与构建中断恢复。
- [ ] 在隔离恢复环境用 `external/m17/bundle.py` 生成配套 UKI、模块和系统文件，演练更新中断、Live 恢复、BootNext 验证及整套回滚。

## M18 后续

- [ ] 独立 Cargo 浏览器具备网页认证能力后，验证 Zed 的 Codex ACP 授权跳转和回调。

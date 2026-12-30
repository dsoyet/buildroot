# buildroot

## 1. 项目定位

本项目使用上游 Buildroot 构建一个个人可完全控制、面向现代硬件的最小化 Linux 系统。项目不是通用发行版，不以兼容所有既有 Linux 软件、提供完整桌面环境或维护通用二进制软件仓库为目标。

通过源码、配置、补丁和自动化任务定义系统，构建针对不同设备的完整镜像。使用 AI 辅助开发缺失的功能，而不是为少量需求引入庞大的传统软件栈。

以第 17 节的 M23 正式 Release 为灾难恢复基线。保留 M0–M22 的历史记录及入口，历史镜像的保留和回收以第 18 节为准。

### 1.1 设计原则

- 最小化功能、权限、依赖和复杂性；不为未经确认的需求预装软件。
- 优先使用现代标准、原生接口及维护良好的底层组件；优先复用成熟实现，不为追求语言统一而重写必要的软件。
- 兼容性以明确需要的功能为边界；不因传统 Linux 软件的普遍习惯而默认引入其全部依赖。
- 系统级软件、驱动、服务、配置和补丁由本项目定义，通过重新构建镜像部署；允许按设备选择配置。
- 不强制不可变根文件系统、原子化更新、回滚快照、特殊磁盘布局或运行时系统包管理器。
- 资源占用和响应速度以实际测量为依据；仅在功能正确的前提下优化。
- SPEC.md 是唯一权威设计规范。设计变更须经人类授权，先修改规范再修改实现；Agent 自主决定未约束的实现细节。修复实现偏差不修改规范。

## 2. 技术架构

| 层级 | 选择 | 约束 |
| --- | --- | --- |
| 系统构建 | Buildroot | 使用上游版本与 BR2_EXTERNAL |
| 内核 | Linux | 按设备配置内核与驱动 |
| ABI / C 运行库 | glibc | 保留主流 Linux 二进制兼容基础 |
| 交叉编译 | 已有 GCC / binutils / glibc 工具链 | 兼容时复用现有 SDK |
| Init、服务、设备 | systemd、udev、journald | systemd 为唯一 PID 1 |
| 网络 | systemd-networkd，必要的 DNS 组件 | 不默认安装 NetworkManager |
| 交互 Shell | 普通用户默认 Nushell，维护使用 POSIX sh | Nushell 由用户 Cargo 管理 |
| 基础用户态 | 按需选择原生工具、Rust 工具及最小兼容组件 | 不预装完整 GNU 或 BusyBox 工具集合 |
| 图形基础 | DRM/KMS、Mesa、Wayland | 不支持 X11/XWayland |
| 窗口管理 | Niri | 纯 Wayland 会话 |
| 编辑器 | 暂不指定 | M19 不提供 IDE |
| AI 开发 | 原生 Codex CLI | Terminal 直接使用，凭据保存在用户盘 |
| 用户应用 | Nushell、Niri、Terminal、Files、Player、Pinyin、Panel、Codex CLI、uv、Deno、mise | 用户在启动后的 Linux 内使用 Cargo 管理 |

M19 基础系统只提供 OS 基础设施。桌面、开发项目和个人状态位于持久盘。表中列出长期选型并不授权提前实现。

### 2.1 依赖边界

所有阶段最终目标文件系统均不得安装或运行以下传统图形软件栈：

- X11、Xorg、XWayland、Xlib、XCB 及其 X11 客户端库和兼容层。
- GLib、GObject、GIO。
- GTK、Qt、Cairo、Pango。
- GNOME、KDE 桌面环境及依赖上述组件的框架。

此约束覆盖直接依赖、传递依赖、静态链接或内嵌实现中的上述组件，以及运行时动态加载的可选模块。不得通过删除运行时必需的库来伪造达标镜像，也不得为保留某项非必要功能绕过约束。

允许使用 Wayland、libdrm、Mesa、Vulkan、EGL、GBM、libinput、libxkbcommon（不启用其 X11 后端）、字体及文字塑形库等必要的独立实现。仅用于原生 Wayland 的键盘布局数据不视为 X11 运行时。D-Bus、systemd、XDG 标准及 Portal 机制本身不属于禁用项，但其实现不得破坏依赖边界，并且只在确有需求时引入。

host 构建工具、上游源码目录、交叉工具链 sysroot 和下载缓存不是最终目标文件系统；其自身的依赖不受目标运行时禁区限制。构建过程仍须避免不必要的 host 工作。

早期阶段不需要蓝牙、音视频通话、屏幕共享、桌面录制、打印、传统桌面套件、通用文件管理器或完整 Portal 集合。不默认安装 BlueZ、PipeWire、WirePlumber、PulseAudio、ALSA 用户态工具或相关服务。将来如果需要声音等功能，应单独批准其实现范围。

### 2.2 运行时与 Shell

- glibc 保留，不以替换 libc 为本项目目标。
- systemd 是唯一 init/服务管理系统；按阶段启用必要的 unit、udev、journald、networkd 等功能。
- M1–M17 的 Nushell 是人机交互使用的默认登录 Shell；配置由本项目管理，启动时无需下载插件。
- Bash 不作为目标系统默认工具，也不预装到目标镜像。
- M18 始终提供最小 BusyBox 和 POSIX sh。此前如第三方运行时组件确需 POSIX Shell，则提供最小的 /bin/sh 实现，例如 Dash 或只含必要 applet 的 BusyBox；逐项说明必要性，不把 /bin/sh 指向 Nushell。只有验证无依赖时才完全删除 POSIX Shell。
- 不为达成所谓全 Rust 系统而替换稳定、必要的 C/C++ 组件。优先使用简洁、可靠的现有实现。
- 保留启动、登录、网络诊断、文件操作、进程诊断及故障排查所必需的最小工具。
- M18 依第 12 节集成原生开发链。此前不在基础镜像中安装 GCC、binutils、Rust 编译器、目标开发头文件、静态开发库、构建系统、cargo、uv、bun 等开发工具，除非对应开发阶段明确需要。
- 用户级项目可以在需求明确后使用 cargo、uv 等语言工具管理自己的依赖；它们不是系统软件包管理器。

## 3. 构建架构

### 3.1 初始基线

当前已通过 M0 验收（依据已有构建报告）：

- Buildroot 2026.11，Linux 6.18.7，x86_64，内部 GCC/glibc 交叉工具链。
- Windows 上通过 smolvm 完成首次构建，用时 23 分 27 秒（含源码下载，不含依赖安装及启动验收）。
- bzImage 约 6.34 MiB，rootfs.ext2 60 MiB，持久盘使用约 16.51 GiB。
- 已通过 Windows 原生 QEMU 11.2.0、WHPX 启动与串口登录测试。
- /usr/bin/hello 可执行并输出 Hello, Buildroot!。
- 已有自动化入口 task build、task export、task test，构建报告、串口日志及镜像位于 dist/。

这组数据用于基线比较，不是后续版本必须保持的固定体积或耗时。落地前先检查实际本地项目与构建环境，保留仍适用的已有实现和缓存；报告与实际不一致时，以重新核实的事实为准。

### 3.2 上游与项目配置

- 以 Buildroot 2026.11 为当前基线，固定上游版本、第三方源码版本及必要校验值。升级上游需单独批准并重新验收。
- 使用 BR2_EXTERNAL 管理项目自己的 defconfig、软件包、补丁、内核配置或片段、rootfs overlay、systemd unit 和必要的生成逻辑。
- 优先使用上游已有软件包及配置；仅在确有需求时新增包或补丁。不得直接对未记录的上游源码、生成目录或最终镜像进行手工修改作为长期实现。
- 自定义修改应能从干净源码重新应用；将补丁和来源纳入版本管理。
- 保存有效的最小 defconfig 和设备差异；新增配置时避免为各设备复制维护整套相同配置。
- 生成目录可被清理并通过项目配置重建；用户文件与凭据不属于构建输入。

### 3.3 构建宿主与存储

当前宿主为 Windows CS64；使用已有 smolvm Linux 虚拟机构建，不依赖 WSL、Docker Desktop 或嵌套虚拟化。

现有虚拟机参考配置：

```toml
image = "public.ecr.aws/docker/library/debian:stable-slim"
cpus = 16
memory = 49152
storage = 200
overlay = 16
net = true
workdir = "/host"
```

- 优先复用正在使用的 smolvm、持久磁盘及已安装的构建依赖。虚拟机具体资源可以在明确需要时调整，不写死为项目架构要求。
- 在虚拟机内的持久 Linux 原生文件系统构建，确保符号链接、大小写、权限和可执行位等语义正确。Windows 共享目录用于项目交换和产物导出，不作为 Buildroot 大型构建输出目录。
- 复用下载缓存、ccache、可复用的源码及 SDK；不要因改变目标软件包而无条件删除缓存或执行全量重建。
- 不在 smolvm 内运行 QEMU 进行启动验收，不要求 KVM；不重复编译没有实际用途的 host-qemu。
- 构建可以利用分配的全部核心与可用内存。持久缓存优先，RAM 临时目录仅在测量证明有益并且不影响增量更新时使用。

### 3.3.1 可选远程构建节点

在保留 Windows smolvm 构建的基础上，允许使用 SSH 管理 7945HX 上独立的 Linux 容器，优先复用 NixOS 已有工具与原 Debian 环境。root 仅用于管理，构建以普通用户运行。地址通过配置提供，凭据不进入仓库、迁移数据或镜像。保留原盘，按 Linux 文件语义迁移源码、缓存、工具链和输出，维持绝对路径，核对关键哈希、版本、GN 参数和 Ninja dry-run 后增量续建。不得因迁移默认修改工具链或浏览器功能。

Taskfile 提供环境检查、增量同步、断线后持续构建、状态与日志查询、正常暂停恢复、失败现场保留及哈希核验导出。按节点实时资源选择并行度。区分迁移、增量和完整构建的耗时与资源数据。远端仅负责构建，图形验收仍在 CS64 原有 WHPX/SDL 环境执行。

### 3.4 交叉编译工具链复用

M0 已完成的 GCC/glibc 交叉工具链是优先复用的资产。

- 检查原工具链架构、ABI、glibc、编译器、内核头版本以及线程、动态链接、SSP 等特性是否满足新配置。
- 优先从 M0 输出导出可重定位的 Buildroot SDK，按需完成 SDK relocation；后续配置使用 Buildroot 支持的外部工具链模式。
- 将工具链及所需版本信息保存在持久目录，记录其来源，不提交 SDK 二进制文件。
- M1 应使用独立输出目录，防止旧 init skeleton、软件包或 rootfs 文件残留。保留 M0 配置与重建能力。
- 在工具链兼容时，不重新构建 GCC、binutils 和 glibc 工具链；目标运行时可以从现有 SDK 正常安装必要文件。
- 缺少 Rust 等 host/交叉开发工具时，允许安装或构建必要工具；不得将 host 构建工具误计为目标依赖。
- 仅在经验证的 ABI、特性或版本不兼容时才提出重建工具链的方案，说明原因并经人类批准。

### 3.5 设备配置及产物

初期仅支持 x86_64 QEMU 测试配置。后续按真实设备添加专用配置，复用公共用户态定义，根据硬件选择内核驱动、固件、CPU 特性及镜像布局。不同设备不能复用不兼容的 SDK。

- 早期使用现有 Linux 内核与扩展文件系统镜像，QEMU 通过直接加载内核和 rootfs 启动；暂不要求 UEFI 或 bootloader。
- M18 真机按第 12 节执行。历史真机按第 8 节限定的设备、分区与启动方式安装。其他物理盘及引导变更仍需单独授权。
- 系统更新通过修改项目定义、重建、验证并部署对应镜像。用户数据和运行时状态必须与可重建系统区分，设备密钥不进入镜像源码或公共仓库。
- 允许阶段性保留普通可写根文件系统；不承诺现阶段实现某种自动迁移或原子更新机制。

## 4. 项目管理与开发流程

仓库名为 buildroot。仓库维护项目特有配置和自动化逻辑，不维护上游 Buildroot 完整副本。

- SPEC.md：项目唯一权威规范。
- Taskfile.yml：开发、构建、导出及验收入口。
- br2-external/：项目的 Buildroot external tree，包括所需 defconfig、overlay、包和补丁。
- .gitignore：忽略生成产物、缓存、SDK、临时日志、构建目录及秘密信息。
- dist/：导出到宿主的镜像、必要的启动验收工具及报告；不提交 Git。

沿用现有结构；仅在必要时增加目录或自动化入口，不为目录设计本身制造额外工作。

最低任务契约：

| 任务 | 行为 |
| --- | --- |
| task build | 在已有 Linux 构建环境执行选定配置，复用持久缓存；失败时返回非零 |
| task export | 将选定配置所需镜像和验收产物导出至 Windows 的 dist/ |
| task test | 导出并通过 Windows 原生 QEMU WHPX 自动验收；失败时返回非零 |

必要时允许追加配置选择参数或任务，但默认流程保持简单。自动化优先采用 Taskfile 和可移植工具，避免不必要的平台专用脚本；现有可靠实现可以继续使用。

每一阶段只实现该阶段的功能与必要前置依赖。不持久化非必要过程文档。验收记录及构建报告生成至 dist/，提交版本管理的内容以重建系统所需的最少文件为限。

## 5. 开发阶段

### M0：构建链与最小系统

状态：已有实现和通过的验收报告，需保留其回归测试。

交付与验收：
- 通过 smolvm 构建可启动的 x86_64 Linux 内核及 glibc rootfs。
- 通过 Windows QEMU WHPX 启动，由串口确认系统正常登录。
- /usr/bin/hello 正常执行，输出 Hello, Buildroot!。
- 保留可复用的交叉工具链及构建缓存。

### M1：最小 systemd + Nushell 系统

目标：在复用 M0 交叉工具链的前提下完成无图形栈的现代 Linux 基础系统。

功能：
- systemd 作为 PID 1，udev 和 journald 正常工作。
- Nushell 直接作为测试用户的交互登录 Shell，支持 UTF-8、文件、进程、外部命令、结构化数据及管道。
- 仅保留必要的 systemd 可选功能、Nushell 功能与兼容工具。使用 Buildroot 上游包或可维护的小补丁，尽量消除不需要的依赖。
- QEMU 虚拟网卡通过 systemd-networkd 获取 DHCP IPv4 地址和默认路由，DNS 正常解析；按需要选择最小解析方案。
- 暂不引入图形、登录管理器、桌面、音频、Wi-Fi、蓝牙或中文输入法。
- 保留 M0 的功能回归测试，不要求将 hello 作为最终真机系统的永久应用。

验收：
1. 确认实际复用了兼容的 M0 SDK，使用独立 M1 输出目录。
2. task build、task export、task test 均通过，QEMU 强制 WHPX。
3. 自动验证 /proc/1 对应 systemd；检查必要服务、udev、日志及异常失败 unit。
4. 串口登录后直接进入 Nushell，验证结构化数据、文件读写、进程查询、外部命令与管道。
5. 验证 DHCP 地址、默认路由和可控的 DNS / 网络测试；环境网络不可达时明确报告实际原因，不将其伪造为通过。
6. 验证 hello 及依赖禁区检查；确认 /bin/sh 等兼容组件的实际用途。
7. 报告实际包清单、启用服务、构建耗时、内核和 rootfs 大小、文件系统实际占用、空闲内存及保留的传统工具。

### M2：原生 Wayland 图形基础

目标：在 M1 基础上启动最小 Niri 桌面会话。

范围：
- 按需启用 DRM/KMS、Mesa、Vulkan/EGL/GBM 等图形能力、Wayland、libinput、键盘及最小字体资源。
- 只启用必要的 GPU 驱动和软件渲染后端；按设备配置，避免默认编译所有驱动。
- 使用原生 Niri，按需配置 systemd-logind、用户会话及 D-Bus；不默认安装 display manager。
- 支持非 root 图形会话、显示输出、键盘鼠标、窗口管理与最小 Wayland 测试客户端。
- 不安装 XWayland；测试依赖禁区及实际原生 Wayland 连接。

验收：成功启动 Niri，验证输入、窗口操作、应用绘制与退出/重启。如 QEMU 图形能力不足，可单独制定受控真机测试方案；必须区分软件渲染、虚拟 GPU 和真实硬件加速，不把软件渲染冒充硬件验收。

### M3：精简 Zed

目标：在 Niri 中运行原生 Wayland Zed，作为首个核心图形应用。

范围：
- 固定选定 Zed 版本，使用上游支持的编译目标和 feature；如不足，以可维护补丁移除非必要依赖或功能。
- 保留本地文件与项目打开、编辑保存、文本渲染、基本快捷键、剪贴板、必要 GPU 渲染能力。
- 优先禁用 X11 后端，以及不需要的 WebRTC、语音通话、屏幕共享等功能；不因保留这些功能引入禁用图形依赖。
- 仅在需要时引入符合依赖边界的 Portal、文件选择接口或替代实现；不要求立即完成通用桌面集成。
- 依赖禁区不能满足时停止并报告具体依赖链、补丁方案或功能取舍，不擅自放宽规范。

验收：在 Niri 中启动 Zed，打开项目、编辑并保存文件、重新打开验证，检查 GPU 后端和 Wayland 连接，验证最终镜像无禁用组件。

### M4：Zed + Codex ACP 开发环境

目标：在所构建的 Linux 系统内通过 Zed 启动 Codex ACP，访问真实项目并继续开发系统。

范围：
- 按实际 Zed/Codex ACP 版本确定必要运行时与开发工具，优先采用 glibc 兼容的现成可执行文件或可重现安装方式。
- 支持网络、HTTPS 信任链、Git、项目文件读写和必要的外部命令。
- 不将模型凭据、GitHub Token、SSH 私钥、账号数据或个人目录写入公共仓库及通用系统镜像。
- 具备最小的项目构建与测试操作路径；允许先通过外部 Linux 构建宿主远程执行完整系统构建，不强制目标设备自身承载全部 Buildroot 开发工具链。

验收：以普通用户在 Zed 中建立 ACP 会话，对专用测试项目完成一次可核查的文件修改与必要验证；检查凭据隔离。M4 是本项目首个实际可用目标。

### M5.1 原生 Wayland Chromium

本轮交付仅按以下最小范围验收，优先于下文的完整验证计划。确认普通用户原生 Wayland 窗口、公网 HTTPS、硬件 WebGL2 实际绘制、Dawn 硬件 WebGPU 一次离屏绘制与计算并读回、CDP 基本控制、禁用依赖及沙箱审计和必要的前序冒烟。允许复用同一镜像已有证据，记录已知故障及未覆盖路径。动态 WebGPU Canvas、并发、恢复、完整生命周期、性能和大规模回归留作独立扩展测试。系统依赖、安全和硬件判断边界不变。

在 M4 上独立构建 m51，保留 M0–M4 输出、SDK、缓存、Zed 自启动及 Alt+F2、Super+Z。仅 Alt+F3 启动浏览器，关闭后不重启。沿用 XDG 持久化，保护原 home.ext4，扩容须保留原盘并记录容量和占用。重启验证设置、持久 Cookie、Local Storage、IndexedDB。

1. 选择正式稳定源码，固定归档、SHA-256、DEPS、第三方版本、工具链和 GN 参数。记录实际 GN 图及各项裁剪、依赖链与独立补丁。第 2.1 节适用于所有子进程和可选模块。优先关闭传统主题、文件对话框、Portal、密钥环、通知、打印、蓝牙、屏幕及音视频采集、自动更新、同步和非必要遥测、崩溃上传与后台服务。尽量保留 WebRTC 网络能力及正常 Web 兼容性。不要求 DRM、完整编解码、视频硬解或完整输入法。
2. 普通用户在无 DISPLAY 的 Niri 会话通过 Ozone Wayland 运行多进程浏览器。验证内核命名空间、共享内存、seccomp 和实际沙箱、身份与加载库。禁止默认关闭沙箱、GPU、证书检查或强制软件路径，诊断参数单列。实测窗口管理、地址栏、标签切换与重建、键鼠、持续滚动、剪贴板、缩放、退出和重开。
3. 验证 GPU 合成、网页绘制、WebGL/2、Canvas 和 CSS 动画、资源释放与重建。结合 chrome://gpu、CDP、进程映射、客体驱动、ANGLE/Skia 后端、宿主 QEMU GPU 引擎和 SDL 连续像素变化。拒绝软件渲染替代，默认 DMA-BUF 失败须保留复现。
4. 安全上下文下验证 navigator.gpu、适配器、设备、Dawn 后端和客体 Vulkan，优先 Venus。分别执行 WGSL 渲染纹理中心与背景读回、计算缓冲区全量比对、动态 Canvas 实窗连续帧与调整大小及标签恢复。覆盖管线、提交、同步和资源释放。记录设备限制或阻止原因，不盲目解除限制。
5. 完整 CDP 默认关闭，仅显式启用客体回环或受控管道及独立用户目录。实测 Browser 版本、适用时命令行、SystemInfo、Target 枚举创建附加关闭、Page 导航布局截图与像素、Runtime、Network、DOM、Input 和退出。可控本地页面及公网 HTTPS 覆盖 HTTP、DNS、系统信任链、无效证书拒绝、HTML/CSS、JS、模块、Fetch、Wasm、WebSocket 和持久存储。

通过 Taskfile build、export、audit、test 指定 STAGE=m51 及 m51:run，产物仅在 dist/m51。沿用 README 固定的原生 WINQ-EMU 11.2.0 和 virglrenderer、WHPX、host CPU。记录 VM 配置，按第 6 节审计并核查特殊权限和 capabilities。记录下载量和耗时、host 依赖、完整与增量编译时间、内存和磁盘峰值、二进制和资源体积。与 M4 比较镜像实际占用、冷暖启动、空白页和并行 Zed 的进程树 RSS/PSS、GPU 进程内存、空闲 CPU、帧率和稳定性。另验证文件下载、网络事件、多窗口及多标签并发渲染、WebGL2 和 WebGPU 动态三角形像素读回与实际显示、浏览器重启后的资源释放。完整扩展验收要求全部功能、硬件证据、依赖审计及 M0–M4 回归通过。M4 仅要求无账号 ACP 初始化及持久化。

### M5.2 原生 Vulkan 显示与 WebGPU Canvas

复用 M5.1 客体，独立部署并校验 Core V2.7 native-min 与配套 renderer。Windows 宿主使用 WHPX、host CPU、单一 Win32 Vulkan 窗口（-display win32-vulkan），从启动至 Niri 保持同一窗口。核查构建配置、PE 导入和运行模块均无 SDL 依赖。保留 VirGL、Venus、默认 DMA-BUF、键鼠、缩放和正常关机。通过必要验收后作为新阶段默认配置，保留 M5.1 SDL 回退、镜像及用户盘，M5.2 使用独立数据盘。提供 task m52:build 和 task m52:run。

用同一镜像对比旧版与新版，依据崩溃栈及资源导入证据修复动态 WebGPU Canvas。保留原生 Wayland、硬件加速、沙箱和 TLS 校验。以硬件 Adapter、计算读回、数秒内不同画面与宿主真实窗口对应像素为凭证，禁止用软件渲染、共享内存回退或逐帧 CPU 读回代替 DMA-BUF 呈现。验证 HTTPS、WebGL2、CDP、浏览器关闭再打开，冒烟检查 Niri、Zed 文件保存、Nushell Terminal 及 Codex ACP 初始化和认证界面。复用未受影响的有效证据，审计变更涉及的目标文件及依赖。长时负载、重复重启、全面回归及性能优化另行安排。

### M6 原生 Wayland 拼音

以 M5.2 为稳定基线。针对 Niri、Zed 编辑器及其 Nushell Terminal、Chromium 地址栏和网页输入框，核查固定版本 text-input-v3、input-method-v2、必要时 virtual-keyboard。以原生 Wayland 和轻量 GPU 窗口显示跟随光标的候选，处理焦点、组合、提交和上下文。优先 Rust 与可复用引擎，采用明确授权词库。支持中英文切换、全拼常用字词、数字选词、翻页、中文标点、退格、回车、取消，持久化配置及个人词频。用真实按键逐一验证选词、提交和焦点，禁止剪贴板代输。

### M7 原生文件管理与选择

Rust 原生 Wayland 键盘列表，用 Niri 快捷键启动。支持上级与路径导航、名称排序、大小、修改时间、隐藏项、单选多选、新建文件及目录、重命名、复制粘贴、移动、确认删除、打开文件、Zed 打开文件或目录、Chromium 打开 HTML 和当前目录终端。保护路径、符号链接、权限和冲突，未经确认不得递归删除。
共用 UI 支持打开单个及多个文件、目录、保存、类型过滤、取消和覆盖确认。核查实际调用，按需实现同用户最小 FileChooser Portal 或直接集成，保留沙箱及访问授权。验证真实文件操作、中文名、Zed 打开、Chromium HTML 上传、保存及取消。

### M8 音频输出与集成

使用现有无 SDL QEMU 的 Windows 原生输出、必要内核驱动和最小用户态，优先验证直接 ALSA，按需引入裁剪的 PipeWire、协议兼容和会话策略。systemd 管理必要服务，普通用户自动获得默认输出，支持命令行音量及静音。只做播放。用短本地信号验证原生、Chromium HTML Audio 与 Video 音轨、音量及静音，宿主需有真实信号证据。
保留 M5.2 镜像、原数据盘和阶段可复现入口，M8 汇集通过的功能。持久化用户配置、词频、浏览器资料、项目和文件。验收只用独立测试盘，包含 Niri、Zed、Chromium、上述核心功能、短动态 WebGPU、变更依赖与权限审计和正常关机。复用既有有效证据，不开展长测、全面回归及专项优化。

独立 GPU Terminal、Wi-Fi、笔记本电源管理、真机固件及真机安装更新仍未授权。后续功能仍需按变更范围验证最小依赖原则和适用的关键回归。

## 6. 验收与质量约束

### 6.1 启动测试

- 启动验收在 Windows 原生 QEMU 中执行，显式指定 -accel whpx，禁止自动回退 TCG。
- 不在 smolvm 中启动 QEMU，不依赖嵌套虚拟化。
- 通过串口或对应阶段明确的测试接口进行自动化验证，设置合理超时；失败时保留日志、返回非零并清理测试进程。
- 早期测试镜像允许受控的串口 root 登录，仅供本机验收；不得将无密码 root 登录作为网络暴露或实际设备的默认安全策略。
- 测试应验证行为、接口契约及不变量，而非堆积无目的的测试用例。
- 新阶段必须保留前序仍适用的关键回归测试。不得以更改断言或禁用失败测试来宣称通过。

### 6.2 目标依赖审计

每个阶段均对最终打包镜像或与之对应、经确认一致的目标文件系统执行检查：

- 记录目标软件包清单及可识别的传递依赖；区分 host 包和 target 包。
- 扫描目标文件、SONAME、ELF DT_NEEDED、解释器及递归共享库依赖，检查禁用组件和缺失库。
- 对静态链接、内嵌依赖及动态加载库结合构建配置、源码依赖和实际运行路径审计；仅凭文件名或 ldd 结果不足以证明完全不依赖。
- 检查禁用后台服务、意外引入的开发工具和冗余运行时组件。
- 无法验证的项目应明确标记未验证；不得将未验证写成通过。

### 6.3 构建记录

每阶段输出简洁报告，至少包含：

- 构建配置、Buildroot/内核及核心组件版本。
- 工具链实际复用情况、缓存命中情况（可获得时）、本次构建耗时。
- 内核、rootfs 镜像大小与目标文件系统实际占用（区分预分配大小）。
- 系统空闲内存（注明测试 VM 配置及测量口径）、启用服务、软件包及关键依赖清单。
- 自动验收结果、异常、未实现功能和设计约束是否满足。

报告使用可复现测量，性能优化不预设任意指标。未得到实际测量结果不得宣称优化成功。

## 7. 明确的非目标

- 构建面向所有用户、所有硬件和所有 Linux 应用的通用发行版。
- 兼容 Xorg/X11 软件或传统 GTK/Qt 桌面生态。
- 重写 Linux、systemd、glibc、Mesa、Niri、Chromium 或 Zed 的全部实现。
- 引入系统包仓库、包管理守护进程、通用依赖求解器或发行版级升级框架。
- 强制使用某种特殊磁盘格式、不可变根分区或原子化更新机制。
- 在首个可用目标前实现完整桌面、全硬件适配、蓝牙、通话、屏幕共享或全部输入法功能。
- 在无明确功能需求时追求所有组件均使用 Rust，或为减少镜像大小破坏功能完整性。

## 8. 历史执行边界与 M10

CS64 控制 7945HX 增量构建独立 UX5406SA Profile。复用 M8 用户态、SDK、Linux 6.18、Mesa、Chromium 和 Rust 缓存，保留全部 VM Profile。以 Live ISO 实测为准，仅加入必要驱动及固件。

- Core Ultra 7 258V 的 Arc 140V 使用 Xe KMS、Iris、ANV、EGL/GBM 和 DMA-BUF，在 eDP-1 运行普通用户 Niri、Zed 和沙箱 Chromium。排除虚拟 GPU 驱动和无条件 Venus 特例。
- Intel 8086:a840（实机识别为 BE201）使用 iwlwifi、精简无线客户端、networkd DHCP 与 DNS。凭据仅留设备受限文件，SSH 仅接受 bestnix operator 公钥。支持内置键盘、ASUF1208、USB HID、亮度、SOF SoundWire 双声道播放、dmix、音量及静音。沿用依赖禁令，排除 NetworkManager、BlueZ、PipeWire、PulseAudio 和 WirePlumber。
- 核对 Samsung MZVL21T0HCLR-00B00 S676NL0W386565，只在已有 ext4 p5（PARTUUID ce20d5cf-ac56-402d-b46a-7c7953a1a602）部署保留元数据的文件树，更新保护用户数据和设备配置。ESP p1（7d25cbf4-682c-4b77-af05-6e288761c630）只写 EFI/Linux 下 Buildroot 专用文件。禁止重新分区、格式化或改动其他分区及 Ventoy。
- systemd-stub UKI 包含内核、必要 initrd、根 PARTUUID 命令行和 os-release。UEFI 直启 buildroot.efi，更新保留 buildroot-previous.efi。核查哈希、固件及启动项，独立启动项首次用 BootNext，保留 BootOrder 和安全设置。启动或 SSH 失败即停止重启，由 Live ISO 恢复。
- 仅做真机核心验收，检查启动、存储、自动联网及 SSH、内屏与输入、Zed 编辑保存、ACP 认证界面、HTTPS/CDP、Intel 实机 WebGL2 和动态 WebGPU Canvas 读回及画面、中文输入、文件管理与选择、音频、依赖与权限和正常关机或一次重启。长期测试、性能与续航、历史回归、挂起、硬解和温控留待另行授权。不开发麦克风、摄像头、指纹、NPU 或蓝牙。

## 9. M11–M13 物理机增量集成

本轮以 M10 22b8b678 为基线，保留 M10 及 QEMU Profile。CS64 分三个独立 worktree，在 7945HX 独立目录增量构建，统一合入 UX5406SA 新 Profile。延续第 8 节的设备、分区、依赖、权限、普通用户和安全边界。只更新 p5 系统文件和 p1 专用 EFI 文件，保留上一版 UKI 及可恢复的对应系统产物，保护配置与用户数据。需要重启时仅用已有启动项与 BootNext。

- M11 在 Xe 上使用仅 DRM 的 libva、iHD 和必要的 GmmLib，Chromium 走原生 Wayland 硬解，优先 DMA-BUF 进入 GPU 合成。目标 H.264、VP9、AV1，HEVC 以现有支持及许可为限。保留 ANGLE、Dawn、WebGL2、WebGPU、CDP、中文和沙箱。排除 GStreamer 等桌面媒体框架、编码功能开发、Widevine、受保护服务和独立播放器。用短样本检查 Profile、媒体引擎活动、浏览器解码器、高分辨率连续画面与音频、动态 WebGPU Canvas。
- M12 轻量 Rust power 提供 status（AC、电池、充放电、剩余时间估算及实际策略）、performance、balanced、powersave、brightness 百分比。依实际 sysfs、HWP/EPP、CPUFreq 和 logind 能力切换并持久化，支持可配置插拔策略、电池节能、低电量提醒和按键、合盖识别。普通用户可查询和调光，特权最小化。不使用 setuid 工具、桌面电源框架或高频轮询。未确认可靠恢复前禁用挂起，不自动关机。验收真实状态、三模式回读、普通用户亮度和设置恢复。
- M13 独立 Rust terminal 分离终端核心、Linux PTY、字体与渲染。优先复用成熟协议库和现有字体，winit 仅 Wayland，wgpu Vulkan，按需栅格化、字形纹理缓存、增量更新和批量绘制。普通用户 Nushell，支持 UTF-8、中英文宽字符、ANSI/TUI、回溯、选择与剪贴板、字号、缩放、多窗口、M6 组合提交和 XDG 配置。正确处理窗口尺寸和退出回收。Niri 管理窗口，优先 Super+Enter，文件管理器直接打开当前目录，保留 Zed 备用。验证 Intel GPU、交互管道、输入、复制粘贴、TUI、滚动缩放、关闭重开及目录。
- 各阶段提供 build、test 任务，统一构建、审计、更新后仅做一次必要真机集成验收，覆盖 Niri、Wi-Fi、SSH、Zed、ACP 认证界面、音频及上述功能。长测、专项性能与功耗、历史回归、Vulkan Video、完整睡眠唤醒及扩展电源功能另行授权。

## 10. M14–M17 原生应用与自维护

以已部署的 69e288d7b2df5977d61a1dc67460cff3a55bf361 为基线。CS64 协调四个独立 worktree 和 7945HX 普通用户增量构建目录，复用 SDK、源码、驱动和缓存。保留 M10、M11–M13 恢复产物及 QEMU Profile。沿用第 8 节设备、分区、权限和依赖限制、Chromium 沙箱及 BusyBox 0755。仅主控协调真机部署、重启和挂起。

### M14 原生播放器

先核对 Gallery 实际源码并复用适合 Linux 的解码、同步和资源管理逻辑。独立 Rust player 采用纯 Wayland winit、wgpu Vulkan、精简 FFmpeg、Intel VA-API、DRM PRIME DMA-BUF 和 ALSA。核实 NV12/P010 格式、modifier、显存导入、同步和生命周期，必要时用 ash 或 wgpu-hal，GPU 内完成色彩空间与范围转换，允许必要的 GPU 内复制。禁止默认逐帧回读。支持 MP4、MKV、WebM，H.264、HEVC、VP9、AV1 硬解，音画同步、暂停、双向跳转、全屏、音量、静音、退出和文件管理器打开。使用自制或明确许可短片逐项验证硬解、Xe 引擎、共享路径、Vulkan 呈现、至少一次 4K 连播和基本交互。排除 Windows 后端、VR180、HDR 显示、字幕、复杂列表、全协议流媒体、Vulkan Video 和编码转码。

### M15 状态栏与设置

普通用户 Rust 状态栏采用 Wayland Layer Shell、Niri IPC、wgpu/Vulkan，优先复用 Terminal 字体和渲染，可按实际支持使用原生协议或 SCTK。保留工作区可用面积，事件驱动显示并切换工作区，显示活动窗口、无线、电池和充电、音量、电源模式及日期时间。轻量设置复用现有管理接口，支持无线扫描、连接、断开与已知网络，电源模式、亮度、音量和静音，Niri 分辨率、刷新率和缩放，关机、重启及挂起。危险显示变更须确认和超时恢复。仅通过最小权限接口执行特权操作，无线密码仅留设备本地受限文件。验证工作区、状态一致性、各项调整、扫描连接和缩放恢复。不引入 Waybar、WebView、通知中心或高频轮询。

### M16 睡眠与合盖

核实内核、ACPI、唤醒源和 logind，优先 s2idle。实现 power suspend、必要的睡前和恢复处理、可配置按键和合盖策略、空闲熄屏与恢复、播放和重要构建及更新的睡眠抑制。自动挂起和合盖挂起默认关闭。不强制 S3，不休眠到磁盘，不增加交换区。确认唤醒路径并保存工作后仅做一次受控真机睡眠恢复，核对实际入睡和唤醒、Xe、内屏、输入、NVMe、Wi-Fi、SSH、SOF、Niri、Zed、Terminal、Chromium WebGPU 和硬解、文件及应用状态。失败保留内核日志和现场。

### M17 自构建与自更新

在笔记本普通用户工作区支持 Git、Zed、Codex ACP 认证入口及原生 Terminal，通过 os 或等效任务入口复用现有 SSH 远程构建和增量更新流程。设备本地独立管理凭据。支持同步源码及配置、脱离 SSH 的普通用户增量构建、日志、状态、取消、恢复和核验源码版本及 SHA-256 后导出。共享缓存，互斥写入输出。不在笔记本安装完整编译环境，不增加网络服务、调度平台或自动安装。

更新和回滚核实目标、Profile、磁盘序列号、PARTUUID、挂载、来源、版本、清单、哈希和权限，持互斥锁检查空间和运行状态。保护用户数据、配置、密钥、无线和浏览器资料，安全替换运行中文件，按实际变更选择应用、服务或系统重启。仅内核、initrd 或内嵌内容改变时更新对应 EFI。保留当前与上一版 UKI、匹配系统文件和模块、清单及必要恢复归档，回滚成套恢复，失败保留现场且禁止自动重启。沿用原启动项和 BootNext，不改永久 BootOrder、Secure Boot 或分区布局。由真机普通用户打开项目并修改无风险组件，经 7945HX 实际构建、下载、核验、部署、生效、小范围回滚并检查用户数据。验证 Git clone、pull、commit、push，无需真实 Codex 登录。

各阶段提供 build、test 及统一 ux 构建、更新和核心验收入口。报告依赖、权限、耗时、根树变化及未验证项。仅做必要验收，避免重编 Chromium。长测、压力与专项优化、反复睡眠和完整回归保留独立入口，另行授权。

## 11. M8 可选 QEMU 纯文本剪贴板

配合 Core V2.11，仅显式开启共享的 M8 QEMU 桌面使用原生 Rust 客户端。Niri Data Control 只同步普通剪贴板的 UTF-8 纯文本，按需双向传输，支持中文、Emoji、多行、所有权更替、释放及会话和客户端重启恢复。只以 desktop 用户访问 com.redhat.spice.0，不记录文本，不增加网络服务、setuid、通用设备权限、X11、Cairo、Pango 或完整 spice-vdagent。复用 7945HX 既有工具链独立构建该组件，声明式提供 QEMU 专用集成，保留原镜像、默认关闭及物理机配置。核心验收使用临时测试盘和合成文本。

## 12. M18 自包含 Rust 基础系统

### 12.1 边界与组成

Buildroot 提供可独立启动、开发及维护的基础系统。沿用 7945HX 普通用户增量构建、CS64 WHPX、纯 Wayland、最小权限和依赖禁令。独立 worktree、构建目录和测试盘，保留旧 Profile、源码、补丁、缓存、恢复产物和原 ext4 系统树。优先复用通过验收的二进制、SDK 及配置，不重编 Chromium，不无条件重编 Linux、GCC、Mesa 或 Zed。

- L0 按 QEMU 或 UX5406SA 选择 Linux 6.18、微码、模块、固件及最小初始化程序。
- L1 包含 glibc、libgcc、libstdc++、systemd、udev、logind、journald、networkd、resolved、必要无线组件、OpenSSH、D-Bus、Mesa、DRM、Vulkan Loader、EGL、GBM、Wayland、libinput、libxkbcommon、ALSA、字体和文字渲染、OpenSSL、CA 与最小维护工具。按设备保留 VA-API、iHD、GmmLib，按实际链接和开发需要保留 FFmpeg。
- L2 原生 rustc、Cargo、rust-std、C/C++、链接器、binutils、glibc 与必要库的开发文件、pkgconf、Git。按项目选择 Make、CMake、Ninja、libclang，不默认安装完整 LLVM、Python、Node。
- L3 保留 M17 os 权限确认、远程构建控制和必要电源、亮度、音量、无线、udev 及服务后端。root 只执行可信系统文件，不能从用户 Cargo 目录解析命令。
- L4 私有镜像保存系统及用户配置、账号权限、SSH 主机密钥与授权公钥、Wi-Fi、machine-id、电源策略、用户数据、必要服务状态和本地系统修改。无额外配置持久化目录。公共产物无设备凭据，普通 UKI 未加密，新旧私有镜像均按敏感数据保护，禁止上传、提交或在日志中泄密。

### 12.2 启动与应用

UEFI 直启 ESP 的 EFI/Linux/buildroot.efi。沿用 systemd-stub，含 .linux、.cmdline、.osrel、.uname、.initrd，早期微码后接完整根归档，优先 Zstandard。保留模式、UID/GID、软硬链接、ACL、扩展属性和 capabilities，不能直接编码的必要元数据须在启动时恢复。最终根为读写 initramfs，systemd PID 1，不等待磁盘根，不使用 switch_root、OverlayFS、重复 bind、immutable 或额外引导器。无数据盘或应用时仍有本地 sh、远程维护和独立工具链。

仅按需挂 ESP，原 ext4 仅挂一次到 /data。/home、/root、/etc 和 /var 在 RAM 中。desktop 的 CARGO_HOME=/data/desktop/cargo，源码及大型缓存分别在 /data/desktop/src、/data/desktop/cache。允许显式在数据盘存放大文件。Nushell、Niri、Zed、Terminal、Files、Player、Pinyin、Panel 及其他普通 Rust 应用由用户 Cargo 管理，保留 ACP、既有功能、锁文件、特性、补丁及资源集成。允许首次迁移已验收产物，不伪造安装记录。支持 cargo install --locked --path 或 --git 配合 --rev，复杂应用可复用安装脚本。增删更新应用不重封 UKI，不引入新包管理框架。

移除 Chromium 本体、资源、启动器、配置、快捷键、服务及专用部署更新测试路径，清除 Files 和桌面硬编码，不提供替代或占位浏览器。依据最终文件、ELF、构建及动态加载记录审计 Mozilla NSS、NSPR、PCI、媒体、字体、沙箱、Portal 等，仅裁剪确认独占的部分，保留 glibc NSS、共享图形与内核安全能力。Codex 跨设备认证见第 12.6 节。

### 12.3 维护

沿用 os build/status/logs/cancel/resume/export。save、update、rollback 核对来源、活动版本、设备、Profile、磁盘、分区、挂载、权限及空间，在维护锁下执行。校验 UKI 格式、内容与 SHA-256，保留 EFI/Linux/buildroot-previous.efi，同步落盘，失败保留恢复途径，不自动重启。

- os save 在设备本地完整重封运行根及匹配的 Stub、内核、微码、元数据，包含增改删。已安装未启动的新版不得与运行根混用。排除 /proc、/sys、/dev、/run、/tmp、/boot、/data 和其他挂载内容，保留挂载目录和权限，不跟随链接。活动写入或服务状态无法保证一致时报告并停止，不结束用户程序。无需编译、远程节点、定时或关机保存。未保存修改可在重启时丢失。
- os update 从 7945HX 下载并验证完整通用 UKI，本机合并设备及用户状态，检测本地修改与新基线冲突，冲突时报告并停止。新版下次启动生效。
- os rollback 恢复完整上一版，提示其中配置和用户数据一并回退，/data 不受影响。

### 12.4 验收与部署

task m18:build、m18:package、m18:test、m18:run。先用已有用户态探测启动，再集成裁剪。只做必要验证，复用同次启动，记录实际 UKI 体积、构建及启动时间、空闲内存、包和文件清单及未验证项。

| 编号 | 必要行为 |
| --- | --- |
| T01–T04 | UEFI 直启 RAM 根、PID 1 网络及服务、无盘维护、ext4 重启持久 |
| T05–T08 | 本地 Cargo 编译安装运行卸载、原生依赖项目、winit + wgpu、Niri/Nu/Terminal/Zed 基本启动 |
| T09–T11 | 无 Chromium 及确认独占依赖、保存增改删后重启、合成 SSH/Wi-Fi/machine-id/用户状态保持 |
| T12–T14 | 更新保留状态和应用、完整回滚启动、依赖权限及秘密审计 |

不做浏览器、真实账号、付费模型、全面历史回归、专项性能或长稳测试。虚拟机集成通过后仅主控协调真机，遵守第 8 节硬件和分区标识。先核实 ESP 同时容纳当前、上一版及临时镜像的空间，不足则停止。写 ESP、迁移用户数据、重启前取得用户确认。不分区、不格式化、不覆盖旧树或用户文件，不动其他系统及其 EFI 文件，不修改 Secure Boot。永久启动顺序按第 12.5 节管理。仅验收 UEFI、Xe、内屏输入、Wi-Fi/SSH、ALSA、Cargo 应用、保存持久化及关机。

### 12.5 M18.1 永久 UEFI 启动项管理

首次安装和明确请求的启动项修复将 Buildroot 设为永久默认系统。按实际 ESP 的 GPT PARTUUID 和完整路径 `\EFI\Linux\buildroot.efi` 识别启动项，不按标签或固定编号判断。复用已有有效项，仅在缺失时创建。将对应编号置于 BootOrder 首位且只出现一次，保留其他启动项及其相对顺序。重复执行不得增加重复项。系统更新、os save、os rollback 及同路径镜像恢复沿用启动项，不重建启动项或改写用户选择的顺序。

日常启动不依赖 BootNext。验收前清除可能干扰的 BootNext，重启一次，核对 BootCurrent、永久顺序和其他启动项。独立修复只操作 UEFI 启动变量，不写分区、系统文件或其他 EFI 文件，不修改 Secure Boot。历史阶段的一次性启动约束及现场编号仅适用于当时的记录。

### 12.6 M18.2 Shell 兼容性与 Codex ACP

系统维护 Shell 与应用交互 Shell 独立配置。desktop 保留 /usr/bin/desktop-shell 登录入口，缺少数据盘或 Nushell 时回退到 /bin/sh。普通用户默认交互使用 Nushell。Niri 会话及其启动的 Zed 通过 SHELL 识别 /data/desktop/cargo/bin/nu，Zed Terminal 默认配置和旧配置迁移使用同一路径。全局及项目目录环境捕获必须正确传递 PATH、CARGO_HOME 和开发环境，终端可调用 Cargo。

Ctrl+Alt+C 启动自定义 Codex ACP，优先使用 /data/desktop/cargo/bin/codex-acp 和相邻的 codex-resources/bwrap，保留沙箱及权限控制，不依赖在线 Registry、Node.js、npm 或本地浏览器。支持用户在其他设备完成 Device Code 认证。优先使用 ACP 认证入口，缺少此方式时由 /data 上兼容的独立原生 Codex CLI 通过 codex login --device-auth 共享本机认证状态。凭据仅留设备，按需通过 os save 保存到未加密的设备私有 UKI。

仅验证 Shell 识别、环境捕获、终端与 Cargo、无盘维护回退、原生 ACP 协议初始化、项目会话或认证入口及 Device Code 路径。真实认证和模型调用由用户另行确认。

## 13. M19 原生 Cargo 应用与持久化存储

### 13.1 边界和启动

以 M18.2 860d866 为基线。UEFI 直启 ESP 的 EFI/Linux/buildroot.efi，沿用第 12 节自包含 UKI、读写 RAM 根、systemd、glibc、原生工具链、硬件驱动、图形、声音、网络和维护能力。保留 os、特权电源和无线后端、必要的系统集成文件及设备身份。只补齐从应用源码确认需要的开发接口，复用已验收内核、固件、Mesa、GCC、SDK、下载缓存和基础树。禁止新增通用 Linux 包管理器、Nix、容器运行时、OverlayFS、浏览器或 IDE。当前不安装 Node.js。

M19 彻底移除 Zed、GPUI 与 Codex ACP 专用载荷、配置生成、快捷键、启动、构建、发布、验收及跨应用硬编码。根据实际依赖裁剪，保留共享库、字体、Portal 和沙箱。维护可独立使用 sh、SSH 和开发链。数据盘缺失或空白均不阻塞维护。应用安装后以 share 启动纯 Wayland Niri、Terminal 和 Nushell，保留 Files、Player、Pinyin、Panel、Intel Xe 与 Vulkan 绘制。特权进程不得从用户路径解析命令。

### 13.2 标准 Home 与维护边界

指定 ext4 按 PARTUUID 或 UUID 以 nosuid,nodev 直接挂载至 /home/share。磁盘根即用户 Home，不使用中间目录、bind mount、旧路径或兼容映射。已有 M19 数据盘原地迁移目录并保留应用、缓存和安装记录，不再次格式化。原 UID/GID 1000:1000 在系统中统一为 share:share，Home 权限 0700。挂载与必要的权限初始化完成后再启动普通用户及桌面。空盘可进入基础会话，无盘仍可使用独立于个人目录的维护环境。

Niri、Terminal、Nushell、systemd 用户服务和 Codex CLI 使用相同 HOME，PATH 含 ~/.cargo/bin 和 ~/.local/bin。使用 Cargo、uv 和 XDG 原生目录发现，保留系统 rustc/Cargo，不重复安装 Rust。Registry 和 Git 缓存归 ~/.cargo，构建缓存保留在 Home，源码和个人文件各自位于 Home。配置、Codex 状态和 SSH 用户资料归 ~/.config、~/.codex、~/.ssh。禁止用旧数据目录环境变量覆盖软件默认目录。

沿用第 12.3 节维护锁、设备、来源、权限、内容、冲突和恢复校验。os save 显式排除 /home/share 全部内容，即使未挂载也不收录个人文件。保留空挂载点、账号与组、挂载配置、SSH 主机身份、Wi-Fi、machine-id、电源策略和必要服务状态。os update 和 rollback 只切换系统，不能覆盖或回退用户盘。os build、status、logs、cancel、resume 和 export 通过受限构建端操作通用系统镜像。公共产物无设备凭据，禁止将私有镜像、用户数据或密钥发送至远程构建机或代码仓库。

### 13.3 软件来源

Nushell、Niri 优先采用 dsoyet 的上游 Fork。Terminal、Files、Player、Pinyin、Panel 分别使用 dsoyet 的独立仓库。保留既有来源、历史、许可、锁文件、应用补丁和实际所需特性。复用必要的 wgpu-hal 补丁。资源随源码定位，禁止构建机绝对路径。普通 Rust 应用由启动后的 share 用户执行 cargo install --locked --git URL --rev COMMIT，按目标选择 package、bin 和 features。支持真实的安装记录、升级、卸载和重装，不复制应用二进制、不引入自制数据库或安装服务、不重封 UKI。

Codex CLI 同样由 Cargo 从 dsoyet/codex 构建、安装、升级、卸载和重装，无预编译例外。独立工作树基于 openai/codex 的 rust-v0.137.0，保留上游 Git 历史、许可、Cargo.lock，在 Fork 中维护必要适配。按实际 workspace 固定 package、bin、features 和提交，使用已有原生工具链和最小沙箱辅助程序。不得依赖官方二进制、npm 或本机浏览器。Terminal 和 Nushell 支持原生 TUI、codex login --device-auth、codex exec、会话恢复、项目工作目录、Git、文件读写、命令执行、Linux 沙箱和权限确认。仅由用户手动完成真实登录和模型调用。

### 13.4 多语言应用

Fork astral-sh/uv 和 denoland/deno 至 dsoyet/uv、dsoyet/deno，保留上游历史与许可证。按第 13.3 节从固定提交真实安装，兼容性改动限于实际依赖。uv python install 3.12 --default 引导 CPython，允许使用 python-build-standalone。Python、虚拟环境、PyPI 软件包和工具由 uv 管理，沿用 ~/.local/share/uv/{python,tools}、~/.local/bin、~/.cache/uv。Deno 提供 JavaScript、TypeScript、npm 兼容及原生软件管理，使用 ~/.cache/deno。UKI 不预装 uv、Python、pip、Conda、Deno、Node.js、npm 或 Bun。用户应用及个人状态跨重启无需 os save。

### 13.5 扩展语言工具链

复用或创建 jdx/mise 的 dsoyet/mise Fork。保留历史、许可及上游锁文件，选择与原生 Rust 兼容的稳定版本，仅做必要适配。share 使用 Cargo 从固定 Git 提交构建、安装及升级 mise 到 ~/.cargo/bin。UKI 不提供 mise 或扩展工具链。Buildroot 负责 OS、UKI、系统库、驱动和 Rust 工具链，Cargo 管理 Rust 应用及上层管理工具，uv 独占 Python 生态，Deno 提供 JavaScript、TypeScript 及 npm/JSR 兼容。mise 管理其他按需工具链，各语言应用按需使用 go install 等原生入口。

本轮仅由 mise 安装官方 Go，不安装 Bun、Node.js、Zig、Java 或重复的版本管理器。保留 mise 默认的 ~/.local/share/mise 及 shims、~/.config/mise、~/.cache/mise、~/.local/state/mise，不覆盖目录变量。使用官方支持的 Nushell 集成，登录、Terminal、Niri 和 Codex 能直接调用工具链，保留 Cargo、uv 和 Deno 环境。root 维护环境不变。只改变 Home 内容时不重封 UKI。

### 13.6 验收与迁移

采用独立工作树、输出和测试盘，只读复用历史缓存。先完成虚拟机必要验收，记录实际耗时、复用及未通过项。仅主控可操作真机部署、格式化和重启。

| 编号 | 必要行为 |
| --- | --- |
| T01–T03 | UEFI 直启，无 Zed、ACP、Chromium 或 Node.js，ext4 挂载至 /home/share |
| T04–T06 | 普通用户从固定 GitHub 源码安装全部应用，核对 cargo install --list，至少一次卸载并重装 |
| T07–T09 | Niri、Terminal、Nu 会话，原生 GPU 绘制，源码安装的 Codex CLI 的版本、TUI、设备码入口和沙箱命令执行 |
| T10–T13 | 用户配置及文件跨重启，os save 生成的 UKI 不含用户盘测试文件，无盘维护，依赖、权限和秘密审计 |

补充验收只覆盖增量。T01–T03 核对 Home 直挂、身份、权限、PATH 和 Cargo 列表。T04–T06 从个人 Fork 安装 uv 和 Deno，验证 uv 管理的 CPython 3.12、JavaScript 与 TypeScript。T07–T08 核对保存的 UKI 不含个人文件，重启后应用、Python、Deno 和个人文件仍可用。复用有效的先前验证，不为此重编或重复验收基础组件。

mise 增量 T01–T03 验证 Fork、固定版本安装和 Cargo 记录。T04–T05 通过 mise use -g go@latest 安装官方 Go 并编译运行最小程序。T06–T08 检查默认存储、正常 Nushell 中的 mise 和 go，以及 Cargo、uv、Deno 可用性。记录实测版本并合并持久性检查，不单独重启。

真机重新核对 UX5406SA、Samsung MZVL21T0HCLR-00B00、序列号 S676NL0W386565、约 222.5 GiB 的 ext4 p5、PARTUUID ce20d5cf-ac56-402d-b46a-7c7953a1a602 及卸载状态。用户已明确本次不备份 p5 和个人数据。虚拟机通过并列出目标和无备份结果后，用户已最终授权本次格式化指定旧 p5 一次、调整 ESP 中的 Buildroot 启动文件并重启部署。不得再次格式化已迁移的 Home，不修改其他系统的启动文件、永久 BootOrder、其他分区或 Secure Boot。保留设备级配置和身份，不把旧 Home 重新打包。旧 M17/M18 完整恢复需要独立备份重建旧分区布局和内容，再配对旧 UKI；本次放弃备份会丢失未另存的资料，单独启动旧 UKI 无法恢复。仅做必要的内屏、输入、Wi-Fi、SSH、GPU、应用与持久化检查。

## 14. M20 最小自举工具链与 UKI 精简

### 14.1 系统与 Home

以 main 的 M19 03e91ed 为基线，继承第 13 节身份、磁盘、会话、依赖禁令和维护接口。ESP 上自包含 UKI 保留 L0 启动、内核、驱动、固件、glibc、服务、硬件及图形运行环境，L1 保留原生 Rust、Cargo、标准库、Git、CA、SDK 初始化和系统维护能力。无 Home 时可独立进入维护环境。完整编译和链接在 SDK 初始化后可用。

ext4 直挂 /home/share。L2 为独立原生 SDK 和按需安装的开发工具，L3 为应用、项目、配置、凭据和持久数据。复用已验收的 GCC、G++、Binutils、内部组件、CRT、链接脚本、头文件、静态库和开发接口，不更换 GCC、glibc、Linux headers，不重建整套 Buildroot。检查 sysroot、固定路径和 pkg-config。保留动态加载器、libgcc_s、libstdc++、Rust 和 Mesa 等实际依赖，不全局覆盖 LD_LIBRARY_PATH。优先通过 mise 按需提供 Clang 等工具，固定通过验收的版本，保留 uv 已提供的 CMake、Ninja 和 libclang。沿用 Cargo、mise、uv、Deno 职责和默认目录，不新增系统包管理器。

### 14.2 初始化和迁移

由 share 校验与当前 UKI 的 ABI 和工具链匹配的独立 SDK 后部署到 ~/.local/share/buildroot/sdk 下，初始化只依赖 UKI。重复执行不破坏已有 SDK 和应用。随后可按第 13 节从个人 Fork 使用 Cargo 源码安装 mise，再按需安装其他工具和应用。Nushell、Terminal、Niri、systemd 用户服务与 Codex 沙箱共享工具搜索路径，特权环境只用系统工具。复用 M19 已安装应用和缓存。os build、status、save、update、rollback 保持用法，保存始终排除 Home 内容，更新和回滚不写 Home，不激活不兼容的 SDK。用户工具变更无需保存系统。

### 14.3 产物和最小验收

先实测 M19，按实际文件、构建来源、ELF 依赖和动态加载区分启动、运行、Rust 自举、源码开发、按需安装和无用内容。仅裁剪确认可分离的文件。按 Profile 输出公开 UKI、独立 SDK、SHA256SUMS、文件清单和审计。记录内核、微码、压缩前后根归档、目录及各类组件体积、保留理由、SDK 占用和同条件启动与空闲内存测量。

| 编号 | 必要行为 |
| --- | --- |
| T01–T03 | UKI 实测缩小，无盘维护，隔离空白 Home 校验和部署 SDK |
| T04–T06 | 编译运行 C、C++、Rust/Cargo 和含原生 C 依赖的 Cargo 项目 |
| T07–T08 | 空白 Home 从固定个人 Fork 真实 Cargo 编译安装 mise，不复制二进制或安装记录。用户级 Clang 编译运行最小程序 |
| T09–T10 | 复用 M19 应用，Codex 沙箱可访问 Cargo、GCC、uv、Deno、mise 和 Go |
| T11–T12 | 解包 os save 验证 Home 排除，无新增缺失动态依赖及失败服务 |

合并虚拟机验证，复用 7945HX 和 CS64 及公开缓存，不重装全部应用、不做历史全量回归、硬件全测、专项性能或长测，不登录 Codex 或调用模型。

### 14.4 UX5406SA 持续部署授权

用户已确认本次 M20 部署及一次重启。今后任务涉及同一台 UX5406SA 的同范围系统部署时，虚拟机必要验收通过后，主控可直接完成匹配的 SDK 部署、ESP 上 Buildroot UKI 的更新和一次必要的集成重启，无需再次请求用户审批。此次保留可启动的 M19，后续更新均保留可启动的上一版。核对机型、磁盘、分区、活动镜像、来源、摘要、空间和系统状态的要求继续有效。检查失败或发生冲突时停止，不自动重复重启。

不得格式化、清空或重新初始化 Home、修改永久 BootOrder 或写入 NVRAM。不改其他启动文件。检查启动、Home、桌面、已有应用、开发链与沙箱后保持运行。M19 一次性授权已失效。

## 15. M21 官方 Rustup 与 mise

本节完整替换此前 M21 设计。以 GitHub main 的 3425620 和已部署的 M20 为基线，沿用第 13、14 节未变的边界。

### 15.1 基础系统和 SDK

ESP 上的 buildroot.efi 仅负责基础系统、挂载 Home、开发环境初始化及维护。复用已验收的内核、systemd、glibc、Mesa、Vulkan、驱动、固件、网络、SSH、音频、Git、CA 和构建缓存。取消 Buildroot 目标 Rust 的构建、打包及维护。UKI 不含 Rustup、rustc、Cargo、rustdoc、Rust sysroot、标准库、开发库、编译器驱动、专用 LLVM 和 LLD 或 GCC 开发工具链。按 ELF 和实际运行依赖保留共享运行库。构建机按需沿用已有 Rust，宿主工具不得进入目标镜像。不新增通用包管理器，不恢复 Zed、Codex ACP、Chromium、Node.js。

在 ext4 /home/share 下沿用 ~/.local/share/buildroot/sdk 的摘要隔离、校验和初始化。直接复用 M20 GCC/G++ 15.3.0、Binutils 2.46.1、头文件、CRT、静态库和 pkg-config，不重编、不换 Conda。native-sdk.cpio.zst 剔除 rustdoc 等 Rust 专用载荷和引用，不引入 LLVM 开发链。兼容性按系统 ABI 校验，独立于 Rust 版本。保留旧 SDK 和 M20 回滚镜像。

### 15.2 用户工具链

挂载后由 share 初始化 SDK。空白 Home 仅依赖基础系统下载并校验官方 rustup-init，使用 minimal、--no-modify-path 及核实发布的 x86_64-unknown-linux-gnu Rust 1.100.0，禁止自动换版、额外组件和交叉目标。官方工具链是第 13.3 节源码安装规则的自举例外。随后复用 M20 的临时 CMake、Ninja 资源，通过 Cargo 从固定 dsoyet/mise 源码安装 2026.12.21，再用 mise 选择 Rust，最后按需安装其他应用。已有 mise 直接使用。

Rustup 负责下载和安装，mise 负责全局与项目版本选择、升级（mise upgrade rust，跨系列调整声明）及 Go、Clang、Zig 等按需工具。Cargo 管理普通 Rust 应用、桌面、Codex、mise、uv 和 Deno，uv 管理 Python，Deno 管理 JS/TS。Rust 和其他用户工具升级不重建 UKI 或 SDK。保留默认 ~/.rustup、~/.cargo/{bin,registry,git}、~/.local/share/{mise,uv}、~/.cache/deno、~/src 和个人配置、凭据与持久化数据。不得迁移、清空或覆盖既有 Cargo 应用及记录。清除过时系统 Rust 路径，协调 mise、Rustup 代理及 SDK 的 PATH，覆盖 Nu、Terminal、Niri、systemd 用户服务与 Codex 沙箱。禁止全局 LD_LIBRARY_PATH。

沿用 os build、status 和 7945HX 受限远程构建。系统维护独立于用户工具链。无 Home 或未初始化时允许 Rust/Cargo 缺失。os save 排除整个 Home，update 和 rollback 不写用户盘。

### 15.3 验收、部署和交付

四席位分别负责主控集成、系统裁剪审计、SDK 与 Rustup/mise、用户环境与维护。构建输出互斥。仅做必要增量验收，不重复历史全测、硬件验收、应用重装、性能或长稳测试，不登录 Codex 或调用模型。

| 编号 | 通过条件 |
| --- | --- |
| T01–T02 | 两种 UKI 无开发链，无盘启动及维护 Shell 正常 |
| T03–T05 | 在隔离虚拟机空白 Home 部署 SDK、从零安装官方 Rust、真实 Cargo 编译安装个人 Fork 的 mise。可复用公开下载缓存 |
| T06–T07 | 核对 mise ls、Rustup 活动版本、rustc、Cargo、sysroot，编译运行 Rust、C、C++ 及带原生依赖的 Rust（可与 T05 合并） |
| T08–T10 | 已有桌面、12 个 Cargo 包、13 个程序和安装记录保持，Codex 沙箱直用 Rust、Cargo、GCC、mise。解包验证 os save 排除 Home，保留 M20 回滚 |

虚拟机通过后按第 14.4 节仅主控串行操作 UX5406SA。核实设备、活动系统、来源、摘要、空间和状态，保留 M20，先在现有 Home 初始化 Rustup 并用已有 mise 管理，核对 SDK 与应用，再用 os update 和一次集成重启切换，检查桌面、Home、开发链与沙箱后保持运行。禁止格式化、删除用户数据、改永久 BootOrder、写 NVRAM 或破坏回滚。

dist/m21/ux/ 提供 buildroot.efi、native-sdk.cpio.zst、SHA256SUMS、audit.json 和 files.txt。记录与 M20 对比的两版 UKI、UX 解压归档、Rust LLVM 和 LLD、SDK、Home 官方工具链占用、Cargo 应用数量及最小验收结果。同步 GitHub main。

## 16. M22 预编译 GCC 工具链

以 GitHub main de42f44 和已部署的 M21 为基线。主控集成和部署，三席分别负责用户 SDK 与 mise、交叉工具链与 Buildroot、系统开发接口与自举验证。分目录并行实现，按 M22.1、M22.2、联合验收、真机顺序集成。保留历史 M2.2 的 m22 路径和 M21 输出。延续第 13–15 节未变的约束。禁止源码构建 GCC、Binutils、Rust、LLVM 或重建 glibc。

### 16.1 M22.1 用户 SDK

保持 M21 UKI。优先评估 Bootlin x86-64 glibc 稳定版，对比 tttapa 和 Conda-forge。核对来源、SHA-256、宿主与目标、版本、指令集、重定位和 ABI。无法可靠匹配时固定已验收的预编译归档并说明选择。保留 M21 回退版本。使用原有 dsoyet/mise 和默认目录管理安装、选择、更新和卸载，优先使用原生下载及归档能力。固定版本、地址和校验值，提供 cc、gcc、c++、g++、ar、as、ld、ranlib、strip。禁止引入其他管理器或目标工具链包。

复用匹配的 Buildroot CRT、头文件、库链接和 pkg-config，必要时独立分发不含编译器的开发接口。检查默认搜索路径、构建机路径泄漏、glibc、加载器、libgcc_s 和 libstdc++。不兼容须报错，不覆盖系统库或全局设置 LD_LIBRARY_PATH。空白 Home 挂载后临时使用同一份校验归档，按第 15.2 节安装 Rust 和源码构建 mise，随后由 mise 接管 GCC 和 Rust，再按需安装应用。复用缓存和临时 CMake、Ninja，禁止两套长期活动的 GCC。已有 mise 直接使用。

### 16.2 M22.2 构建机

核查 7945HX 实际交叉工具链、前缀、sysroot、运行库、glibc 配置、Linux headers、C++、缓存和 SDK。优先从已建结果提取独立、可重定位、来源及摘要固定的交叉 SDK，排除无关 staging 内容。另评估 Bootlin 对 ABI、内核、systemd 和 Mesa 的适用性。用户 SDK 与交叉 SDK 独立。Buildroot 2026.11 使用 BR2_TOOLCHAIN_EXTERNAL=y 和匹配特性，禁用内部构建。新输出只依赖预编译工具链及必要的已有宿主工具。保护原目录，按 ABI 和来源复用已验收组件及缓存，只在必要时重建受影响组件，记录原因，不升级基础系统。保持 7945HX 受限入口及 os 用法。

### 16.3 验收与部署

| 编号 | 通过条件 |
| --- | --- |
| T01–T03 | SDK 可追溯，mise 管理，C 和 C++ 编译运行 |
| T04–T05 | 官方 Rust、Cargo 默认链接，build.rs 原生构建及 Wayland、Vulkan 接口查找 |
| T06 | 虚拟机独立空白 Home 完成自举，真实执行 cargo install --locked --git https://github.com/dsoyet/mise --rev 06ae35f6bab6d2992cc55ce8121f9fc75afcd597 mise |
| T07–T08 | 原有安装记录和应用保持，新程序动态链接与 ABI 通过 |
| T09–T11 | 有效 External 配置，独立目录实际使用固定 SDK 完成构建，日志证明未编译工具链，不得直接以旧 UKI 或根镜像充当新构建 |
| T12–T14 | QEMU 无盘维护，已有 Home 快照启动桌面，动态依赖完整且无新增失败服务 |
| T15–T16 | 用户 GCC、Rust、Cargo、mise、Codex 沙箱正常，保留 save、update、rollback 兼容性 |

系统由 Buildroot 和 os update 更新，工具链由 mise 和 Rustup 更新，应用由 Cargo、uv、Deno 等管理。维护排除全部 Home，保留 share 1000:1000、独立 ext4、12 个 Cargo 包和 13 个程序。仅做必要增量验收，不重装原有应用，不登录 Codex 或调用模型。虚拟机通过后按第 14.4 节核对 M21 启动身份和应用，先配置用户工具链，保存并校验 M21 回滚 UKI。仅在替换 UKI 时执行 os update 和一次集成重启。核查桌面、Home、开发链、应用和沙箱后保持运行。

分阶段提交和记录验收，同步 GitHub main。dist/m22 下按 qemu、ux 输出公开镜像、摘要、审计，toolchains 提供固定清单和摘要。报告来源、版本、ABI、重建和复用范围、宿主依赖、耗时、体积与未验证项。

## 17. M23 灾难恢复与可重建性验收

基线为 GitHub main ef9cc7cbcd282f04a4e3dd67c91a81c67a96b436 和已通过真机验收的 M22。沿用第 13–16 节未变的系统、权限、依赖和维护边界。即使丢失全部历史构建目录和 Linux Home，也应能恢复两个 Profile 和个人开发环境。不改架构，不升级无关组件。主控负责集成、发布和全部真机操作，另三席分别负责资产、构建与 Home 恢复。

### 17.1 发布与来源

在 dsoyet/buildroot 用独立候选 Tag 和预发布先提供固定 SDK。虚拟机通过后发布正式 m23 Tag 和 Release。直接使用 M22 两份已验收归档，附两种全新构建的通用 UKI、SHA256SUMS、manifest.toml、构建提交、版本与 ABI、固定上游地址和摘要、Profile 与有效配置、文件及依赖审计、许可证和必要的对应源码分发信息。逐项独立下载校验。已发布资产不得静默替换，二进制不进入 Git。发布前核查归档内容及文档，禁止发布私有 UKI、设备配置、密钥、无线或账号凭据、Home 镜像及个人日志。

### 17.2 路径 A 空白构建机

标准入口见 [README 的路径 A](README.md#路径-a-空白构建机)。在隔离工作区的 repo 中检出 m23，运行 `task m23:restore-build`，由 inputs、build、kernel、build-drivers、services 和 package 脚本分别完成固定输入准备、系统及两套内核构建、驱动和服务集成、UKI 封装与审计。运行 `task m23:test` 验证本次 QEMU 产物。发布端用 `task m23:export` 和 `task m23:release` 准备公开资产，发布后用 `task m23:verify` 对照可信摘要独立下载验收。

在 7945HX 创建隔离的空白 Linux 构建环境，不重装宿主。记录宿主软件来源及版本，从 GitHub 克隆固定提交，下载 Release External SDK 并按固定 SHA-256 校验，初始化 Buildroot 2026.11 External。只用仓库、固定 Release、锁定的公开源码和有来源、可合法获取且锁定的固件及必要外部输入。可用公开源码镜像。用普通用户重建 Linux 6.18.7、Mesa、systemd 和必要基础系统，生成 QEMU 与 UX5406SA 的 UKI，允许共享本次新构建的公共组件。构建不能访问旧输出、解压 SDK、对象及链接缓存、根树、历史镜像或未提交脚本。不得以成品 UKI 代替构建。保持 GCC 15.3.0、Binutils 2.46.1、glibc 2.44、headers 6.18.7 和 Rust 1.100.0。不得源码构建 GCC、Binutils、Rust、LLVM 工具链或重建 glibc。

记录构建环境、提交、SDK 和源码摘要、内核及 Buildroot 配置、Profile、耗时、文件与依赖。与 M22 比较功能、版本、ABI、配置和体积，说明非确定性和实际差异，不要求字节级一致。

### 17.3 路径 B 空白 Home 与一次性授权

标准入口见 [README 的路径 B](README.md#路径-b-zenbook-空白-home)。首次迁移时在设备内用 `external/m23/provision.sh` 准备身份，使用 `os update` 部署已核验的公开镜像。在空白 Home 中以 share 身份从 GitHub 检出 m23，执行 `sh external/m23/home.sh`。通过 gateway 和 enroll 脚本登记受限构建身份。启动桌面后运行 `sh external/m23/home-test.sh`，合并重启后带 reboot 参数复核持久性。这些入口均不包含格式化。

本次 M23 已明确授权无人值守执行，不备份现有 Home，永久删除其全部应用、源码、配置、认证凭据和个人数据。仅此一次覆盖第 14.4 节有关格式化及重启的限制，无需再次确认，不沿用 M19 授权，不延续至其他分区、设备或里程碑。普通构建任务不得触发格式化。

空白构建、虚拟机及正式 Release 下载校验通过后，主控串行核验 ASUS Zenbook UX5406SA、Samsung MZVL21T0HCLR-00B00、S676NL0W386565、实际直挂 /home/share 的 ext4 p5、约 222.5 GiB、文件系统 UUID、PARTUUID ce20d5cf-ac56-402d-b46a-7c7953a1a602、活动镜像、ESP、空间和启动状态。仅在设备内保留初始化必需的系统配置。停止依赖 Home 的服务，安全卸载并复核身份及卸载状态。任何不一致即停止破坏性操作。仅允许对此分区格式化一次，禁止自动重试。ESP 仅更新 Buildroot UKI，保留可启动的 M22，保持 Windows、其他分区、分区表、EFI 项、永久 BootOrder 及 Secure Boot，不写 NVRAM。

在设备内按现有机制将已发布的 UX 通用 UKI 与必要设备信息合并，校验后启动。ext4 按 PARTUUID 直挂 /home/share，nosuid,nodev，share 1000:1000、0700。通过网络获取仓库和 Release 用户 GCC SDK，校验后临时自举，Rustup 安装官方 minimal Rust，Cargo 从固定 Fork 安装 mise，由 mise 管理 GCC 与 Rust。按第 13–16 节固定清单在新 Home 真实源码安装全部 12 个 Cargo 包、13 个程序，uv 安装 CPython，mise 安装 Go，进入桌面。保留原生默认目录。可用公开下载缓存，禁止恢复旧 Home 内容、应用二进制、安装记录或历史编译产物。重新建立受限构建访问，不放宽 Codex 沙箱。

### 17.4 最小验收

| 编号 | 通过条件 |
| --- | --- |
| T01–T02 | 正式 Release 包含两份 SDK、两种 UKI 与清单，全部必要资产独立下载和 SHA-256 校验通过 |
| T03–T05 | 隔离空白环境独立初始化 External SDK，源码构建基础系统及两种 UKI，新 QEMU UKI 通过 UEFI 启动 |
| T06–T08 | 指定 p5 全新格式化安装成功，空白 Home 完成 SDK、Rustup、mise 自举及全部应用源码安装 |
| T09–T10 | C、C++、Rust、Python、Deno、Go 最小程序运行，Niri、Terminal、Nushell、Codex CLI 登录入口和沙箱正常 |
| T11–T12 | GitHub 克隆、os status、远程构建和 SDK 获取可用，安装后合并一次持久化重启，Home、应用和工具链保持，无新增失败服务 |

不做历史全测、性能或长稳测试、全面硬件测试、重复编译或重复格式化，不登录真实 Codex 账号，不调用模型。保持真机正常运行。README 记录两条恢复路径、两种 UKI 和两份 SDK 的实测体积、空白构建与安装耗时、Cargo 数量、历史目录依赖、上游限制和未通过项，提交并同步 GitHub main。

## 18. M23.1 历史镜像清理与存储回收

优先回收 CS64 C 盘空间，检查 CS64 其他相关磁盘和 7945HX 的 Buildroot 专用目录。允许清理 M0–M22 无使用依赖的 UKI、RootFS、测试盘及快照、虚拟 ESP、临时 OVMF 变量、已结束的验收临时目录、废弃构建残留和重复交付副本。已发布产物的本地冗余副本须先与 GitHub 资产核对 SHA-256。历史任务可能需要重新导出或生成输入。

并行只读审计完整路径、阶段、类型、实际分配空间、脚本引用、运行占用和虚拟磁盘依赖链。区分 M2.2、M2.3 与 M22、M23 的同名路径。由主控按核实的清单串行删除，不按目录名或编号批量删除。保留仍被引用的虚拟盘及其全部底盘，依赖或数据归属不明时暂留并说明原因。

保留 m23 和 m23-rc1 的 Tag、全部资产及关联源码分卷、两份正式 SDK 归档与清单、当前构建环境、远程入口、所需工具链和基础组件、源码、Git 历史、规范、文档及验收记录。禁止清理其他项目和全局缓存。Zenbook 仅做只读状态检查，保护当前及上一版 UKI，不改变任何分区、ESP、启动设置、用户文件或 /home/share，不停止系统或重启真机。

仅核对发布及候选资产（T01）、SDK 与构建环境（T02）、保留盘依赖（T03）、Zenbook 的 `os status` 及运行状态（T04–T05）。在 README 按节点和磁盘记录实测前后占用与释放空间（T06）、删除数量及路径、大文件保留理由和未验证项。不新增功能，不重新发布、完整构建或重复恢复验收。

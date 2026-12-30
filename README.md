# buildroot

UEFI 直启 `EFI/Linux/buildroot.efi`。Buildroot 提供可写 RAM 根、驱动、运行库、Git、CA 和系统维护。mise 管理 GCC SDK 和官方 Rust 版本，Rustup 安装 Rust。开发工具、应用与个人状态随 ext4 上的 `/home/share` 持久化。无盘仍可使用 sh、SSH 和 os。设计见 [SPEC.md 第 16–18 节](SPEC.md)。

## M23.1 历史镜像清理与存储回收

2026-12-31，按 [SPEC 第 18 节](SPEC.md#18-m231-历史镜像清理与存储回收) 以 [m23](https://github.com/dsoyet/buildroot/releases/tag/m23) 为恢复基线。清理 **932 个文件路径**，其中 CS64 有一对硬链接，两台机器共 931 份文件数据。两个清理卷合计净释放 **305.54 GiB**。下文 M0–M22 的镜像位置均为历史记录，复跑旧任务可能需重新生成或导出输入。未重新构建、发布、部署或重启。

### T06 空间实测

| 节点及卷 | 清理前已用（字节） | 清理后已用（字节） | 卷净释放 | 删除路径数 |
| --- | ---: | ---: | ---: | ---: |
| CS64 C: | 796,015,022,080 | 537,191,473,152 | 241.05 GiB | 866 |
| CS64 D: | 3,566,677,049,344 | 3,566,677,086,208 | −36 KiB | 0 |
| CS64 E: | 608,926,339,072 | 608,926,339,072 | 0 | 0 |
| 7945HX `/dev/nvme1n1p5` | 443,654,762,496 | 374,411,292,672 | 64.49 GiB | 66 |

分别在各节点删除前后读取文件系统已用字节。按 NTFS 分配大小和 ext4 已分配块去重，删除文件实占分别为 258,823,602,688 和 69,243,469,824 字节。卷差值会受其他写入和元数据影响。D、E 未发现需清理的项目产物。未挂载分区及无访问权限的目录不在扫描结果内。未清理其他项目、全局缓存、源码、工具链或验收记录。

### 删除路径

CS64 主仓以 `%TEMP%/Share/buildroot/dist/` 为基准，花括号列出同级名称。仅删除下列文件及随后为空的测试目录。逐文件绝对路径、阶段、分配量、引用及处置理由见本机 `dist/m23.1/deleted.csv` 和 `retained.csv`，后者列出重点保留项。清单不随 Git 分发。

<details>
<summary>CS64 · 866 个路径</summary>

- **M0–M8 导出和测试盘（106）**。以下 30 个目录均删除 `bzImage` 和 `rootfs.ext2`。除 `.`、`control0`、`m23/{m0,m1}` 和 `entry-check/dist/m4` 外还删除 `tools.ext2`。
  - `.`、`control0`、`control4`、`entry-check/dist/m4`、`m2`、`m22`、`m22-check`、`m23`、`m23/{m0,m1,m2,native,native-ok,shm}`、`m3`、`m4`、`m51`、`m52`、`m52-guest`、`m6`、`m7`、`m8`、`repro`、`winq`、`winq/{combined,confirm,final,overlap,retest,stable}`。这里的 `m22`、`m23` 分别沿用 M2.2、M2.3 命名。
  - 另删 `{control4,m4,m51,m52,repro}/{empty-home,test-home}.ext4`、`{entry-check/dist/m4,m52-guest,m6,m7,m8}/empty-home.ext4`、`{entry-check,verify}/dist/m4/home.ext4`、`m51/{check.ext2,diag/probe.ext2}`、`{m6,m8}/probe.raw`。两份自动创建的 Home 与交互用户盘分开处理。
- **M5.1 故障副本及传输文件（630）**。`m51/recovery/storage.raw` 为故障时的独立稀疏副本，实占 104.05 GiB。核对过文件身份、文件系统 UUID、修复记录及注册盘，未见底盘引用。删除迁移完成的 `m51/{small.aa,sdk.aa–ab,host.aa–ab,cache.aa–ae,output.aa–ad}`。对 `m51/` 中 Chromium 159.0.8154.112、Clang 和 Rust 的三个完整 `.tar.xz` 归档逐段比对后，删除同名 `.tar.<字节偏移>` 共 571、8、35 片及 `source.part` 尾段。
- **M10–M22 旧交付（15）**。`{m10,ux,ux17}/{root.tar.zst,buildroot.efi}`、`m18/{qemu,ux}/{buildroot.efi,data.ext4.zst}`、`{m19,m20,m21,m22}/ux/buildroot.efi`、`m20/qemu/buildroot.efi`。
- **WHPX 测试和快照（57）**。以下各组相对对应的 `mNN/qemu/`。每个列出的测试子目录均删除 `esp.raw`、`test.raw` 和 `vars.fd`，仅有 ESP 的目录单列。日志和截图仍在。
  - M19 的 `maintenance-t5rc1dyk`、`whpx-6zrd0gd2`，另删前者的 `buildroot.efi`、后者的 `initial.raw`、`maintenance-o0e9f2nt/esp.raw`、`saved.efi`、`saved-share.efi`。
  - M20 的 `desktop-vyfk362b`、`m19-2pbqhrq0`、`m20-7z4lta15` 和 M21 的 `desktop-h87dfrbv`、`m21-5rq_8xwl`、`m21-uh718fw8`。两个 desktop 目录另删 `sdk.raw`。
  - M22 的 `baseline-jt8nwim1`、`m22-l9vf1w5i`、`system-h90t8dxu`、`user-5fr8btwc`、`user-6_a94p6s`、`user-9391r3al`。baseline 和三个 user 目录另删 `sdk.raw`，system 目录另删 `saved.efi`。只删除 system、`user-5fr8btwc`、`user-6_a94p6s` 的无引用叶盘 `home.qcow2`。
- **其他工作树（26）**。以 `%TEMP%/Share/` 为基准。删除 `br211c/dist/m8-clipboard/clipboard.ext2`。在 `br-m18/dist/m18/` 删除 `{qemu,ux}/{buildroot.efi,data.ext4.zst}`、`qemu/update.efi`、`probe/EFI/BOOT/BOOTX64.EFI`、`vars.fd`、`qemu/{vm,vm2,test-df2yxgkp,test-lbx8exnw}/{data.raw,esp.raw,test.raw,vars.fd}`、`qemu/test-htoqzaj_/{data.raw,esp.raw}`。
- **M23 下载复验副本（32）**。`m23/verified/m23/` 中正式清单对应的 15 项及 `m23/verified/m23-rc1/{SHA256SUMS,sdk-sources.tar.001–016}`。均与远端 SHA-256 和本地保留套件匹配。

</details>

<details>
<summary>7945HX · 66 个路径</summary>

均位于 `/var/lib/machines/br-m51/storage/brhello/`。KVM 盘由测试脚本创建，核对格式、合成盘标识、进程、挂载与 loop 设备后清除。保留日志、输入目录和公共依赖。

- **历史导出（21）**。`{m6,m7}/images/{bzImage,rootfs.ext2,tools.ext2,empty-home.ext4}`、`m8/images/{bzImage,tools.ext2,empty-home.ext4}`、`m10/images/{buildroot.efi,root.tar.zst}`、`m18/images/{buildroot.efi,pilot.efi,update.efi,data.ext4.zst}`、`m19/images/buildroot.efi`、`{m20,m21,m22-os}/m19/images/buildroot.efi`。
- **KVM 验收（45）**。下列八个目录均删除 `code.fd`、`template.fd`，除 `vm-9131mH` 外均删 `vars.fd`。其中五次已建盘的测试还删除 `cache.raw`、`data.raw`、`esp.raw`。
  - `m19/vm` 另删 `esp-1798618307.raw`、`saved.efi`、`saved-share.efi`。
  - `m20/m19/vm-1h7FxX`、`m21/m19/vm-yNvd4p` 另删 `saved.efi`。`m21/m19/vm-p69GKC` 无附加文件。
  - `m22-vm/m19/vm-isqPae` 另删 `buildroot.efi`、`check.raw`。
  - `m20/m19/vm-{9131mH,TUIgn4,fRbqHt}` 只有固件副本及上述变量文件。

</details>

### 保留项与必要检查

- **T01 发布资产**。清理前后 GitHub 两个 Tag、发布状态、附件名称、长度及 SHA-256 一致。以本页 M23 验收记录中的两个清单摘要为锚，核对正式版 15 项和候选版 23 项。保留 `dist/m23/{release,rc1-parts,public}`，其中候选版 16 个源码卷的合并摘要也匹配。未重新下载全套资产。
- **T02 SDK 与构建环境**。保留 `dist/m22/toolchains/`、7945HX 的 `m22-user/`、`m22-cross/` 和 M23 的 External 下载包。两份 SDK 与正式版同摘要。独立的 `/var/lib/machines/br-m23/work` 实占 18.34 GiB，保留其全部内容，包括同名的 `m8`、`m10`、`m11`。在隔离根内核对 sysroot、GCC、Rust、内核及受限仓库入口。QEMU、UX、`job/ux` 的校验清单均通过，保留 `/root/ux-builder`。
- **T03 虚拟盘**。清理前后用 `qemu-img info --backing-chain` 核对 `dist/m22/qemu/user-9391r3al/home.qcow2` → `baseline-jt8nwim1/home.qcow2` → `dist/m19/qemu/data.raw`。两份指针仍有效，底盘实占 28.57 GiB。保留配套 M19、M21、M22 QEMU UKI、WINQ 和固件模板。保留 smolvm 注册的 buildroot `storage.raw`（184.62 GiB）和 `overlay.raw`。交互盘 `dist/m4/home.ext4` 可能含个人数据，未清理。
- **历史构建输入**。7945HX 的 `br-m51` 中 `{m51,m52}/images` 基础盘及配套文件、`m8/images/rootfs.ext2`、`{ux,ux17}/images/{buildroot.efi,root.tar.zst}` 共 5.36 GiB，仍有固定摘要、打包脚本或符号链接引用。`migration/` 的 14 个分卷约 10.05 GiB，包含历史源码、SDK 和缓存快照，未确认所有内容均有等价副本，暂留。
- **T04–T05 Zenbook**。`os status` 返回 `Result=success` 和 `complete 696941224e3c13306db90ac5b45ec08c31b56b16`。清理前后启动 ID 一致，系统为 running，失败单元为零，Niri、存储及 SSH 服务正常，Home 仍直挂 ext4。未挂载 ESP，未改动当前 M23、回滚 M22、启动设置、分区或用户文件。

## M23 灾难恢复

以 [m23](https://github.com/dsoyet/buildroot/releases/tag/m23) 的 Git 提交、公开 UKI 和两份独立 SDK 为恢复入口。范围是构建输出和 Linux Home 全失，仍有可信管理员、网络与设备初始化信息。公开镜像没有本机磁盘标识、无线配置、SSH 身份或用户数据。重建不会恢复个人文件或登录状态。

### 路径 A 空白构建机

使用全新 x86_64 Linux 工作区，目录名为 `/work`，仓库目录名为 `repo`。本次使用 Debian 13 amd64 基础用户空间，UID/GID 1000，独立 /tmp 和 /dev。除以下安装依赖和创建工作目录外，均以普通用户运行。不要挂载旧输出、编译缓存或用户目录。宿主需支持符号链接、大小写敏感文件名和可执行文件。用 Debian 官方仓库或已校验的镜像安装依赖，固件 NAR 的解包需要 nix-store。可在有 Nix 的宿主上只暴露本次工作区并执行固件步骤。

```sh
apt-get install --no-install-recommends build-essential bash bc bison bzip2 ca-certificates \
  cpio curl file flex gawk git gzip kmod libelf-dev libssl-dev libzstd-dev m4 patch \
  perl python3 python3-pefile rsync tar unzip util-linux wget xz-utils zlib1g-dev zstd nix-bin
install -d -o 1000 -g 1000 /work
```

在空白工作区克隆 Tag，核对 `manifest.toml` 的 commit。以下是 `task m23:restore-build` 的分步等价操作。使用 Task v3 时从 `/work/repo` 运行该任务即可。原 `m23:build` 属于历史 M2.3。

```sh
set -eu
cd /work
git clone --branch m23 --single-branch https://github.com/dsoyet/buildroot.git repo
rev=$(git -C repo rev-parse HEAD)
echo "$rev"
bash repo/external/m23/inputs.sh firmware
bash repo/external/m23/inputs.sh rust
bash repo/external/m23/build.sh
bash repo/external/m23/kernel.sh qemu
bash repo/external/m23/kernel.sh ux
bash repo/external/m23/build-drivers.sh
bash repo/external/m23/services.sh
for profile in qemu ux; do
  bash repo/external/m23/package.sh "$profile" "$rev"
  (cd "$profile" && sha256sum -c SHA256SUMS)
done
```

[build.sh](external/m23/build.sh) 从 Release 获取 `x86_64-linux-15.3.0.tar.zst`，先核对 [External SDK 摘要](external/m22/cross.toml)，再解至 `out/sdk`。M22 文件中的本地 source 只记录原始出处。Buildroot 2026.11、Linux 6.18.7、两套内核配置和 [Buildroot 配置](external/m23/build_defconfig) 都已固定。Buildroot 包从其下载地址和镜像取回，强制核查上游 hash 文件。可预填 `dl/` 的公开源码归档及 `downloads/` 的[锁定输入](external/m23/inputs.sha256)，不能放入已解压工具链、对象、根树或 UKI。Mesa 的主机着色器工具使用[预编译 Debian LLVM/Clang](external/m10/graphics.sha256)。Rust 使用官方组件。两个 Profile 共享本轮基础用户态，输出各自的 buildroot.efi、kernel.config、files.txt、audit.json 和 SHA256SUMS。

虚拟机验证使用 Debian 的 qemu-system-x86 和 ovmf。给普通用户开放 /dev/kvm，从 /work/repo 运行 `python3 m23-recovery.py test` 或 `task m23:test`。默认从 /usr/share/OVMF 读取 4M 模板，可用 OVMF_DIR 指向已校验的解包目录。测试只用本次构建的 QEMU UKI，在临时目录创建虚拟 ESP 和变量副本，无需旧测试盘或 Windows。Windows 上仍可使用已有的 WINQ 11.2、WHPX 和 EDK II 在导出后运行同一任务。

在现有 7945HX 上工作区位于隔离根 `/var/lib/machines/br-m23/work`，由 systemd 的 RootDirectory 映射为 `/work`。在控制机使用 SSH、Task、uv 和 Python 3.14+，以同一提交运行 `task m23:export`，只取通用镜像、清单与对应源码至 dist/m23/public。用 `task m23:release` 在 dist/m23/release 准备并扫描资产，默认从候选版取得 SDK，不执行上传。发布新版本需独立 Tag，禁止覆盖已发布文件。正式版的 SDK 对应源码按清单关联到 [m23-rc1](https://github.com/dsoyet/buildroot/releases/tag/m23-rc1) 的分卷，需一同保留。

### 路径 B Zenbook 空白 Home

1. 在可信控制机核对下方记录的校验清单摘要。运行 `task m23:verify -- --sums-sha256 <SHA256SUMS的摘要>`，核对正式 Release 全部附件、关联源码分卷和合并摘要。单独使用镜像时也应先核对可信清单，再检查 `buildroot-ux.efi`、`gcc-15.3.0-m21.tar.gz` 和 `manifest.toml`。通过已验证主机密钥的 SSH 把公开镜像送到设备 RAM。
2. 在设备上保留可信的管理入口、SSH 主机密钥、管理员公钥、无线配置、机器 ID 和磁盘标识。首次从已初始化的 M22 进入 M23 时，管理员在运行中的设备执行 [provision.sh](external/m23/provision.sh)，它在 RAM 中从本机核对并生成 `/etc/ux-fstab` 和 `/etc/ux-serial`。公开镜像的 fstab 引用前者。用 `/usr/libexec/m19 check-current` 检查只读挂载的活动镜像，用同一工具的 `merge 当前镜像 公开镜像 临时镜像` 在设备 RAM 中预检合并，再卸载 ESP。私有镜像只能留在设备内。
3. 已有空白 ext4 时直接挂载。重建文件系统需当次独立授权，先通过虚拟机和发布检查，逐项核验第 17.3 节身份、容量、UUID、直挂和回滚条件，停止桌面、用户服务及相关套接字，正常卸载，复查所有挂载命名空间和块设备占用。只对匹配的 p5 创建一次 ext4，保留 PARTUUID。需要维护工具时可在空白构建机运行 `bash repo/external/m23/maintenance.sh`，将校验后的 install-tools 放到设备临时目录，不写入镜像。任何普通 Task 均不执行格式化。
4. 在设备 RAM 系统中由管理员执行 `os update /tmp/buildroot-ux.efi REV SHA256`，参数来自正式清单。它校验通用镜像，合并系统配置并排除 Home。核对 ESP 上 `buildroot-previous.efi` 等于升级前的活动镜像，保持启动项和 BootOrder，正常重启。已运行同版私有镜像时无需再次更新。检查 `desktop-storage.service`、`/home/share` 直挂 ext4 的 nosuid,nodev、属主 1000:1000 及权限 0700。若 ESP 和设备初始化信息也已丢失，需另行在可信环境中重设设备身份和管理入口。
5. 用 share 身份和默认 Home 执行下列命令。下载缓存仅限已校验的上游输入、Git 对象、Cargo 注册表与锁定的构建依赖。不要复用 bin、target、安装记录或旧配置。中断后仅在本次新 Home 中用 `home.sh --resume` 继续。

```sh
set -eu
set -a
. /etc/share.env
set +a
cd "$HOME/src"
git clone --branch m23 --single-branch https://github.com/dsoyet/buildroot.git buildroot
cd buildroot
sh external/m23/home.sh
```

[home.lock](external/m23/home.lock) 固定用户 GCC SDK、Rustup、Rust minimal、CMake/Ninja、libclang 和 rusty_v8 输入。临时 GCC 自举官方 Rust 和个人 mise，随后用 mise 管理 GCC 及 Rust。按 [Cargo 提交清单](external/m19/install.sh) 使用 --locked 编译安装，uv 安装 CPython 3.12.16，mise 安装 Go 1.27.5。桌面以 share 身份启动，首次启动才写入 Niri 默认配置。

在控制机执行 `uv run --no-project python external/m23/gateway.py --install` 安装 7945HX 的受限入口。然后运行 `uv run --no-project python external/m23/enroll.py --known-hosts <已核验的设备主机密钥文件>`。已登记设备只替换唯一匹配的受限公钥。全新构建机尚无该记录时追加 `--first-registration`。新私钥只在设备 Home 生成。share 在干净的项目根依次用 `os status`、`os build`、`os status` 和 `os export` 核验远程构建与导出。受限服务离线使用路径 A 的本次产物，只有作业目录可写。

管理员执行 `systemctl start niri`。share 在仓库内运行 `sh external/m23/home-test.sh`，检查应用、语言、Codex 未登录入口和沙箱。合并一次正常重启，再执行 `sh external/m23/home-test.sh reboot`，并核对 `systemctl --failed`、启动记录与 Home 持久性。

### M23 验收记录

2026-12-30，基线 main `ef9cc7c`，候选 [m23-rc1](https://github.com/dsoyet/buildroot/releases/tag/m23-rc1) 为 `8d75ff6`，正式 [m23](https://github.com/dsoyet/buildroot/releases/tag/m23) 为 `696941224e3c13306db90ac5b45ec08c31b56b16`。候选 SHA256SUMS 摘要为 `b8491994beff8a5a4ccdf814fe3322f930e764fd70aee3a38e51e4bed5879e7f`，正式版为 `29e510a2cb214592cba8df1622eb37e2deb4768f5a664f072bf515634911c1d0`。这些值用于完整性校验，未另作数字签名。

| 指标 | M22 | M23 实测 |
| --- | ---: | ---: |
| UX 公开 UKI | 72.45 MiB | 72.47 MiB（75,991,040 字节） |
| QEMU 公开 UKI | 57.33 MiB | 57.39 MiB（60,181,504 字节） |
| 用户 GCC SDK | 72.05 MiB | 72.05 MiB（75,547,038 字节） |
| External SDK | 107.46 MiB | 107.46 MiB（112,674,964 字节） |
| 建立隔离根至最终 UKI | 未完整验收 | 约 42 分 31 秒 |
| 其中下载 External SDK 至最终 UKI | — | 26 分 49 秒 |
| 全新安装 | — | 45 分 49 秒至桌面，47 分 12 秒含重启验收 |
| Cargo | 12 包、13 程序 | 12 包、13 程序 |
| 恢复依赖的历史输出目录 | 未完全排除 | 0 |

**T01–T02**　正式版 15 个附件及关联的候选版 16 个 SDK 源码卷经 GitHub 匿名独立下载，逐项核对 SHA-256，两组源码卷合并摘要也匹配。两份 SDK 直接复用已验收归档，未重压。逐项解包检查 SDK、通用 UKI 的 initramfs 和发布资料。UX 和 QEMU 分别包含 2,078 和 1,894 项，ELF 依赖审计分别为 221 和 218 项。两种镜像均通过用户 SDK 的 64 条运行库路径校验。

**T03–T05**　7945HX 上建立独立 Debian 13.8 根，仅用通用宿主软件、已校验的公开源码镜像和固定输入。10:48:19 UTC 建立隔离根，10:52 从 GitHub 克隆，后续推送并校验的提交经 Git bundle 快进。11:04:01 从公开候选版下载 External SDK，11:07:54 整档校验通过。Buildroot 和 Linux 的初始编译提交为 `12e72de`。UX 音频补齐仓库内头文件路径，修复暂存树硬链接后重新展开本轮 rootfs.tar，于 11:30:50 完成正式版封装。计时包括期间的候选发布等待和修复。Buildroot 主脚本 1,018 秒，两套 Linux 6.18.7 内核并行编译，QEMU 172 秒、UX 207 秒。104 个下载输入通过 SHA-256，实际清单和宿主软件版本见 build-info.tar.gz。没有重编 GCC、Binutils、glibc、Rust 或 LLVM 工具链。

两种 Profile 的目标组件版本、四库 ABI 摘要、特权文件和固件与 M22 一致。实际配置差异包括编译器文件名、GCC 插件及未启用内核 Rust 时的工具探测。UX 只收录本轮 77 个模块，去掉与既定 HW_RANDOM=n 及 X86_PKG_TEMP_THERMAL=y 不符的 6 个残留模块。BusyBox 增加 unzip 和 sha256sum，移除旧 root 的 Nu 配置和已不在系统内的 Pinyin 数据许可文件，保留 Noto 许可。QEMU 去掉 Intel 专用 drirc。UX 的 fstab 和磁盘身份由本机提供。提交标识、构建时间和上述内容变化会改变 UKI 哈希。未验证字节级可重现性。Debian QEMU 10.0.13 和 OVMF 2025.02-8+deb13u1 在无网络 KVM 中从临时虚拟 ESP 引导，6.6 秒进入维护 shell，核对版本、公开身份、SSH、空白 Home 和失败单元通过。

**T06–T08**　仅本次授权无备份重建 UX5406SA 的 p5。检查机型、型号、序列号、238,871,904,256 字节容量、旧 ext4 UUID、PARTUUID、当前挂载、供电与启动状态。在 RAM 核对管理配置、镜像摘要和合并结果，正常停止 Home 使用者、卸载，复核各进程挂载和块设备占用后只格式化一次。新 UUID 与旧值不同，PARTUUID 未变。设备内 os update 使用独立下载的正式 UX 镜像，ESP 上 M22 回滚文件与安装前的活动镜像逐字节摘要相同。未写 NVRAM，未改分区表、Windows 或其他分区。两次开机后均比对了 6 个分区的起点、长度与标识，以及 BootOrder、BootCurrent、所有 7 个 EFI 启动项和 Secure Boot 状态，均与安装前一致。

真机安装计时从首次正式复核开始，包含设备内合并预检、格式化、安装启动、源码及 SDK 获取和应用恢复。首次启动核实 share 1000:1000、0700、nosuid,nodev，Cargo、SSH 和源码目录为空，无工具链或构建缓存。新 Home 直接从 GitHub 克隆 m23 并从正式 Release 下载用户 SDK。公开下载缓存仅含上游源码与锁定的构建输入，用 `CARGO_NET_OFFLINE=true` 读取本次准备的 Git/Cargo 下载缓存。Rustup 1.29.4 安装官方 Rust 1.100.0，先用临时 GCC 15.3.0 编译 mise 2026.12.21，再由 mise 管理 GCC 和 Rust。全部应用均在真机新 Home 中从固定 Git 提交执行 Cargo 安装。核对 12 个包对应的 13 个程序为 mise、pinyin、terminal、player、files、panel、nu、niri、bwrap、codex、uv、uvx、deno。uv 0.14.0 安装 CPython 3.12.16，mise 安装 Go 1.27.5，下载归档通过固定摘要校验。

**T09–T12**　C、C++、Rust、Python、Deno 2.9.10 和 Go 最小程序通过。Niri 26.4.0、Terminal 和 Nushell 0.108.0 运行正常，交互式 Nu 可直接调用开发工具。Codex CLI 0.137.0 在临时空配置下显示登录菜单，沙箱内可执行 Cargo 和 Rust 程序，向项目之外写入被拒绝。未登录或调用模型。新建受限 SSH 身份后，从 Zenbook 实测 os status、os build、os export，导出镜像通过校验且未用于更新。安装后合并一次持久化重启，开机 ID 已变化，桌面自动恢复，24 项安装记录、配置、应用和工具链摘要一致，远程入口可用，系统为 running，失败单元为零。T01–T12 全部通过。

同一提交的远程 UX 再封装与正式版字节数相同，SHA-256 不同。对照 PE 段，差异只在 .cmdline 身份和 .initrd。initramfs 路径和权限相同，77 项修改时间不同。除基线索引外，只有 os 与 m19 两个 ELF 的数据不同。去除编译时嵌入的随机临时源码目录名后两者均一致。

**恢复限制**　需保留正式与候选 Release、可信的校验摘要、设备级初始化信息及管理通道。还需能从公开上游或匹配摘要的镜像取得 Debian 软件包、Buildroot 下载源、Nix 二进制缓存中的固件和 EFI stub、Intel 微码、字体、Rust 官方组件、个人 GitHub Fork 及 Cargo.lock 对应的 Git/crates.io 依赖、PyPI 构建依赖、rusty_v8、CPython 和 Go 发行物。具体版本、URL、ABI 和摘要见 manifest.toml、build-info.tar.gz 及仓库锁定清单。上游撤档且无校验匹配的镜像时，恢复会中断。本轮使用了公开下载缓存，未测试断网重建、丢失 ESP 后的裸机引导或完整历史回归。硬件基准和长期稳定性不在本轮范围内。

## M22.2 构建机与系统（历史记录）

系统交付提交为 `fc67c63`，用户环境提交为 `c68ccce`。两个 SDK 独立发布。[用户 SDK](external/m22/user.toml) 供 share 直接在目标系统开发。[交叉 SDK](external/m22/cross.toml) 仅供 7945HX 的 Buildroot 构建。两者都取自已有的 Buildroot 产物，未采用第三方工具链。首次获取用户归档及空白 Home 操作见下节。

### 构建与恢复

CS64 在仓库根目录使用现有 Task、uv、SSH 和 WINQ。按顺序执行，QEMU 和 UX 复用同一受锁的 7945HX 工作区。历史 M2.2 的 `STAGE=m22` 不变。前两项验收的说明见 M22.1，已有通过记录和测试快照时直接从构建开始。

~~~sh
task m22:sdk
task m22:kvm
task m22:test
task m22:build
task m22:package
task m22:test MODE=system
task m22:build PROFILE=ux
task m22:package PROFILE=ux
~~~

- dist/m22/toolchains 提供 manifest.toml、SHA256SUMS 和两份归档。固定源位于已登记构建机的 Debian 环境，控制端通过认证 SSH 下载，未公开上传二进制。迁移时将校验后的两个 SDK 放回清单指定的容器路径。仅需重新导出交叉 SDK 时，以 brhello 创建 /storage/brhello/m22-cross，执行 [cross-pack.sh](external/m22/cross-pack.sh)。旧 m2-sdk 只在这次导出时需要。
- [新配置](external/m22/cross_defconfig) 在 /storage/brhello/m22-os/cross 内解包 SDK，Buildroot 2026.11 按 External Custom、preinstalled、x86_64-linux 前缀生成包装器和 staging。保留 x86-64 LP64、glibc 2.44、最低内核 6.18.0、Linux headers 6.18.7、NPTL、TLS、SSP strong 和 C++。M21 实际使用 M51 的外部工具链包装器并间接依赖 m2-sdk。M0 起初内部构建 GCC，M2 增加 C++。本次把交叉编译器、Binutils、支持库和纯工具链 sysroot 单独固定，清除旧包装器并修正相对查找。初版 libgcc_s 误选旧 M0 文件，恢复 GCC 使用的 lib/../lib64 路径并统一到 M2 同版运行库后通过逐文件比较。
- 沿用 7945HX 的 br-m51、宿主 C/C++、Make、Python、Git、rsync、补丁及压缩工具、M3 官方 Rust 1.100.0、M51 宿主工具（含 wayland-scanner、Zstd）和只读 dl、bb.config。仍需原有公共组件缓存。通过 [Buildroot 钩子](external/m22/cross.mk) 只为本次构建导入匹配的 PAM、crypt、OpenSSL、Wayland、systemd 等接口和 libzstd.a，避免重建 PAM 及其宿主依赖。组件构建使用最小骨架，最终 PID 1 仍为 systemd。沿用 M17 固定根树的系统组件、M51/M8 的虚拟机图形音频文件、M18 测试内核和 UX 内核、驱动与固件。无需旧内部工具链的构建过程。没有从空白机器重新生成全部历史组件。
- dist/m22/{qemu,ux} 各含 buildroot.efi、SHA256SUMS、files.txt、audit.json、build.config、build.log。构建日志累计记录同一外部输出树的首次和增量构建。UKI 不再固定用户 SDK 摘要或添加旧 SDK 路径，保留默认 mise shims。用户工具升级无需重建系统。程序分别由 Cargo、uv、Deno 管理。
- 已登记的节点执行一次 `uv run --no-project python external/m19/os-gateway.py --install` 更新受限构建入口，沿用 os19 和原有 SSH 身份。笔记本继续使用 `os build`、`os status`、`os logs`、`os cancel`、`os resume`、`os export`。无需更换用户盘或重新登记启动项。

部署遵守 [SPEC 第 14.4 节](SPEC.md)。先在虚拟机验收，再核实设备、磁盘、p1/p5、活动版本和镜像、空闲空间及运行状态。按下节在 M21 上配置 mise、保留回退 SDK、对比应用，确认来源及 SHA256SUMS 后由管理员执行 `os update FILE REV SHA256`，使用 UX 公开 UKI、构建时的完整 Git 提交及镜像摘要。更新在设备内合并私有状态。核验 buildroot-previous.efi 与更新前身份相同，卸载 ESP，再集成重启一次。冲突或校验失败时停止。需要恢复系统时在可维护的系统内执行 `os rollback`，核对交换后的镜像并在下次启动生效。未能启动时使用已有固件文件启动途径选择 EFI/Linux/buildroot-previous.efi。不要改 BootOrder、写 NVRAM 或上传私有镜像。save、update 和 rollback 都排除 Home，用户工具链单独回退。

### M22.2 验收与部署记录

2026-12-30，M22.1 先在原 M21 上验收。随后执行独立外部工具链构建、联合虚拟机验收和一次 UX5406SA 部署。

| 指标 | M21 | M22 |
| --- | --- | --- |
| Zenbook 公开 UKI | 72.48 MiB | 72.45 MiB（75,973,632 字节） |
| QEMU UKI | 57.37 MiB | 57.33 MiB（60,117,504 字节） |
| Zenbook 解压 newc，不含早期微码 | 171.08 MiB | 171.05 MiB |
| 用户 GCC SDK | Buildroot，sdk-init，74.35 MiB | M21 预编译重封，mise，72.05 MiB |
| 构建机 | M51 External 引用旧 SDK | 独立 External 归档，107.46 MiB |
| GCC 源码构建 | 历史已完成 | 未执行 |
| GCC / Binutils / glibc / headers | 15.3.0 / 2.46.1 / 2.44 / 6.18.7 | 相同 |
| Rust / Rustup / mise | 1.100.0 / 1.29.4 / 2026.12.21 | 相同 |
| Cargo 安装 | 12 包、13 个程序 | 全部保持 |

- T09–T11 交叉归档 SHA-256 为 `41dbce32ff5e8b15ef4aa2bf573d56c335c5621b7eb7e7a7a8f193e998d82399`。独立输出用时 25 秒构建 Buildroot 组件。实际编译 Kconfig、工具链包装器、host-patchelf 0.13 和 BusyBox 1.38.0，保留原 applet 配置及 PAM。安装外部运行库并逐一核对，libc、加载器、libgcc_s、libstdc++ 及其余系统运行库均与 M21 一致。使用新包装器链接 os、镜像维护程序和 UX 的 power-idle。未源码构建 GCC、Binutils、glibc、Rust、LLVM，未重编 Linux 6.18.7、systemd 262.2 或 Mesa 26.2.8。控制端计时 QEMU 构建 29.6 秒、打包导出 3.7 秒，UX 复用组件后为 9.7 秒和 4.1 秒，含摘要检查，不含首次导出 SDK 和 VM 验收。
- T12–T15 WHPX 无盘 UEFI 到维护 Shell 8.0 秒，sh、sshd 和 os 可用。M21 Home 经 M22.1 迁移的快照启动 Niri、Terminal、Nu、Files、Pinyin 和 Panel，窗口读回通过。两种内核摘要未变化。QEMU 218、UX 221 个系统 ELF 无缺失依赖，无新增失败服务。用户服务和 Codex 沙箱可调用 GCC、Rust、Cargo 和 mise。WHPX 仍有已知寄存器 00002095 警告。
- T16 在一次性 QEMU ESP 上用 M22 执行 save，指定 M21 公开镜像执行 update，再 rollback。回滚后文件 SHA-256 与保存时完全相同。解包确认系统标记存在、Home 无子项，应用和安装记录保持。未在真机执行回滚或第二次重启。
- 真机核实 M21 私有镜像、设备和 Home 后配置 mise。通过真实编译和动态链接测试，更新 7945HX 受限命令。使用公开 UX 镜像 `507559ea553626a2bdc486848f710cd277f3dd377df8017e152a46b801905d08` 更新。私有 UKI 为 75,982,848 字节，保留并核验原 M21 的 75,978,240 字节回滚 UKI。一次重启后核对启动身份、p5 挂载、1000:1000 和 0700、桌面及 Terminal 焦点、用户服务、工具链、Player 动态依赖和 os status。Cargo 两份记录、程序、安装清单及 Nu/Niri 配置摘要一致。Go 1.27.5 保留。Codex 0.137.0 默认沙箱运行外部编译的 C 和 Rust 程序成功。未登录或调用模型，未格式化、写启动变量或重装应用。无失败单元，ESP 已卸载，保持运行。此次未另从笔记本提交一次远程全构建。

## M22.1 用户工具链

基线为 GitHub main de42f44。此阶段使用原 M21 UKI。控制端在仓库根目录执行 `task m22:sdk`，通过现有 SSH 从 7945HX 取回固定归档，核对摘要并输出至 dist/m22/toolchains。用户包为 [M21 Buildroot 原生 SDK 的预编译发行归档](external/m22/user.toml)。[一次性转换](external/m22/user-pack.sh) 在构建容器的 /storage/brhello 下以 brhello 运行，参数依次为 m21/m19/images/native-sdk.cpio.zst、m21/m19/root 和已有的 m22-user 目录。只重封归档，保留原配套的 CRT、头文件、库链接、pkg-config 和 ABI.SHA256，安装时恢复指向系统运行库的链接。无需第二套 sysroot。

### 选择依据

[Bootlin stable-2026.08-1](https://toolchains.bootlin.com/releases_x86-64.html) 的 [SHA-256](https://toolchains.bootlin.com/downloads/releases/toolchains/x86-64/tarballs/x86-64--glibc--stable-2026.08-1.sha256) 为 `cde893afab04ac7dcd15c46aac214ff550441b982536124c88a71146a0eeedd3`。实测 x86-64 GCC 15.3.0 在 M21 根树副本能编译运行简单 C/C++，两侧均提供 GLIBC_2.44、GCC_14.0.0、GLIBCXX_3.4.34、CXXABI_1.3.15。但 Bootlin 的 glibc 2.44-36、加载器、libstdc++ 和 libgcc_s 均不符合原来的四项摘要。其 Binutils 2.45.1、Linux headers 5.10.269 与原版本不同。目标端 relocate-sdk.sh 因 readlink -f 等要求失败，默认 sysroot 无 linux/landlock.h、wayland-client.h、vulkan/vulkan.h。不能直接用于现有开发流程。仅凭摘要差异不能断言符号不兼容。

[tttapa](https://github.com/tttapa/toolchains) 的对应 x86-64 组合采用更早的 glibc 和 headers。[Conda-forge](https://github.com/conda-forge/ctng-compilers-feedstock) 拆分编译器和开发包，还需处理环境前缀。这两项只比较发布配置。保留 M21 已验收的 GCC 15.3.0、Binutils 2.46.1、glibc 2.44、Linux 6.18.7 头文件和 libstdc++.so.6.0.34。

### 安装、选择和恢复

将 gcc-15.3.0-m21.tar.gz 传入目标机。以 share 在项目根目录执行，已有 M21 环境只运行第一条。新 Home 先按 M20 的 bootstrap.py 步骤准备临时 CMake 和 Ninja，再运行第二条。

~~~sh
sh external/m22/bootstrap.sh /path/to/gcc-15.3.0-m21.tar.gz
sh external/m22/bootstrap.sh /path/to/gcc-15.3.0-m21.tar.gz "$HOME/.cache/bootstrap"
~~~

[配置脚本](external/m22/user.sh) 复用 ~/.cache 下的同一归档，使用 mise HTTP 后端的本地 file URL、固定 SHA-256 和安装钩子。首次以临时 GCC 编译 [mise](https://github.com/dsoyet/mise/commit/06ae35f6bab6d2992cc55ce8121f9fc75afcd597)，沿用 M21 的 Rustup、Cargo --locked、功能选择和默认目录。临时目录在退出时清理。已有 mise 不重复安装。新盘需要全部应用时可以改用 `sh external/m19/install.sh --sdk ARCHIVE TOOLS`，不要在已有应用的 Home 执行。

- 用 `mise ls http:gcc`、`mise where http:gcc`、`mise which gcc` 和 `mise exec -- gcc -print-sysroot` 检查。命令由 mise shims 提供，安装位于 ~/.local/share/mise/installs。可用 `mise install http:gcc` 按已保存配置重装。升级时以新发布的版本、URL 和 SHA-256 一起更新 mise use 声明，不能只改版本。遇到 ABI mismatch 停止使用该版本，选回与系统匹配的归档，禁止替换系统库。Rust 按下文 M21 的 mise/Rustup 方式单独更新。
- 原 M21 SDK 目录在 ~/.local/share/buildroot/sdk 下按摘要追加 .m21 后缀，避免卸载后隐式回退。需要恢复旧环境时先回到 M21 系统，以 share 运行 `mise unuse -g http:gcc`、`mise uninstall http:gcc@15.3.0-m21`（若仍安装），将该目录改回原摘要名，重新进入会话。M21 UKI 也可直接使用兼容的 mise GCC。
- 运行 `task m22:kvm` 验证隔离空盘自举。运行 `task m22:test` 验证已有 Home。M21 的原 WHPX 快照为临时盘，首次从 M19 合成数据盘创建 qcow2 覆盖层并复现 M21 迁移，之后复用该快照。仅 VM 使用串口 root。

### M22.1 验收记录

2026-12-30，M21 QEMU 公开 UKI 的 SHA-256 仍为 `25a2c147977e368535e4c1490c8c75f9f6b4e97a3e0a212a943d39dc226056b5`。

- T01–T02 用户归档 75,547,038 字节，SHA-256 为 `83edbe1e21d0104bfccf65e7e3d290aa87d7fd7b94ca2857fb597a394967e93e`。隔离根副本验证错误摘要被拒绝、重复选择、卸载和重装。WHPX 和 KVM 的实际 sysroot 位于 ~/.local/share/mise/installs/http-gcc/15.3.0-m21/usr 下。
- T03–T05、T08 两个虚拟机均编译运行 C、带异常的 C++ 和 Cargo build.rs 调用 cc 的 Wayland/Vulkan 项目。默认链接、立即绑定、加载器依赖和版本化符号通过。搜索路径与新程序未检出构建机目录。原 GCC 自身的 verbose 配置历史仍包含构建路径。
- T06 7945HX KVM 独立空白 ext4，使用已核验的官方 Rust 缓存和公开源码缓存，Rustup 1.29.4 安装 Rust 1.100.0，Cargo 按锁文件从个人 Fork 06ae35f6 安装 mise 2026.12.21，未优化 release 用时 3 分 15 秒。临时 GCC 已清理。保留上游 dead_code 和 proc-macro-error2 将来兼容性警告。
- T07 WHPX 对比迁移前后的 Cargo 两份记录、安装清单和 13 个程序文件摘要，12 包全部保持。最初混合项目的 C 对象缺少 -fPIC，加载器探针也需使用 ./ 相对路径。修正后 WHPX 整体验收通过，KVM 在同一已自举盘上单独复验编译及 ABI，未再次安装 mise。证据在 dist/m22 的 kvm*.log 和 qemu/user-*/desktop.log。

## M21（历史记录）

### 从 M20 迁移

先在控制端核验对应 Profile 的 SHA256SUMS、构建提交及设备。保留原 SDK 目录。使用已有 SDK 和 mise，在项目根目录以 **share** 执行以下命令。此路径不运行整套安装清单。

~~~sh
cargo install --list
sh external/m21/bootstrap.sh
mise ls
rustup show active-toolchain
rustc --print sysroot
cargo install --list
~~~

比较安装记录，核对 GCC 与应用。管理员使用 `os update FILE REV SHA256` 在本机合并设备状态，参数分别为已验证的公开 UKI、完整提交号和镜像摘要。保留 ESP 的 `EFI/Linux/buildroot-previous.efi`。仅在核验成功后重启一次。M20 的 sdk-init 只接受原 SDK，切换后由 **share** 执行 `sdk-init /path/to/native-sdk.cpio.zst` 安装 M21 归档。系统按归档摘要选择 SDK，旧目录供回滚。私有镜像含设备身份，禁止上传。

### 空白 Home

基础系统挂载并准备 Home。按下方 M20 的 [bootstrap.py](external/m20/bootstrap.py) 步骤从两个已校验 wheel 提取临时 CMake 4.5.2、Ninja 1.13.2，将目录复制到 ~/.cache/bootstrap。以 **share** 在项目根目录用 sh 执行。

~~~sh
sdk-init /path/to/native-sdk.cpio.zst
sh external/m21/bootstrap.sh "$HOME/.cache/bootstrap"
~~~

[自举脚本](external/m21/rustup.sh) 通过 HTTPS 下载官方 [rustup-init 1.29.4](https://static.rust-lang.org/rustup/archive/1.29.4/x86_64-unknown-linux-gnu/rustup-init.sha256)，用现有 Git 校验固定的 SHA-256 blob 摘要。Rustup 使用 minimal 安装 [Rust 1.100.0](https://static.rust-lang.org/dist/channel-rust-1.100.0.toml) 的 x86_64-unknown-linux-gnu 工具链。Cargo 从 [dsoyet/mise](https://github.com/dsoyet/mise/commit/06ae35f6bab6d2992cc55ce8121f9fc75afcd597) 按锁文件构建 mise。随后执行 `mise use -g rust@1.100.0`。已有 mise 时跳过源码安装。按需使用 [应用清单](external/m19/install.sh) 中的单项命令。全新系统需要安装全部应用时，第二条命令可换成 `sh external/m19/install.sh "$HOME/.cache/bootstrap"`，它会先自举。

Rustup 维护 ~/.rustup，Cargo 继续使用 ~/.cargo/{bin,registry,git}。[mise](https://mise.jdx.dev/lang/rust.html) 负责版本选择和升级。项目用 mise.toml 声明版本，`mise exec -- rustup show active-toolchain` 核对实际选择。用 `mise upgrade rust` 在声明范围内更新，固定版本要先调整声明。保留默认 ~/.local/share/mise、~/.local/share/uv、~/.cache/deno、~/src。更新工具和应用无需重建 UKI、SDK 或执行 os save。

### 构建与维护

CS64 和 7945HX 复用 M20 的构建环境、dist/m20/{qemu,ux} 及远端 m20/m19/images/native-sdk.cpio.zst。先完成 QEMU 打包和验收，再切换到 UX。每次 KVM 验收都创建新的测试盘，WHPX 使用已有合成盘 dist/m19/qemu/data.raw 的临时快照。

~~~sh
task m21:build
task m21:package
task m21:kvm
task m21:test
task m21:build PROFILE=ux
task m21:package PROFILE=ux
~~~

KVM 默认联网下载 Rust。复用下载时，在 dist/m21/downloads/ 放置已固定的 rustup-init、dist/channel-rust-1.100.0.toml 及其 .sha256，以及 dist/2026-11-12/ 下清单对应的 cargo、rustc 和 rust-std 三个 tar.xz。来宾将只读缓存作为 Rustup 的下载源，仍由 Rustup 安装。

每种 Profile 交付 dist/m21/{qemu,ux}/ 下的 buildroot.efi、native-sdk.cpio.zst、SHA256SUMS、audit.json、files.txt。已登记节点通过 `uv run --no-project python external/m19/os-gateway.py --install` 更新受限命令。沿用 os build、status、logs、cancel、resume、export。远程作业的匹配 SDK 位于 os19/m19/images/。os save 排除整个 Home，os update 和 os rollback 仅切换系统。

### M21 验收与部署记录

2026-12-30，以 GitHub main 的 3425620 为基线。QEMU 公开镜像来自 4f021c8，UX 来自 1337d4c。两者之间只更新了验收入口、测试下载缓存和文档。7945HX 的增量构建和打包分别为 QEMU 6.8、5.1 秒和 UX 7.3、6.0 秒，含控制端基线检查或导出。按 SHA256SUMS 复核两套交付文件。

| 指标 | M20 | M21 |
| --- | ---: | ---: |
| Zenbook 公开 UKI | 263.62 MiB | 72.48 MiB |
| QEMU UKI | 248.53 MiB | 57.37 MiB |
| Zenbook 解压后 newc（不含早期微码） | 733.27 MiB | 171.08 MiB |
| UKI 中 Rust 专用 LLVM | 198.60 MiB | 0 |
| UKI 中 Rust LLD 及适配程序 | 12,252,688 字节 | 0 |
| GCC SDK 压缩归档 | 79.86 MiB | 74.35 MiB |
| Zenbook ~/.rustup/toolchains 实占 | 0 | 599.54 MiB |
| Cargo 安装记录 | 12 包、13 个程序 | 12 包、13 个程序 |

LLD 沿用 M20 审计的原始字节数（约 11.69 MiB）。真机用 Nu du 的 physical 统计，整个 ~/.rustup 加 ~/.cargo/bin/rustup 占 619.94 MiB，命令代理为符号链接，不重复计算。SDK 压缩后 77,964,473 字节，两种 Profile 的 SHA-256 同为 `d1e913e138dd8583473212318f19f917ab605f9603ccc2a47ffad92334055669`。

- T01–T02 两种内核摘要与 M20 一致。跳过原生开发链覆盖树，仅在构建机复用已有 Rust 编译维护程序。M20 中直接引用专用 LLVM 的只有 librustc_driver 和 rust-lld。按实际链接保留 glibc、libgcc_s、libstdc++、图形及音频运行库和别名。系统 ELF 分别为 218、221，SDK 为 38，递归检查未发现缺失依赖。UKI 不含 Rust 或 GCC 开发链。WHPX 无盘验证 systemd、sshd、sh 和 os，保留既有寄存器警告。
- T03–T05 KVM 使用 24 vCPU、48 GiB、独立空白 ext4。首次联网测试在编译前停止，修正 BusyBox 不支持的 command -v 检查，换新盘重跑。SDK 文件清单仅移除 usr/bin/rustdoc、usr/bin/ld.lld 和 usr/lib/rustlib。用官方缓存安装 Rust，复用公开 Git、crate 和 M20 临时构建工具。Cargo 从 06ae35f6 编译安装 mise 2026.12.21，未优化 release 用时 3 分 12 秒。上游报告未使用方法及 proc-macro-error2 2.0.1 的未来兼容性警告。
- T06–T07 mise 选择 1.100.0，Rustup 报告 RUSTUP_TOOLCHAIN 生效。rustc 和 Cargo 均为 1.100.0，sysroot 在 ~/.rustup。Rust、C、C++ 编译运行通过。原生依赖由 mise 构建的 libz-ng-sys 覆盖。
- T08–T09 WHPX 快照从官方 HTTPS 下载并安装，保留两份 Cargo 记录、桌面、Terminal、Nu 和用户服务。PATH 中 ~/.local/share/buildroot/rust-shims 只将 Rust 命令转到 mise shims，其后依次为 Cargo、~/.local/bin、完整 mise shims、当前 SDK 和系统。root 不使用用户路径。
- T10 KVM 解包 os save 的私有 UKI，系统标记存在，/home/share 无子项。真机更新后核对上一版身份，未执行回滚启动。

UX5406SA 按第 14.4 节核实设备、分区和活动 UKI，更新 7945HX 受限入口。share 复用官方完整性校验过的下载缓存和已有 mise，原 Go 1.27.5 保留。os update 合并设备状态后私有 UKI 为 75,978,240 字节，原 M20 的 276,386,304 字节镜像移至 buildroot-previous.efi。未格式化或写入启动变量。一次重启后通过 SSH 核实启动身份、Home 直挂及权限，安装匹配 SDK，保留旧 SDK。

迁移前、切换前和重启后核对两份 Cargo 记录、cargo install --list、13 个应用二进制、Niri 和 Nu 配置，摘要一致。Terminal 获得焦点，Niri、Terminal、Nu、Files、Pinyin、Panel 环境正确，Player 动态加载检查通过。systemd 用户服务和 Nu 可直接使用工具链。Codex 0.137.0 默认只读沙箱可调用 rustc、Cargo、GCC、mise 并运行新编译的 Rust 程序。沙箱内直接编译因无法写临时文件被拒绝，编译在沙箱外完成。未放宽沙箱权限，未登录或调用模型。os status 正常，无失败系统及用户单元，ESP 已卸载，真机保持运行。

## M20（历史记录）

### 从 M19 迁移

保留 share（1000:1000）、Home 直挂、Niri、Nushell 和全部 Cargo 安装记录。使用同一 Profile 的公开镜像和 SDK，先在控制端校验 SHA256SUMS。旧版 M19 的布局标记、维护锁和更新协议继续使用。仅在设备所有者确认后，管理员可在设备上运行 `os update FILE REV SHA256`。三个参数分别为已核验的公开 UKI 路径、构建提交的完整哈希和 UKI 摘要。更新在本机合并系统身份，保留 `EFI/Linux/buildroot-previous.efi`。有冲突就停止。不执行旧版格式化、引导项注册或应用重装流程。

重启后，以 **share** 在归档目录执行以下命令。已有 M19 应用可直接使用。只做开发环境更新时无需重启或 `os save`。

~~~sh
sdk-init native-sdk.cpio.zst
gcc -print-sysroot
cargo install --list
~~~

初始化程序复用系统现有的 SHA-256、Zstd 和 newc 实现，不需要额外解包命令。UKI 固定归档摘要，归档内的 ABI.SHA256 校验 glibc、动态加载器、libgcc_s 和 libstdc++。验证后在同一文件系统的临时目录解包并更名。重复运行逐文件核验，发现不一致即报错。路径为 `~/.local/share/buildroot/sdk/<归档 SHA-256>/usr/bin`，位于 Cargo、~/.local/bin、mise shims 之后、/usr/bin 之前。root 不使用这条 PATH。无盘时可用 sh、SSH、系统维护、rustc 和 Cargo，完整链接需先安装 SDK。

`os save` 跳过 Home，`os update` 和 `os rollback` 只切换系统。新版摘要变化时先部署匹配归档再编译。旧版目录保留供回滚使用。回滚到 M19 时由原系统提供 GCC。私有 UKI 和上一版均可能含明文设备凭据，只留在受控设备上。

### 空白 Home

先部署 SDK。M19 固定的 mise 源码依赖 libz-ng-sys，构建过程需要 CMake 和 Ninja。已有 uv 环境的用户可直接执行 `sh external/m20/bootstrap.sh`，复用 M19 的 uv 缓存。新 Home 可使用相同 wheel 中的原生文件。先在 **Linux 构建机** 运行以下命令，其中 WHEELS 为 M19 的 m19-a/mise/wheels 或相同的两个 x86_64 wheel 所在目录。

~~~sh
python3 external/m20/bootstrap.py WHEELS bootstrap
~~~

将生成的 bootstrap 目录保留执行权限复制到用户缓存下，再在 **目标系统** 的项目根目录执行以下命令。只在本次编译的 PATH 中加入这两个工具，之后可删除临时副本。目标端不依赖 Python、Go 或预装的 mise。

~~~sh
sh external/m20/bootstrap.sh "$HOME/.cache/bootstrap"
mise --version
~~~

按需选用 [M19 安装清单](external/m19/install.sh) 中的单项命令。Go 选用已验收的 `mise use -g go@1.27.5`，Deno 沿用 uv 提供的 libclang 18.1.1，bindgen 使用 GCC 的 sysroot。保留 CMake 4.5.2、Ninja 1.13.2，避免重复安装。

### 构建与验收

使用 CS64 现有 Task、uv、SSH、WINQ 和 7945HX 的 br-m51。M19 的两个公开导出目录用于重新测量基线，原 KVM 合成测试盘用于 WHPX 临时快照。保留 M19 的缓存和原始输出。每个 Profile 顺序执行，不并发写入同一远程目录。

~~~sh
task m20:test MODE=m19
task m20:build
task m20:package
task m20:kvm
task m20:test
task m20:build PROFILE=ux
task m20:package PROFILE=ux
~~~

输出至 dist/m20/{qemu,ux}/。audit.json 包含两版目录、组件、内核、压缩帧、newc 大小及差值，elf 和 sdk.elf 分别记录系统和开发工具的直接依赖及解释器，审计递归解析库和 RUNPATH。files.txt 只列实际 UKI 根归档路径，SDK 清单见 sdk.files。构建机使用隔离的 m20/ 输出和 M19 脚本，对照 dev.sh 的开发覆盖树拆分，沿用 M17 根树、M18 测试内核及已验收的 UX 内核。不重新构建 GCC、glibc、Mesa 或内核。

7945HX 已注册的受限构建入口用 `uv run --no-project python external/m19/os-gateway.py --install` 更新一次，沿用原 SSH 身份和 os19 工作区。笔记本仍使用 `os build`、`os status`、`os export` 和 `os update`。远端作业同样生成独立 SDK，镜像导出协议只传 UKI。若 SDK 摘要变化，由控制端从该作业 os19/m19/images/ 获取并核验归档。

### M20 裁剪依据

在原始 M19 公开镜像内测量普通文件有效载荷。目录和组件大小使用字节，硬链接同一份数据只计一次。压缩率随相邻内容而变，单项不分摊 UKI 压缩量。

| 组件 | M19 UKI 内 | M20 UKI 内 | 去向或保留理由 |
| --- | ---: | ---: | --- |
| GCC 驱动、cc1、cc1plus、LTO、辅助工具及数学库 | 152107216 | 0 | SDK 使用原 GCC 15.3.0 的相对 sysroot，修正 cc1plus 的绝对 RUNPATH |
| Binutils 2.46.1 | 19862464 | 0 | SDK 含 GNU ld、as、ar、调试和检查工具 |
| 头文件、静态库 | 59360761 | 0 | SDK 沿用 M19 头文件和静态库 |
| CRT、链接脚本、pkgconf 与构建资源 | 1219669 | 0 | SDK 使用匹配的 glibc 2.44 和运行库链接，按 DT_NEEDED 补全 ld 的传递依赖 |
| rustdoc | 12867704 | 0 | SDK 通过链接访问系统 rustlib |
| rustc 和编译器驱动 | 164740192 | 164740192 | 原生 Rust 1.100.0 |
| rust-std | 168145260 | 168145260 | 原生编译所需标准库和元数据 |
| Cargo | 36100400 | 36100400 | 源码构建及安装 |
| Rust libLLVM | 208242288 | 208242288 | librustc_driver、rust-lld 直接依赖。两种 Profile 的 Mesa 均未直接引用该库 |
| Rust LLD 和 gcc-ld 适配程序 | 12252688 | 12252688 | 仅放到 PATH 时默认 cargo run 报 self-contained linker 缺失，rustc 在自身 sysroot 查找 |
| 其余 LLVM 开发文件、Clang、libclang | 0 | 0 | 用户按需安装 |

保留 glibc 加载器、libgcc_s、libstdc++、图形和音频运行库及供动态加载使用的共享库别名。Git、CA、SSH、curl 负责源码与维护传输。SDK 初始化复用现有维护二进制，无独立解包器。Make、CMake、Ninja、GDB 和完整开发文档未预装。唯一特殊权限程序仍为 D-Bus helper。依赖扫描覆盖打包路径、ELF 解释器、共享库及可识别的动态加载引用，未穷举所有运行分支。

### M20 验收记录

2026-12-30，基线 03e91ed，公开镜像构建提交 8202e4e。沿用实际发布的 M19 公开 UKI 及 SHA256SUMS。以下为文件字节数，newc 指解压后的根归档，UX 的早期微码另列。

| 指标 | M19 | M20 | 变化 |
| --- | ---: | ---: | ---: |
| QEMU UKI | 344502784 | 260606976 | −83895808 |
| QEMU 内核 | 7349248 | 7349248 | 0 |
| QEMU Zstd | 336977126 | 253081413 | −83895713 |
| QEMU newc | 958110064 | 711861408 | −246248656 |
| UX UKI | 360342528 | 276428800 | −83913728 |
| UX 内核 | 7119872 | 7119872 | 0 |
| UX 微码 | 82432 | 82432 | 0 |
| UX Zstd | 352963964 | 269050006 | −83913958 |
| UX newc | 1015137064 | 768888408 | −246248656 |
| UKI 中 GCC 和 Binutils | 171969680 | 0 | −171969680 |
| UKI 中 LLVM 开发组件（含 Rust LLD） | 12252688 | 12252688 | 0 |
| Home SDK 普通文件 | 0 | 245418044 | +245418044 |
| WHPX 无盘到维护 Shell（秒） | 14.446 | 13.243 | −1.203 |
| WHPX 无盘空闲占用（KiB） | 1153248 | 903812 | −249436 |

WHPX 均用 4 vCPU、16 GiB、EDK II、无用户盘。启动时间从创建 QEMU 进程到识别串口提示符。基础命令完成后等 5 秒读取 MemTotal − MemAvailable，包含 RAM 根。每版各一次，保留 WHPX 寄存器 00002095 警告。该对比不代表真机桌面性能。

- T01–T02 两个 Profile 内核哈希均未变。QEMU 与 UX 分别缩小 24.35% 和 23.29%。无盘维护、sshd、Cargo 和 rustc 版本查询通过。
- T03–T06 7945HX KVM 使用 24 vCPU、48 GiB 和独立新建的 40 GiB 稀疏测试盘。拒绝错误归档，连续两次初始化通过。GCC 链接 Wayland 并输出 wl_display，G++ 输出 42。默认 cargo run 和带 C 对象的 build.rs 通过，rustdoc 与 LLD 可用。
- T07 空白 Home 只导入公共 Git 对象、Registry 缓存和临时构建工具。使用 Cargo 离线编译 [mise 2026.12.21](https://github.com/dsoyet/mise/commit/06ae35f6bab6d2992cc55ce8121f9fc75afcd597)，未优化 release 用时 3 分 12 秒。Cargo 安装记录和可执行版本通过。上游有未使用方法及 proc-macro-error2 2.0.1 未来兼容性警告。
- T08 复用已有 LLVM 缓存中的 Clang 24.0.0git c3223914 和资源头，使用 mise link 和 mise exec 离线编译执行 Wayland C 程序。未下载整套 LLVM，未替换原有 uv 依赖。测试命令见下方。
- T09–T10 WHPX 通过合成 M19 Home 的写时复制快照启动。检查 Niri、Terminal、Nu、Pinyin、Panel、Files、Terminal 的 Wayland/Vulkan 映射和截图，Player 仅核对动态加载。用户服务 PATH、Nu 调用 GCC 及 Codex 0.137.0 沙箱中的 Cargo、GCC、uv、Deno、mise、Go 通过。未登录或调用模型。
- T11–T12 同轮 KVM 执行 os save，取出保存后的 UKI，确认 /etc/m20-saved 存在且 /home/share 无子项。首次宿主侧解包缺少 zstd 命令，改用已有 Python 3.14 在同一产物上通过。QEMU 的 264 个用户态 ELF 分为系统 225 和 SDK 39，UX 的 267 个分为 228 和 39。无缺失依赖或失败的系统单元。

两种 Profile 的 native-sdk.cpio.zst 均为 83744156 字节，SHA-256 为 `0a186dda6399e55a93567e8e8350cf38d3315fb2032c034a016b6c779d628cf5`。使用已有 Clang 时将 bin/clang 和 lib/clang/24/include 按原结构放到 ~/.local/share/clang。以下为 sh 命令，测试源文件见 [test.sh](external/m20/test.sh)。

~~~sh
sdk=$HOME/.local/share/buildroot/sdk/$(cat /usr/lib/native-sdk.sha256)
mise link clang@24.0.0-c3223914 "$HOME/.local/share/clang"
mise exec clang@24.0.0-c3223914 -- clang --sysroot="$sdk" \
    --gcc-install-dir="$(dirname "$(gcc -print-libgcc-file-name)")" probe.c -lwayland-client -o clang-test
./clang-test
~~~

### UX5406SA 部署

2026-12-30 经确认后部署 8202e4e。升级了 7945HX 上受限入口的构建脚本，保留 SSH 身份。核验机型、磁盘、p1/p5、M19 活动镜像后，用 os update 在真机合并设备状态。私有 UKI 从 360312320 降至 276386304 字节。回读确认 buildroot-previous.efi 与重启前 M19 镜像身份相同，保留其余引导文件。未格式化、改写 BootOrder 或向 NVRAM 发出写入操作。

仅重启一次。SSH 恢复后确认新启动身份、版本、p5 直挂和 Home 1000:1000、0700。以 share 执行 sdk-init，C、C++ 和离线 Cargo 项目编译运行通过。重启前后 cargo install --list 完全相同，保留全部 12 包。Niri、Terminal、Nu、Files、Pinyin 和 Panel 的进程环境含对应 SDK 路径，Terminal 获得焦点，Terminal 和 Panel 加载 Intel Vulkan。systemd 用户环境和 Nushell 查找工具正常。Codex 沙箱成功查询 Cargo、GCC、uv、Deno、mise 和 Go 并运行新编译的 C++ 程序。os status 正常，系统与用户均无失败单元，ESP 已卸载，保持运行。

真机沿用 M19 应用，未额外安装可选 Clang 或重复执行 mise 自举。未在真机执行回滚、第二次重启、真实账号登录或模型调用。后续同范围部署遵循 [SPEC.md 第 14.4 节](SPEC.md)。

## M19（历史记录）

### 启动和安装

UX5406SA 以 PARTUUID 定位 p5，QEMU 以测试盘 UUID 定位。挂载使用 nosuid,nodev，根目录为 share:share（1000:1000，0700）。systemd 完成目录初始化后启动用户服务和桌面。空盘可从 tty3 使用 sh，缺盘仍可维护系统。Niri 使用 Home 中的首启配置，自动启动 Terminal、Pinyin、Panel 和 Files Portal。Terminal 使用 Nushell，Mod+Return 打开新终端，Alt+E 打开 Files。

在已联网、Home 已挂载的 M19 中以 **share** 执行。安装清单 [external/m19/install.sh](external/m19/install.sh) 逐条列出 Git 仓库、完整提交、package、bin 和 features，可单独执行其中的命令。每项均由 Cargo 从 Git 源码安装。首次安装后重启进入桌面，或由管理员启动 niri.service。

~~~sh
cd /home/share/src
git clone https://github.com/dsoyet/buildroot
cd buildroot
sh external/m19/install.sh
cargo install --list
~~~

升级时在对应命令中选定新的提交。比如卸载和恢复拼音输入法可运行以下命令。

~~~sh
cargo uninstall pinyin
cargo install --locked --git https://github.com/dsoyet/pinyin --rev 55623b78af915d1627e6c4bc1b4d7173527e8328
~~~

| 入口 | 职责与持久化位置 |
| --- | --- |
| Cargo | 管理普通 Rust 应用、Codex CLI 及 bwrap、uv、Deno 和 mise。使用 ~/.cargo 下的 bin、git 和 registry，安装脚本复用 ~/.cache/cargo-target。 |
| Codex CLI 0.137.0 | 在项目目录运行 `codex`、`codex login --device-auth`、`codex resume` 或 `codex exec "任务"`。认证和会话保存在 ~/.codex。Linux 剪贴板走 Wayland，bwrap 在自己的挂载命名空间适配 initramfs，保留沙箱策略。 |
| uv | `uv python install 3.12 --default` 安装 CPython，解释器和工具在 ~/.local/share/uv，入口在 ~/.local/bin。项目使用 uv，UKI 不带 Python。 |
| Deno | 提供 JS、TS、npm 和 JSR 兼容，使用默认用户缓存。Codex、Deno 的 rusty_v8 构建使用上游静态 V8 库。Deno 的 bindgen 从 uv 隔离环境加载 libclang。 |
| mise | Cargo 负责 mise 升级。仅执行 `mise use -g go@latest`。Go 位于 ~/.local/share/mise/installs，其他语言按需选择。CMake 和 Ninja 由 uv 提供给构建过程。 |

用户 PATH 依次包含 ~/.cargo/bin、~/.local/bin、~/.local/share/mise/shims 和 /usr/bin。[mise 的 Nushell 集成](https://mise.jdx.dev/shell-setup.html) 在 env.nu 生成 mise.nu，由 config.nu 加载。非交互进程使用 [shims](https://mise.jdx.dev/dev-tools/shims.html)。保留软件原生目录发现和 root 维护环境。

### UKI 构建与验收入口

CS64 使用已有 7945HX br-m51 构建环境和 WINQ。串行执行同一 Profile 的构建和打包，默认 qemu。KVM 在独立新文件上创建一次性测试盘，使用只读公共依赖缓存和来宾内的真实 Cargo，保存并重启，再把关机的合成数据盘传回本机。目标目录已有 data.raw 时应先保留它并移至其他测试目录。WHPX 对该盘使用临时快照，检查无盘维护、桌面、Vulkan 窗口和设备码提示。交互调试用 `task m19:run`。QEMU 串口具有管理员权限，只用于隔离测试。

~~~sh
task m19:build
task m19:package
task m19:kvm
task m19:test
task m19:build PROFILE=ux
task m19:package PROFILE=ux
~~~

公开产物在 dist/m19/{qemu,ux}/，包括 buildroot.efi、SHA256SUMS、files.txt 和 audit.json。复用 M17 已校验系统树、UX 内核、M18 测试内核、Mesa、GCC、Rust 和大部分开发接口，补入 Player 所需 FFmpeg、VA 和 bwrap 所需 libcap 开发文件。Zed、ACP、Chromium、Node.js、预装用户应用和用户盘镜像均不随 UKI 发布。

### 维护与恢复

在注册过的 7945HX 上使用 `uv run --no-project python external/m19/os-gateway.py --install` 扩展已有的受限构建入口。share 需要在 ~/.ssh 中配置好原有 ux-builder 身份和主机校验。项目根的 `os build`、`os status` 和 `os export` 使用公开源码及通用镜像。更新前检查源提交、镜像摘要和设备。普通用户的写入请求沿用 tty2 确认。

`os save` 将系统配置、账号、主机密钥、Wi-Fi、machine-id、电源策略以及空挂载点写入私有 UKI。显式跳过 /home/share，即使未挂载也不会收录其内容。应用、Codex 登录和个人文件不需要 os save。`os update` 和 `os rollback` 只切换同一布局的系统。私有 UKI 和历史版本可能含明文凭据，必须留在受控设备上。

原 M18 私有系统的迁移辅助程序由 external/m19/prepare.sh 生成。m19-provision 在已核验的 M18 真机私有 RAM 目录中校验公共镜像，按白名单导入系统身份并回读验证，不操作分区。检测到旧恢复目录、系统树或旧版应用目录时，UX 拒绝修改分区根目录权限。已有 M19 用户盘只迁移目录并核对属主和安装记录，禁止重复格式化。恢复 M17/M18 需要从独立备份还原旧布局及数据，再匹配旧 UKI。放弃备份会失去未另存的旧数据。历史部署命令不适用于 M19。

### M19 验收记录

2026-12-30，M18.2 基线 860d866。UX 公开镜像 5aa56eb 构建和打包分别耗时 4.5 s、10.0 s，360342528 字节。QEMU 基础镜像使用已更新的 share 布局，构建和打包分别耗时 4.4 s、9.6 s。测试沿用已初始化的同一块 ext4，原地迁移到 /home/share。KVM 的 Cargo 验收使用未优化的 release 构建及公共缓存，未修改正式安装的优化级别。

UEFI 启动、用户身份与权限、卸载重装 Pinyin、Niri → Terminal → Nu、Venus/Vulkan 窗口读回及无盘维护已通过。Codex CLI 源码安装耗时 3 分 17 秒，TUI、Git、Cargo、项目内读写与拒绝越界写入通过。KVM 请求设备码返回 HTTP 403，WHPX 真实设备码提示通过。未登录或调用模型。os save 的合成 UKI 已解包核验，系统标记存在，用户标记及 Home 子项均不存在。

uv 0.14.0 用时 30.81 s。uv 下载并安装 CPython 3.12.16 用时 27.92 s。Deno 2.9.10 用时 1 分 58 秒。mise 2026.12.21 用时 3 分 14 秒，安装官方 Go 1.27.5。Files 和 Panel 用时 17.11 s、13.98 s。来宾直连 GitHub 拉取 Files 曾失败，改为在 CS64 克隆并转交公共 Git 对象。虚拟机分阶段完成安装、重启和图形验证，未对新建的自动化任务再做一次全量重跑。测试使用了预取的源码、依赖、原生 V8 库和 PyPI 构建依赖，所有下列程序均由来宾内的 share 运行 Cargo 安装。保留上游锁中 Cargo 报告的已撤回版本，mise 构建另有 proc-macro-error2 2.0.1 未来兼容性警告。

已验证交互式 Nushell 和 systemd 用户会话。Go 编译执行输出 Go OK，Python 和 JavaScript 分别输出 Python OK、JavaScript OK，TypeScript 输出 42。未额外保存 UKI 的重启后，用户配置、个人文件、应用和语言工具仍可用。Codex 沙箱可直接运行 go、cargo、uv、deno。

### M19 最终 Cargo 清单

以下为 Zenbook 重启后以 share 运行 `cargo install --list` 的输出，已与虚拟机逐字核对。共 12 个包、13 个命令。两个 Codex 提交均基于 0.137.0，第二次提交只改 bwrap 的挂载命名空间初始化。

~~~text
codex-bwrap v0.137.0 (https://github.com/dsoyet/codex?rev=1fd47be30895ed14af77cc17a4453b5091a54acf#1fd47be3):
    bwrap
codex-cli v0.137.0 (https://github.com/dsoyet/codex?rev=77bbf679053c76b68a5309550a5e1e25f5a94af9#77bbf679):
    codex
deno v2.9.10 (https://github.com/dsoyet/deno?rev=cfe0328b8245873b9b90ea7038a313b5923dac57#cfe0328b):
    deno
files v0.1.0 (https://github.com/dsoyet/files?rev=1532f4ad8da7a79ca85d264feb8ec933aca9c0f1#1532f4ad):
    files
mise v2026.12.21 (https://github.com/dsoyet/mise?rev=06ae35f6bab6d2992cc55ce8121f9fc75afcd597#06ae35f6):
    mise
niri v26.4.0 (https://github.com/dsoyet/niri?rev=52957cfa9698f4509abb5846e9b24e745c97026c#52957cfa):
    niri
nu v0.108.0 (https://github.com/dsoyet/nushell?rev=da141be11b3acaa55b39321e5f9651d02aa2ed6f#da141be1):
    nu
panel v0.1.0 (https://github.com/dsoyet/panel?rev=4c197b8ed4803d8f6636f03e5d495da5577d5227#4c197b8e):
    panel
pinyin v0.1.0 (https://github.com/dsoyet/pinyin?rev=55623b78af915d1627e6c4bc1b4d7173527e8328#55623b78):
    pinyin
player v0.1.0 (https://github.com/dsoyet/player?rev=82e44234f9d8bd83ab65aaefbfe868085b0e4e53#82e44234):
    player
terminal v0.1.0 (https://github.com/dsoyet/terminal?rev=80c8001ea254aee42aa8c7667dae446d1ad63f5f#80c8001e):
    terminal
uv v0.14.0 (https://github.com/dsoyet/uv?rev=5fa93ac02c84eea0a6dd6eb672562b94d79a75a6#5fa93ac0):
    uv
    uvx
~~~

### M19 真机部署

UX5406SA 已按最终授权在核验旧 UUID 和卸载状态后将 p5 格式化一次，未备份旧数据。新 UUID 为 92e40b01-18ca-4196-8edd-6c6514b4a0f3，分区标识不变。构建 SSH 身份在本机直接迁移。私有 UKI 在真机内存生成并校验，ESP 只更新 EFI/Linux 的 Buildroot 文件，保留两个旧版本。部署脚本未写入 NVRAM。重启前 BootOrder 为 0003,0001,0000，首次重启后读到 0003,0001,0000,0004,0005,0006，尾部增加了光驱、可移动设备、网络通用项。第二次重启读数未变，BootCurrent 和默认项仍为 0003 Buildroot。

M19 私有 UKI 已独立启动，p5 直挂成功，share 的 Home 为 1000:1000、0700。已确认内屏 eDP-1 2880×1800 @ 120 Hz、内置键盘与触控板枚举、Xe、Wi-Fi、SSH 和 os status。真机由 share 直接执行正式安装清单，使用经校验的公开 Git 对象、crate、V8 和构建依赖缓存。Cargo release 取 opt-level=1、64 个代码生成单元、关闭 LTO、去除调试信息和符号。临时解包工具只在 RAM 中使用。

2026-12-30 16:48:05 至 17:27:21（北京时间），真机安装清单耗时 **39 分 16 秒**，含 CPython 和 Go 的下载及安装，不含预热和传输。各项为 Cargo 输出的实际耗时。

| 应用 | 耗时 | 应用 | 耗时 |
| --- | ---: | --- | ---: |
| Pinyin | 6.10 s | Terminal | 26.08 s |
| Player | 18.84 s | Files | 59.16 s |
| Panel | 36.82 s | Nushell | 1 min 22 s |
| Niri | 1 min 06 s | codex-bwrap | 2.47 s |
| Codex CLI | 9 min 40 s | uv | 2 min 45 s |
| Deno | 7 min 14 s | mise | 12 min 52 s |

Go 1.27.5 由 mise 安装，GOROOT 为 ~/.local/share/mise/installs/go/1.27.5，GOPATH 为 ~/go。uv 的 --default 选项在此版本仍有实验性提示。验证了真实交互式 Nu、Go 编译与运行、Python、JS、TS、Codex 沙箱访问 Git 和各语言工具。未运行 os save，直接重启后 Niri 自动拉起桌面，Terminal 获得焦点，Terminal 和 Panel 加载 Intel Vulkan，Pinyin 和 Files 运行。用户测试文件以及 Niri、Nu 配置摘要保持不变，系统无失败单元。真机仅检查输入设备枚举，未手工逐键、逐手势检查。未重复真机整套系统更新回滚测试，真实 Codex 登录和模型调用留给用户。

## M18（历史记录）

在 CS64 上按顺序执行，使用 7945HX 现有 br-m51 和 SSH 配置。默认 QEMU，UX5406SA 构建和打包都加 PROFILE=ux。构建从通过哈希校验的 ux17/images 开始，使用 m18/ 独立输出并串行切换 Profile。先完成一个 Profile 的打包和测试，再构建另一个。只为缺少 EFI、initramfs 和 VFAT 的 QEMU 内核复制 M8 对象树并增量构建。Zenbook 沿用 M17 的内核、微码、模块和固件。

~~~sh
task m18:build
task m18:package
task m18:test
task m18:run
~~~

- 输出为 dist/m18/{qemu,ux}/ 下的 buildroot.efi、data.ext4.zst、SHA256SUMS、audit.json 和 files.txt。清单区分根树和 /data。数据盘是首次安装种子，禁止写到真实分区设备。归档使用 M10 PE 布局，最后一个节为微码（UX）及 Zstandard newc。操作使用未签名镜像，SHA-256 检查完整性，来源信任依赖受限 SSH 与人工确认。
- 测试使用已有 WINQ native-min 和 EDK II，在 Windows 上强制 WHPX，使用独立的 ESP、变量文件和数据盘。公开 QEMU Profile 只用于本地验收，串口提供管理员 Shell。run 复用 run/ 内的首次启动副本，重新打包不会覆盖旧测试数据。test 创建单独目录，构造合成新版，五次冷启动验证保存、桌面、更新、回滚及恢复。日志和测试盘不提交。
- GCC、binutils、glibc 开发文件、pkgconf、rustc、Cargo 和 rust-std 来自原 SDK、M51 sysroot、M8 ALSA SDK 及 M3 Rust。保留 rustc 自身的 LLVM 动态库。普通应用在 /data/desktop/cargo/bin，源码工作区和缓存为 /data/desktop/src、/data/desktop/cache。支持 cargo install --locked --path ./project 和 cargo install --locked --git URL --rev COMMIT。首次迁移直接复制应用，未伪造 Cargo 记录。Files、Terminal、Panel 使用原缓存和应用路径补丁增量构建。其余复用已验收产物。应用资源和首次安装的二进制需自行一并管理。Niri 缺失时保留本地 Shell，Nu 缺失时回退 sh。
- M18 已移除 Chromium、资源、快捷键、Files 启动路径、Mozilla NSS、NSPR 和 pciutils 运行文件及开发接口。保留 glibc NSS、Files Portal、播放器需要的 libva、共享字体和硬件图形库。FFmpeg 已链接进播放器。没有浏览器替代品。

### M18.2 Zed 与 Codex ACP

desktop 登录入口保留 `/usr/bin/desktop-shell`，缺少数据盘或 Nu 时回退到 `/bin/sh`。Niri 从 `/etc/desktop.env` 继承 `SHELL=/data/desktop/cargo/bin/nu`。Zed 按可执行文件名识别 Shell，已有配置中的 `terminal.shell.program` 也应使用该 Nu 路径。修改会话环境后需重新启动桌面会话。项目入口为 `/home/desktop/buildroot`。

固定的原生 Codex ACP 0.16.0 未直接提供 Device Code 选项。首次安装的数据盘包含匹配 Codex Core 的原生 CLI 0.137.0，位于 `/data/desktop/cargo/bin/codex`。已有数据盘需独立安装此文件，`os update` 不更新应用。Zed 继续使用自定义 Agent 和随 ACP 部署的 Bubblewrap，无需 Registry 下载、Node.js、npm 或本机浏览器。

1. 确认账号和工作区允许[设备码认证](https://learn.chatgpt.com/docs/auth#login-on-headless-devices)。在 Zenbook 上以 desktop 用户打开 Zed Terminal，运行 `codex login --device-auth`。
2. 在 CS64 或手机上打开命令显示的官方验证网址，输入本次设备码。不要转发设备码。等待终端确认登录成功。
3. 在 Zed 打开项目，按 Ctrl+Alt+C 新建 Codex ACP 会话。CLI 与 ACP 使用相同的用户目录和认证存储，保持默认的 `~/.codex` 或一致的 `CODEX_HOME`，无需复制凭据。
4. 若需跨重启保留登录状态，退出 Zed 等写入程序后执行 `os save`。当前和上一版设备私有 UKI 均未加密，可能包含认证凭据。退出账号后也要注意旧镜像的保管。

Zenbook 实测全局和项目环境捕获、Zed Terminal 中的 Nu 与 Cargo、Ctrl+Alt+C、ACP 协议 v1 初始化及未登录认证界面。隔离目录中已收到设备码提示，未进行真实账号登录或模型调用。通过隔离挂载隐藏 /data 验证维护回退。

### 保存和更新

在维护环境或以 desktop 用户执行 os save，普通用户按提示切换到 tty2 确认。先保存并关闭正在写入根树的程序。归档跳过临时目录、外部挂载、Unix 套接字和数据盘。无法取得一致状态时停止。此检查不能提供应用事务快照。无定时或关机保存。新镜像不会自动重启。挂载的 ESP、意外设备、未启动的新版本及冲突都会阻止误写。保留上一版，os rollback 会同时回退其中的配置和用户文件，/data 不变。断电时 FAT 不提供事务保证，遇到 .buildroot-new 先用 Live 核对三份文件，禁止盲目覆盖。

**私有 UKI 和上一版可能含明文密钥及用户数据。不得推送、上传到构建机或放入公共产物。** 仅在已注册的 M17 节点用 uv run --no-project python external/m18/os-gateway.py --install 增加 M18 受限命令。desktop 在含 M18 代码的项目根使用 os build、status、logs、cancel、resume、export。os update 从该项目的 HEAD 下载通用 UKI，验证后在本机按原始基线摘要合并，冲突则停止。管理员可用 os update FILE REV SHA256 指定已核验的通用镜像。不要把旧 M17 的逐文件部署任务用于 M18。

### 首次真机迁移

仅主控获确认后在指定 UX5406SA 的 NixOS Live 执行。先对照第 8、12 节核对分区、凭据权限、旧镜像和固件。将公开 UX 输出、external/m10/probe.sh、external/m18/{migrate,live}.sh 放在 Live 的 /tmp/m18.XXXXXX 私有内存目录。bash live.sh check 只在内存中试生成，bash live.sh deploy 需全新的同类目录和单独授权。迁移操作针对已核验的旧镜像对，不能作为通用安装器。p5 仅新增 /desktop 和根用户独占的 /.m18-recovery，保留原系统及用户文件。原浏览器资料和旧回滚仓仍留在原树。仅迁移工作副本中的 Zed 路径和用户 Shell。首次启动暂时屏蔽 Niri，确认远程维护后在 RAM 中移除 /etc/systemd/system/niri.service 到 /dev/null 的链接并 os save，之后启动桌面。部署时按 M18.1 设置永久默认启动项。若失败，停止重启，用 Live 核对 p5 恢复目录中的 M17 EFI 和原系统树。禁止照抄历史启动项编号。

### M18.1 永久 UEFI 启动项

首次部署在核验 UKI 后设置永久启动顺序。仅需修复默认启动项时，在 UX5406SA 的 NixOS Live 中以 root 从包含 `live.sh` 和 `probe.sh` 的可信目录执行下列命令。两个文件分别取自 `external/m18` 和 `external/m10`。ESP 和 p5 须未挂载。

~~~sh
bash live.sh boot-order
~~~

该模式只管理 NVRAM，无需镜像包，不运行迁移或重启。脚本核对硬件、分区和 ESP 上的文件，按 GPT PARTUUID 及完整路径 `\EFI\Linux\buildroot.efi` 识别已有项，必要时启用，仅在缺失时创建。将其移到 BootOrder 首位，保留其他启动项及其相对顺序，清除 BootNext 并回读验证。重复执行不会再创建启动项。更新、保存、回滚和同路径镜像恢复无需重新注册。若固件丢失启动项，先核对或恢复文件，再运行上述命令。历史记录中的编号和 BootNext 操作不用于日常启动。

2026-12-30 真机验收复用 Boot0003，BootOrder 从 `0001,0000` 调整为 `0003,0001,0000`。再次执行结果不变。未设置 BootNext，重启一次自动进入 Buildroot，BootCurrent 为 0003，永久顺序保持。全部四个原始启动项内容未变，包括不在 BootOrder 中的 Boot0002。Secure Boot 状态未变。

### M18 验收记录

2026-12-30，发布镜像源码为 4e3c12c。两种 Profile 的增量构建和封装在 7945HX 分别用时 4 秒和 9 秒，不含首次缓存准备、传输和应用增量编译。Files、Terminal、Panel 首次增量分别约 36、18、29 秒。未重编 Chromium、Zed、GCC 或 Mesa。M17 的内核、17 个固件文件和设备模块仅在 UX 上沿用。此次未测量真机内核启动至登录的精确时间。

| 项目 | QEMU | UX5406SA |
| --- | ---: | ---: |
| 公开 UKI 字节 | 342328832 | 358156288 |
| 根树和应用清单条目 | 5468 | 5659 |
| 用户态 ELF | 275 | 277 |
| 空闲 MemTotal − MemAvailable，KiB | 1148352 | 2096908 |

WHPX 4 vCPU、16 GiB，无数据盘进入维护环境时取内存样本。真机在带 Niri 和 Zed 的桌面取样。上述内存包含系统及内存根。清单以公开树为准，不导出私有配置。包版本由已固定的旧清单和新增工具链元数据合并，虚拟包保留原标记。

- T01–T04 通过。EDK II 直接启动，PID 1 为 systemd，RAM 根可写。无数据盘时有维护 Shell、DHCP、DNS 和 SSH。外部 ext4 只挂载一次，标记重启后可读。
- T05–T08 通过。desktop 完成离线 Cargo 安装、运行和卸载，Rust 调用原生 C++ 并链接 Wayland 和 Vulkan。Niri 窗口列表确认 Terminal，进程来自数据盘，Nu、Zed 正常启动。Terminal 的 winit/wgpu 进程加载 Virtio Vulkan。
- T09–T14 通过本阶段必要检查。公开镜像的文件、ELF 依赖、动态库引用、ICD、固件、权限及凭据检查通过。仅保留原 D-Bus helper 特权。保存后检查增改删、SSH 公钥、machine-id、合成 Wi-Fi 和用户数据；合成新版在本地合并，拒绝在新版启动前保存，回滚后重新启动并确认应用及数据盘标记保留。未做写盘断电、全量动态调用或并发数据库压力测试。最终 task m18:test 用时 133.9 秒，五次从启动虚拟机至维护 Shell 分别为 9.2、9.1、9.5、8.8、9.1 秒。
- Zenbook 首次迁移的私有 UKI 为 358627840 字节。原 Buildroot 启动项已不存在，获授权后以 create-only 创建 Boot0003，两次使用 BootNext，BootOrder 保持 0001,0000，Secure Boot 未变。真机从保存后的 UKI 重启，身份吻合，确认 Xe、eDP 连接、键盘和触控板枚举、Wi-Fi、SSH、Cargo、rustc、数据盘桌面与 Intel ANV。os status 通过受限 SSH 查询成功。ALSA 已完成双声道播放，未确认实际听感。用户确认桌面和最终关机，无失败单元。未人工逐键、逐手势测试，未在真机执行完整远程更新或回滚。
- 第一次维护 Shell 退出等待约 90 秒。后续源码将终止信号改为 SIGHUP，真机通过 /run 临时覆盖验证退出成功。已保存的 4e3c12c 尚未包含该修正，下次维护发布生效。固件启动项编号属于本次现场，不能假定永远不变。迁移保留原仓库工作副本，使用新远程构建流程前需切换到含 M18 的已提交版本。


## 历史状态

- [M14–M17 Zenbook S 14](#m14m17-zenbook-s-14) 已在线部署。支持原生播放器、状态栏与设置、睡眠管理和从笔记本发起的增量更新。固件菜单仍可选择 Buildroot 0001，永久顺序保持 0003,0000。
- [M11–M13 Zenbook S 14](#m11m13-zenbook-s-14) 保留 Chromium 硬解、电源控制和原生终端的已验收基线与恢复归档。
- [M10 Zenbook S 14](#m10-zenbook-s-14) 保留原 Profile、UKI 和对应恢复归档。

- M6–M8 核心验收通过。运行集成镜像用 `task m8:run`，默认 `task run` 仍指向稳定的 M5.2。

- M5.2 默认使用 Core V2.7 单窗口 Win32 Vulkan 后端。原生 Wayland Chromium 的 WebGPU 动态 Canvas、硬件 WebGL2、计算读回与宿主窗口实际呈现已通过。使用 `task run` 或 `task m52:run`。
- M0–M2.2：最小系统与 Niri 会话已通过验收。
- M2.3：已修复 Linux Venus 默认 DMA-BUF 呈现和窗口销毁死锁，未使用 wl_shm 回退；Win32 PBO 路径仍包含一次 GPU 拷贝。
- Windows Guest：已恢复 SSH，Venera 原始 QEMU 卡死已解除；中间构建通过 D3D11/12、Vulkan 绘制及读回。最终构建冷启动和关机通过，但桌面黑屏、重启异常仍未解决，RDP 仅验证协议协商。
- M3 使用 Zed 1.33.0，GPUI 仅启用 Wayland 和 Vulkan。移除通话、屏幕共享、音频和协作面板，默认关闭 AI、遥测、更新和扩展自动安装。

- M4 无账号回归已通过。ChatGPT 认证、真实模型响应、Agent 文件修改与构建测试、认证持久化待用户手动验证。

## 构建与验收

### M14–M17 Zenbook S 14

#### 日常使用

- 在文件管理器打开 MP4、MKV 或 WebM，或执行 `player FILE`。Space 暂停或继续，左右跳转 5 秒，上下调节 5% 音量，M 静音，F 切换全屏，Q 或 Esc 退出。
- 点击状态栏工作区编号切换工作区，点击其余区域或按 Super+S 打开设置。F1 扫描无线网络，F2 选择已连接配置，支持开放网络及 WPA-PSK。可忘记由设置程序加入的网络。初始管理网络保留在设备上。新增网络配置仅存于 root 可读的 `/var/lib/panel/networks.conf`。
- F3 静音，F4 切换电源模式，F5/F6 音量，F7/F8 亮度。显示设置读取 Niri 公布的分辨率与刷新率。F9 切换模式，F10 切换缩放，K 确认，12 秒后未确认或关闭设置会恢复。显示调整仅作用于当前会话。
- `power suspend` 通过 logind 进入 s2idle，唤醒后重新应用供电策略。Niri 默认空闲 300 秒关屏，输入恢复。重要任务使用 `power inhibit COMMAND [ARG...]`，播放器和维护命令自动申请抑制。远端构建提交后独立运行。
- 电源键、合盖及自动挂起默认关闭。按需在 `/etc/systemd/logind.conf.d/90-local.conf` 的 `[Login]` 下分别配置 `HandlePowerKey`、`HandleLidSwitch`、`HandleLidSwitchExternalPower`、`HandleLidSwitchDocked`、`IdleAction` 和 `IdleActionSec`。需要挂起时对相应动作使用 `suspend`，关闭用 `ignore`。现场确认唤醒条件再重载 logind。未启用休眠到磁盘。

#### 笔记本开发与更新

以 `desktop` 用户在 Zed 打开 `/home/desktop/buildroot`。Ctrl+Alt+C 进入 Codex ACP 认证界面。Super+Enter 打开 Terminal，在 Nushell 进入项目根目录。默认 Git 远端 `ux-builder:os.git` 是 7945HX 上的专用仓库。发布开发分支可用 `git push -u origin HEAD`，不会自动推送到 GitHub。

1. `git pull --ff-only` 后创建分支，编辑、检查并提交。工作树干净时运行 `os build`。它将当前提交推到专用引用并提交后台增量构建。只同步源码时用 `os sync`。
2. `os status` 查询，`os logs` 跟踪日志。断开 SSH 或结束日志查看不影响构建。用 `os cancel` 停止，回到相同提交用 `os resume` 复用已有输出。
3. 构建完成后执行 `os export`，核对提交、SHA-256 及变更文件。按最后一行的三个参数执行 `os update dist/ux/<提交>.ux <提交> <SHA-256>`。本地普通用户须在 60 秒内按 Ctrl+Alt+F2，核对控制台信息后输入 `YES`，Ctrl+Alt+F1 返回。管理员也可在设备上直接执行同一命令。用 `os version` 查看客户端版本，按更新提示重新打开应用或重启受影响服务。
4. `os rollback` 按上一份清单恢复。操作显式发起，不自动重启。管理员仅在确需重新启动验证时用 `os boot-next` 检查并设置已有 Boot0001。未完成更新留下 `/var/lib/ux/pending`，此时保留现场，核对当前和目标清单及对象后再恢复。不要直接删除标记、单独切换 UKI 或反复重启。

本地更新器以既有 UX5406SA、Linux 6.18.7 和已登记路径为边界。它核对机型、磁盘、PARTUUID、挂载、空间、运行服务、清单与权限，系统文件逐个同目录换名。受管文件、模块、UKI 和清单按 SHA-256 保留于 p5 的 `/var/lib/ux`，更新与回滚共用锁。只有 UKI 内嵌内容改变才允许写 p1 的 Buildroot 文件。对应系统与模块须在同一发布包内。普通用户的工作目录、设备凭据、无线配置和浏览器资料均不在清单内。

7945HX 的受限 SSH 命令只开放专用 Git 和构建操作。作业在 br-m51 内以 `brhello` 运行，复用 SDK、源码与缓存，独占 `os/` 输出。日常增量覆盖 `external/m12` 至 `external/m17` 的现有系统文件，保留 M14 文件管理器与 M16 电源工具的叠加关系。新系统路径、内核版本和其他基础组件改动需要重新集成。准备同版内核配套发布时，构建侧可用 `external/m17/bundle.py TREE IMAGES REV PREVIOUS_MANIFEST` 将匹配的文件树、模块和已生成的 UKI 与基准清单一起核对并导出差异包。日常增量流程不编译 Chromium、内核或生成 UKI。

#### CS64 集成入口

保留 7945HX 的 `br-m51`、`m10`、`ux` 及对应 SDK 和 CS64 的 `dist/m10`、`dist/ux`。新产物与部署回执位于 `dist/ux17`。控制端使用已有的 uv、Task、SSH 和 FFmpeg。

| 任务 | 用途 |
| --- | --- |
| `task m14:build`、`task m15:build`、`task m16:build`、`task m17:build` | 以普通用户分别编译至 7945HX 的独立目录。 |
| `task ux:build`、`task ux:package` | 前者构建四阶段并打包，后者仅用匹配的阶段产物打包。校验 M11–M13 基线、文件元数据和依赖后导出。 |
| `task ux:update` | 要求当前提交与归档对应。检查原恢复产物，在线核对已有文件并替换变更项，登记恢复清单。ESP 只读。 |
| `task ux:provision` | 部署后为笔记本登记独立设备密钥、固定主机公钥和受限构建命令，同步 main 至专用仓库。仅在项目不存在时克隆，已有项目自行快进。 |
| `task m14:test`、`task m15:test` | 自制短片与桌面设置实机验收。运行前保存工作，期间请勿操作桌面。 |
| `task m16:test` | **实际挂起一次**。接电、开盖、保留 Zed，确认无人使用、RTC 无其他闹钟。设置 25 秒 RTC 闹钟并检查唤醒前后的状态。每次开机最多提交一次。 |
| `task m17:test` | 核对原生开发工作区与 ACP 截图，在专用分支构建版本标记，以管理员身份在设备上安装并回滚，仅在已登记的集成基线上运行。 |
| `task ux:test` | 顺序执行四项验收，包含实际挂起、更新和回滚。仅在满足全部前提时使用，已独立完成的验收无需重复运行。 |
| `task ux:live-update` | 仅在 NixOS Live 恢复时使用。核对既有 UKI 和启动项，保留设备数据并恢复系统树，使用 BootNext。恢复后核对部署回执及本地清单。 |

#### 2026-12-30 集成记录

UX5406SA 的发布提交为 `68ea762`。在 7945HX 复用 M11–M13 基线与既有工具链，首次阶段构建约为 M14 71 秒、M15 39 秒、M16 1 秒、M17 1 秒。随后统一增量构建四阶段分别为 4.7、0.6、0.7、0.8 秒，最后一次打包与审计 7.2 秒。耗时不含控制端归档下载。未重编 Chromium、Zed、内核和 Mesa。

| 指标（字节） | M11–M13 | M14–M17 | 增量 |
| --- | ---: | ---: | ---: |
| 根树（du -sb，逻辑大小） | 1,595,033,153 | 1,619,754,003 | 24,720,850 |
| root.tar.zst | 548,907,353 | 559,007,485 | 10,100,132 |
| UKI | 7,378,432 | 7,378,432 | 0 |

播放器参考 [Gallery 24e78ef](https://github.com/dsoyet/gallery/tree/24e78ef75ccd7a1817b3ef730282e554d9c1dd3c) 的时间戳、音频时钟和帧生命周期处理。精简 FFmpeg 9.0.3 静态链接，关闭网络、编码器、过滤器和命令行工具。沿用 winit 0.30.13、wgpu 30.0.2、Intel iHD、ALSA，借助 ash 和 wgpu-hal 导入 DRM PRIME。VA 完成同步后检查各平面的格式、偏移、步幅、modifier 和 Vulkan 导入能力，释放 GPU 所有权后才归还解码帧。着色器处理色彩矩阵及范围。

| 自制短片 | 尺寸与像素格式 | 选中帧数 | Xe 媒体引擎周期增量 |
| --- | --- | ---: | ---: |
| H.264 MP4 | 1920×1080 NV12 | 216 | 4,038,865 |
| HEVC MKV | 1920×1080 P010 | 144 | 2,762,024 |
| VP9 WebM | 1280×720 NV12 | 144 | 1,159,018 |
| AV1 WebM | 3840×2160 NV12 | 144 | 8,862,143 |

四个样本均使用 modifier `0x100000000000009`，直接导入两平面、应用层 `gpu_copy=false`，未走 CPU 像素回读。驱动内部复制未测。Vulkan 画面变化、ALSA 输出、文件管理器打开、暂停、双向跳转、音量、静音、全屏、退出和播放抑制均通过。4K AV1 连播 6 秒，四段均未记录丢帧。

状态栏直接使用 Wayland 客户端与 wlr Layer Shell，预留 34 个逻辑像素，结合 Niri 事件、ALSA 通知、文件变化及分钟刷新。设置沿用 egui/eframe 0.38.1 和 Vulkan。复用现有字体和 wpa_supplicant 2.12，启用受限控制接口。已核对普通用户、活动工作区与窗口、电池、Wi-Fi、音量、策略和设备时间。设置实测亮度、音量、静音、三种策略、扫描和选择当前已连接网络，内屏 2880×1800 在 120 与 60.001 Hz 间切换，缩放从 2 预览到 2.25 后超时恢复。未断开唯一的管理网络去测试新凭据。

空闲熄屏、恢复和睡眠抑制通过。一次 RTC 定时 s2idle 有内核进入和退出记录，成功计数增加 1，失败计数为 0，29.4 秒后 SSH 可用。核对了内屏、键盘和触控板设备、NVMe、Wi-Fi、SOF 播放及原有 Niri、Zed、Terminal、Nushell、Chromium 窗口和文件。跨睡眠 SSH 管道被重置，重接同一个测试浏览器和 GPU 进程后，Intel Xe WebGPU 像素读回、沙箱及 H.264 VA-API 解码通过。验收入口已改为主动断开并重接私有管道，单独验证了两次 SSH 连接间的页面保持，未重复挂起。内核仍报告 intel-hid 按钮能力查询警告，硬件驻留计数为 0，未验证深度节能。

笔记本普通用户已用 Terminal 和 Zed 打开工程，确认 ACP 认证入口，未登录账号。Git clone、pull、commit、push 及通过 SSH 提交构建、断开后查询、下载、版本和哈希核对通过。最终版本标记 `5a0a843` 在 7945HX 构建用时 1 秒。更新仅替换 `/usr/bin/os`，实测生效、回滚和用户文件保持，验收后恢复原有回滚目标 `8d9ea35`。此次由 SSH 管理员在笔记本执行安装与回滚，本地 tty2 确认、不同 UKI 切换、构建取消恢复和故障演练未实测。

根树审计覆盖 245 个 ELF 和 17 个固件文件，禁用依赖检查通过。新增工具复用 libsystemd、libwayland-client、libcrypto 和现有命令。唯一特权文件仍为 D-Bus helper（root:101，4750），BusyBox 为 0755。未写 EFI、重启或变更固件设置。验收材料保留在控制端的 `dist/ux/m14`、`dist/ux/m15`、`dist/ux/m16` 和 `dist/ux17`，不进入仓库。

### M11–M13 Zenbook S 14

本节的集成命令和实测数据对应历史版本 `69e288d`。当前分支的 `ux:*` 任务见上节。

在 M10 实机上使用新的 UX5406SA Profile。控制端沿用 M10 的 SSH 主机公钥文件、uv、Task 与 FFmpeg。7945HX 的 br-m51 构建环境须保留 M10、M8、M7、Rust 与 SDK 工作目录。三个增量阶段分别写入 brhello 下的 m11、m12、m13，集成目录为 ux。

| 任务 | 用途 |
| --- | --- |
| `task m11:build`、`task m12:build`、`task m13:build` | 分别生成媒体、电源、终端与文件管理器覆盖树。 |
| `task ux:build` | 顺序执行三个构建并打包。若三者已完成，可单独运行 `task ux:package`。校验 M10 基线，合并文件及快捷键，审计后导出至 `dist/ux/`。 |
| `task ux:update` | 在线更新运行 M10 的指定机器。需保留 CS64 上完整的 `dist/m10`。校验机型、磁盘、挂载、UKI 和文件哈希，只替换清单中的系统文件，遇到本地修改停止。ESP 只读，不修改启动变量，不自动重启。 |
| `task ux:live-update` | 从 NixOS Live 复用 M10 更新器，前提与 `task m10:update` 相同。 |
| `task ux:test` | 在更新后进入 Niri 的机器运行一次集成验收。先关闭其他 Chromium，保留 Zed，期间请勿操作桌面。检查 M10 系统和沙箱、WebGPU、ACP 协议及认证界面、三项新功能。认证截图在 `dist/ux/auth.png`，需目视确认。 |
| `task m11:test`、`task m12:test`、`task m13:test` | 独立执行短视频、策略和亮度、终端交互验收。仅测试时临时加载 uinput 模块，结束时卸载。 |

在线更新按文件替换，无整树原子切换。使用 `dist/ux/changes.json` 核对本次增量，`deployed.json` 记录上次成功的在线更新。首次切换到新 Profile 前确认当前编辑已保存并核对 Buildroot 的 BootNext。只在已有启动项匹配时重启一次。保留 CS64 和 7945HX 的 M10 根归档及同版 UKI。若启动失败，用 Live 按 SPEC.md 第 8 节的设备约束核对分区，从清单中确认并移除仅由增量新增且未被用户改动的文件，再用 `task m10:update` 恢复原文件。不要清空用户目录或覆盖设备配置。

#### Chromium 硬件解码

Chromium 159.0.8154.112 复用 M10 的 Wayland、ANGLE、Dawn 与沙箱配置。私有构建启用 proprietary_codecs 和 Chrome FFmpeg 配置，关闭 OpenH264 编码及 HLS demuxer。Xe 8086:64a0 使用 libva 2.24.1 的 DRM 后端、Intel GmmLib 22.10.2、iHD 26.4.3。驱动关闭 X11、非自由内核和 VDEnc，显式启用 Lunar Lake，未添加媒体服务。浏览器保留上游软件回退能力。VA-API 及 CDP 均列出 HEVC Main/Main10，未播放 HEVC 样本。

#### 电源

- `power status` 显示 AC0、BAT0、估计时间、实际 CPU 策略、亮度和合盖状态。按当前能量与瞬时功率估计，零功率或未充放电时显示 unavailable。
- 管理员使用 `power performance`、`power balanced`、`power powersave` 切换当前电源策略。可加 `ac` 或 `battery` 配置指定电源，如 `power balanced ac`。配置存入 `/var/lib/power`，开机和插拔时由短时服务应用。AC 默认 balanced，电池默认 powersave。
- 三种策略对应 intel_pstate 的 governor / EPP 组合 `performance / performance`、`powersave / balance_performance`、`powersave / power`。普通用户可在 Niri 内用 `power brightness 50` 或亮度键调光。百分比范围 1–100，状态保存在 `$XDG_STATE_HOME/power/brightness`，默认位于 `~/.local/state`。
- 电池供电时定时器每两分钟检查一次，电量不高于 15% 时记录警告并播放一次提示音。logind 保留按键与盖子检测，关闭自动挂起和关机动作。未开放 `power suspend`。

#### Terminal

- Super+Enter 新建窗口。Alt+E 打开文件管理器，Ctrl+T 在当前目录启动独立终端。也可运行 `terminal [DIRECTORY]`，省略目录时进入用户主目录。Zed 内置终端仍可用。
- Ctrl+Space 切换拼音，拖动选择，Ctrl+Shift+C/V 复制粘贴，Shift+PageUp/PageDown 回溯，Shift+End 返回底部。Ctrl+=、Ctrl+-、Ctrl+0 调整或恢复字号。
- `$XDG_CONFIG_HOME/terminal/config.json` 默认为 `~/.config/terminal/config.json`，可写 `{"font_size":16,"scrollback":10000}`。每个窗口独立启动 Nushell，Niri 负责窗口布局。
- alacritty_terminal 0.26 负责 VT 和 Linux PTY，winit 0.30.13 仅用 Wayland，wgpu 30.0.2 仅用 Vulkan。ab_glyph 复用 DejaVu Sans Mono 和 Noto Sans SC，按需上传字形并更新变化的行，smithay-clipboard 提供 Wayland 剪贴板。


#### 2026-12-29 集成记录

7945HX 并行增量构建，M11 从复制缓存到完成约 37 分钟，其中 Chromium 34 分 2 秒、iHD 9 分 20 秒。M12 编译 0.55 秒，M13 首编依赖 49 秒、应用增量 14 秒。打包与审计 8.5 秒。未重编内核、Mesa、Zed 和 SDK。未测缓存命中率。

| 指标（字节） | M10 | M11–M13 | 增量 |
| --- | ---: | ---: | ---: |
| root.tar.zst | 542,003,778 | 548,907,353 | 6,903,575 |
| 根树（du -sb，逻辑大小） | 1,576,590,223 | 1,595,033,153 | 18,442,930 |
| UKI | 7,378,432 | 7,378,432 | 0 |

新归档 SHA-256 为 `e0e39f6ff26d883075161a1865cafd61b64093ef6fd4269580c17f096de7ff7e`。校验安装的 15 个文件和 2 个链接，p1 只读，未写启动变量。BootNext 重启一次后 BootCurrent 为 0001，Wi-Fi、SSH、Niri、音频和 Zed 恢复，systemd 无失败单元。验收后桌面空闲快照 MemTotal 32,352,680 KiB，MemAvailable 30,618,316 KiB。静态检查 240 个用户态 ELF 和 17 个固件文件，BusyBox 为 root:root 0755，仅原 D-Bus helper 有特殊权限。禁用依赖未见落地或加载，保留 M10 已记录的软件 ICD 名称字符串。

使用 FFmpeg 生成 4 秒、24 fps 运动色块和双声道音频，短时采样如下。三者 CDP 均报告 `VaapiVideoDecoder`、平台解码和 0 丢帧。两次截图颜色变化，音频解码字节增长，Chromium 打开 pcmC0D2p 且四个功放均 active。

| 视频与音频 | 采样呈现帧 | Xe drm-cycles-vcs 增量 | 新 DMA-BUF |
| --- | ---: | ---: | ---: |
| 1080p H.264 High / AAC | 45 | 3,483,662 | 21 |
| 1080p VP9 Profile 0 / Opus | 44 | 1,807,298 | 21 |
| 2160p AV1 Main / Opus | 46 | 3,664,509 | 23 |

GPU 进程加载 iHD、libva-drm、GmmLib 和 Gallium。三个帧池均报告 No ImageProcessor needed，符合 VA-API 解码输出经 DMA-BUF 供 GPU 合成的路径。未逐级跟踪驱动内部拷贝。WebGL2 与 WebGPU 动态 Canvas 在缩放至 480 像素宽的 Niri 截图中中心分别从 212.5 移至 297.5、282 移至 218.5。Intel 非回退适配器、seccomp、NoNewPrivs 及 renderer 命名空间通过。Zed 显示 Codex ACP 的密钥和 ChatGPT 登录选项，独立协议检查返回 -32000，未登录账号。

真机 AC 在线，BAT0 为 100%、67.38 Wh、未充电。8 个策略三模式回读通过，重载已保存策略后恢复 balanced。普通用户亮度 400 → 380 → 400，恢复 380 后回到 400。logind 监视电源键及盖子且动作均为 ignore。临时 uinput 触发终端快捷键，终端以普通用户启动 Nu，使用 Wayland/ANV 并持有 Intel 渲染节点。拼音候选、提交和剪贴板经管道得到 `你好 M13CLIP M13CLIP`。彩色滚动回溯、交互列表、PTY 90×39 → 78×35 → 101×35、文件管理器目录、多窗口和退出回收通过。测试模块已卸载。

本次集成入口在 Zed 窗口定位处中断，修复隔离配置及精简系统的验收脚本后分项完成，未重跑整套。M10 缺少 PCM 子流 procfs 状态，改用设备描述符与 SoundWire 功放状态。屏幕及扬声器的现场观感、实际拔插和低电触发未验证。

### M10 Zenbook S 14

仅适用于 UX5406SA、Core Ultra 7 258V、Samsung MZVL21T0HCLR-00B00（S676NL0W386565）。仅写已有 ext4 p5 和 ESP p1 的 Buildroot 文件，分区标识见 [SPEC.md](SPEC.md#8-当前执行边界与-m10)。不格式化、不安装启动管理器。Windows 端从项目根运行，依赖同级 bestnix 的 `hosts/operator.pub`、SSH、uv、Task 和 FFmpeg。

| 入口 | 运行环境和结果 |
| --- | --- |
| `task m10:probe` | 目标启动 NixOS Minimal Live，连好 WPA-PSK 网络，已授权 operator 密钥。核对机型、磁盘、未挂载的 PARTUUID、文件系统、SetupMode=1、SecureBoot=0。将设备报告、指定固件与匹配 CPU 的微码缓存到 `dist/m10`。 |
| `task m10:build` | 7945HX 上的 `/var/lib/machines/br-m51/storage/brhello` 需保留 M8 镜像、审计、SDK、内核源码包和 Chromium 输出。以 brhello 构建，宿主只读挂载 M8 并保留元数据，生成独立 `m10/images`。 |
| `task m10:export` | 取回 `root.tar.zst`、`buildroot.efi`、内核配置和审计，校验 SHA-256。 |
| `task m10:install` | 仅首次从 Live 执行。p5 除 boot 和 lost+found 外须为空。解包到内存，rsync 保留 UID、GID、权限、链接、ACL 和扩展属性，再按校验和比对。最后设置 BootNext，**不自动重启**。 |
| `task m10:update` | 同样从 Live 更新现有安装。保护 home、root、var、machine-id、主机密钥、公钥和无线配置，不清除未列出的旧文件。仅 UKI 留上一版，根文件树无整盘回滚。 |
| `task m10:test` | 在 Buildroot 启动并进入 Niri 后执行。保持前台可见，先关闭其他 Chromium。校验安装时记录的 SSH 主机公钥，检查系统、播放、ACP、HTTPS、CDP、进程权限、GPU 读回与 Niri 连续截图。输出在 `dist/m10`，不登录账号、不重启。 |

Live 地址为 `root@192.168.50.120`。安装器从本机活动连接提取 SSID 和 PSK，在设备上生成 root 独占的 `/etc/wpa_supplicant.conf` 和 Ed25519 主机密钥，不将其传回 CS64。正式系统锁定 root 口令，仅支持 operator 公钥 SSH，禁用转发。管理 shell 为 BusyBox sh，桌面用户使用 Nu。wpa_supplicant 2.12 仅用 nl80211、libnl 3.12.0 和已有 OpenSSL，networkd 按 MAC 请求 DHCP，resolved 处理 DNS，OpenSSH 10.6p2 复用已有构建。

启动前用 Live 的 `efibootmgr -v` 核对 Buildroot 路径、BootNext 和原 BootOrder，再运行 `systemctl reboot`。本机启动项为 0001，原顺序为 0003,0000。BootNext 一次有效，未改默认项时可从固件菜单选择 Buildroot。若启动或 SSH 失败，停止重启，从 Live 核对磁盘和日志，再选择 `EFI/Linux/buildroot-previous.efi` 或修复文件树。ESP 只按需挂载。systemd-stub 的随机种子路径限定到 `EFI/Linux/br10.rnd`，不会更新其他系统的共享种子。

#### 硬件与实现

- 以 M8 `ba3cc2a` 的已校验用户态为基础，保留 Rust 应用、Zed、文件工具、拼音、ALSA 和原有 VM 构建。Linux 6.18.7 内建 EFI、NVMe、ext4、键盘、USB HID、I²C HID 和背光。initrd 仅含 CPUID 000b06d1 对应的 Intel 微码 0x128。77 个模块包含 Xe、Wi-Fi、SOF 和依赖，MEI GSC proxy 在单独源码树允许 Xe。未引入 VirGL、Venus、VirtIO GPU。
- Arc 140V 8086:64a0，Mesa 26.2.8 Iris、ANV、EGL、GBM、DMA-BUF。LLVM/Clang 19 仅供构建机生成 Mesa 着色器。Chromium 在 M8 私有副本撤回 Venus 补丁，切换沙箱 ICD 路径。Iris 比较两个 DRM 文件描述符时触发 seccomp，GPU 进程仅增加 fcntl 的 F_DUPFD_QUERY 命令。WebGPU 使用 Vulkan 与 GL 互操作，浏览器合成仍走 GL。
- 实机 iwlwifi 将 8086:a840 识别为 BE201 320MHz，iwlmld 载入 bz-b0-fm-c0-101.ucode。连同 pnvm、监管库及签名，Xe 的 xe2lpd_dmc、lnl_guc_70、lnl_huc、lnl_gsc_1，SOF 的 sof-lnl.ri、IPC4 库、sof-lnl-cs42l43-l0-cs35l56-l23-2ch.tplg 和 10431e13 四路功放固件共 16 个文件，详见 `external/m10/firmware.sh`。另从 7945HX 校验并补入 cs42l43.bin，共 17 个。首次缺失该文件会导致声卡延迟探测无法完成。
- 8086:a828 SOF SoundWire 的扬声器使用 hw:0,2，dmix 共享 S16_LE 48 kHz 双声道。直接控制四个 CS35L56 的 Speaker Volume 和 Switch，无需 UCM 服务。使用 `audio 65`、`audio mute`、`audio unmute` 和 `audio test`。亮度键通过登录会话调用 logind，实测 400 → 380 → 400。其余快捷键沿用 M8，Zed 打开项目后按 Ctrl+Alt+C 进入 Codex ACP。

#### 2026-12-29 真机记录

两次读取 BootCurrent=0001、LoaderImageIdentifier=\EFI\Linux\buildroot.efi，systemd-stub 262.2。最终 UKI 为 7,378,432 字节，SHA-256 为 `cb65e7641e7fcf4f334e0c703b4ae08e934953e3e56cde62949179ba3b4b0f0e`，上一版已在 ESP 逐字节核对。最终导出根归档 SHA-256 为 `2faf761bfff6d9383555271d1d73bc27933b8c5e534e3fcc364292de03137ea0`。首次安装后按文件同步了修复版 Chromium、背光脚本和 CS42L43 固件，与最终审计哈希一致。重启后 p5 ext4 可写，Wi-Fi、SSH、音频与普通用户会话自动恢复。systemd 无失败单元。

Niri 在 eDP-1 使用 2880×1800、120 Hz、缩放 2，持有内置键盘和 ASUF1208 触摸板的事件设备。Zed 自动启动并选择 Intel LNL Vulkan。使用临时 uinput 键盘验证拼音候选、Zed 保存 `m10你好`、Codex ACP 认证界面、Alt+E 文件管理器和 Chromium Ctrl+O 经 FileChooser 打开同一文件。测试模块已卸载，未进入镜像。ACP 0.16.0 返回 -32000 Authentication required。双路播放时四个功放从 suspended 转为 active，静音和音量回读通过。上述证据不代替实际按键、指针、屏幕和扬声器的现场确认。

最终 `task m10:test` 取得 HTTPS 200，WebGL2 红色中心、WebGPU 黄色中心，背景均为蓝色。Niri 截图缩放到 480 像素宽后，三角形中心分别从 214 移至 268.5、从 302.5 移至 215。CDP 识别 8086:64a0，WebGPU 返回 intel / xe-2lpg、非回退适配器。静态检查 234 个用户态 ELF，仅保留原 D-Bus helper 特殊权限。Chromium 内含软件 ICD 名称字符串，未打包或映射对应实现。GPU 进程映射 Intel ANV、Gallium 和 Wayland，GPU 与 renderer 的 seccomp、NoNewPrivs、普通用户及 renderer 命名空间检查通过。测试期间有一次 DNS 解析超时，随后 resolved、curl 和 Chromium 均正常。

### M6–M8 增量桌面

构建入口使用现有 7945HX Debian 节点。需要已完成的 M5.2 根盘（下表 SHA-256）、M5.1 源码与 Ninja 输出、M3 Rust、M4 依赖清单和现有 SDK。先按 M5.2 部署经校验的 native-min。以下命令在 Windows 项目根目录运行。

```powershell
task build STAGE=m8 BUILDER=remote
task export STAGE=m8
task m8:run
# 关闭交互 VM 后，在 CS64 上验收。需要 ffmpeg 与可用的 Windows 默认输出设备。
task m8:test
```

将阶段换成 `m6` 或 `m7` 可分别构建、导出和运行累计镜像。远端每个模块使用独立目录，复用已固定 SDK。打包只修改 M5.2 副本，逐文件比对安装内容、属主与模式，复查 ELF、Rust 依赖树、GN、内核和特殊权限。导出校验 SHA-256。每个 `dist/<阶段>/home.ext4` 首次运行从空盘创建，后续保留 Zed、Chromium、配置和工作文件。测试仅用空盘及根盘快照，CDP 只连接测试用 virtio 管道。

**可选 QEMU 文本剪贴板**　`task m8:clipboard` 在 7945HX 独立目录通过既有 M3 Rust、M5.1 SDK 和 Cargo 缓存离线测试并构建客户端。使用迁移前保留的本机 buildroot smolvm 时，先启动该构建机，再执行 `task m8:clipboard -- --local`。两者均导出并校验 `dist/m8-clipboard/` 下的客户端与只读测试盘，不改动默认 M8 或物理机镜像。

仅对明确启用文本共享的 M8 会话，在支持剪贴板的 Core 中配置 `qemu-vdagent` 的 `clipboard=on,mouse=off` 以及名为 `com.redhat.spice.0` 的 VirtIO 串口。将 `clipboard.ext2` 作为额外只读 VirtIO raw 盘接入。测试盘用完关机后移除。以下命令在 M8 的 root 串口 Nushell 中运行，按实际设备替换 `/dev/vdX`。

```nu
mkdir /run/clip
^mount -t ext2 -o ro /dev/vdX /run/clip
^sh /run/clip/start.sh
^systemctl status m8-clipboard.service --no-pager
```

脚本仅在本次启动的 `/run` 加载 udev 规则及 systemd 单元。该端口为 desktop 独占、0600，客户端随 Niri 会话启动，异常退出时重启。可用 `^systemctl restart m8-clipboard.service` 重新连接。启用期间两端应用可以读取对方当前复制的文本。通过 Niri 的 ext-data-control-v1 按需传输普通剪贴板的 UTF-8 文本，不同步选区、图片或文件。单次文本上限为 1 MiB 减 28 字节协议头。

**拼音**　Niri 26.04 与 Smithay 已具备 text-input-v3、input-method-v2 及 virtual-keyboard。Zed GPUI 和 Chromium 159 默认可用 v3。输入法通过键盘抓取处理组合，用虚拟键盘转交未消费的按键。候选使用输入法弹窗、Wayland EGL、OpenGL ES 3 与 Noto Sans SC。复用 [Inputx Pinyin 1.4.0](https://docs.rs/crate/inputx-pinyin/1.4.0) 的内嵌词库、组合与学习功能，关闭额外预测。词库和字体授权随镜像安装至 `/usr/share/licenses/pinyin`。

- 默认英文。Ctrl+Space 切换，数字 1–5 或空格选词，PageUp/PageDown 或减号和等号翻页。退格修改，Enter 保留原拼音，Esc 取消。
- 模式保存在 `~/.config/pinyin/mode`，个人选词记录在 `~/.local/share/pinyin/ranking.tsv`，遵循 XDG 覆盖。

**文件**　Alt+E 或 `files [目录]` 启动。egui/winit 只启用 Wayland，wgpu 只使用 Vulkan，固定并裁剪 wgpu-hal 30.0.2 的 Xlib/XCB 表面代码。原有 dbus-daemon 以 desktop 用户在私有运行目录提供会话总线。Niri 启动 `files --portal`，响应 FileChooser v3 的 OpenFile、SaveFile、Request.Close 和定向 Response。按调用方提供的 Wayland 句柄关联父窗。只支持同用户本地 URI，不授予额外文件权限，不支持需要 Documents Portal 导出的沙箱客户端。

| 按键 | 操作 |
| --- | --- |
| ↑ ↓、Enter、Backspace、Ctrl+L | 导航、打开、上级目录、输入路径 |
| Space、Ctrl+Enter、Tab、Esc | 标记、确认多选或当前目录、切换过滤、取消 |
| Ctrl+H、F5 | 切换隐藏项、刷新。显示偏好保存在 XDG 配置目录的 `files/show-hidden` |
| Ctrl+N、Ctrl+Shift+N、F2 | 新建文件、新建目录、重命名 |
| Ctrl+C / X / V、Delete | 内部复制、剪切、粘贴、删除。删除及覆盖需按 Y 确认 |
| Ctrl+E、Ctrl+B、Ctrl+T | 用 Zed 打开、用 Chromium 打开 HTML、在 Zed 打开当前目录后按 Ctrl+反引号启动终端 |
| Ctrl+S | 保存对话框编辑文件名 |

路径操作拒绝跟随符号链接。复制不覆盖，移动使用同文件系统的原子无覆盖重命名。跨文件系统移动会报错。文件管理器只列出可表示的 UTF-8 名称。

**音频**　Core V2.7 自带 DirectSound，使用 ich9-intel-hda 和 hda-output。Linux 6.18.7 内建 HDA Intel 与通用 codec，udev 仅把声卡控制、播放及 ALSA 计时器节点交给 desktop（0600），设备就绪后 systemd 以普通用户运行 playback-init。Chromium 在独立 Ninja 副本开启 use_alsa，保留 M5.2 补丁。上游同时启用的 Web MIDI 需要 snd_seq 和 hwdep，导致精简库缺少符号。独立分支 `m8-playback` 只从 MIDI 目标移除 ALSA 后端。审计核对实际导入的版本化 ALSA 符号。ALSA 1.2.16.1 直接连接唯一输出，不引入 PipeWire、PulseAudio 或会话管理器。Chromium 的前一音频流可能在下一个媒体元素开始播放时仍持有设备。使用同用户 dmix 共享 48 kHz 双声道输出，避免新流因设备繁忙静默。开机音量 65%，可运行 `audio status`、`audio 35`、`audio mute`、`audio unmute` 和 `audio test`。

#### 构建记录

以下为本次导出的 2 GiB 根盘。已用空间含元数据，来自 dumpe2fs 的块计数。镜像含打包时间，摘要标识本次产物。

| 阶段 | 已用 MiB | ELF | rootfs.ext2 SHA-256 |
| --- | ---: | ---: | --- |
| M6 | 1477.22 | 231 | `de618ade17ac68366268223869a919a1e04e1a89df378baddeb35f09686e6299` |
| M7 | 1492.67 | 232 | `1df414a2ab73414a4b462d1251de49824aa83bb524c63ade1d96464a7a3cdd13` |
| M8 | 1493.39 | 234 | `ca59074c040f5a20f2f670c0b924c0e314021991cb14a74ff87a6e9d7181734a` |

使用 Rust 1.100.0、各自的 Cargo.lock 和 M5.1 目标工具链。拼音含词库 5,350,336 字节，Noto Sans SC 17,773,132 字节。文件工具含 Portal 共 16,174,344 字节。直接复用 Wayland、EGL、xkbcommon、Vulkan 和会话总线实现。新增 ALSA 库、控制程序、配置及设备规则共 591,404 字节，M8 内核 7,136,256 字节。阶段明细见 `dist/<阶段>/audit.json` 和 `build.txt`。

7945HX 最终增量构建及审计 53 秒，systemd 单元内存峰值 6 GiB。Chromium 已有 Ninja 缓存，首次启用 ALSA 完成 226 步，随后仅重新构建 MIDI 目标及链接。M8 浏览器载荷比 M5.2 增加 132,288 字节。实际配置与代码在 `external/m6`、`external/m7`、`external/m8` 和 `external/desktop`。镜像中未新增 setuid、setgid 或文件 capability。审计核查已激活的 Cargo 依赖，Cargo.lock 中可选平台记录不代表实际链接。

#### CS64 集成验收

`task m8:test` 在上述 M8 镜像单次启动中通过 11 组检查并正常关机。WHPX、host CPU、4 vCPU、8192 MiB、1280×800。登录后 Niri 启动前 MemAvailable 8,009,144 KiB。浏览器测试期间一次采样，拼音及常驻 Portal 的 PSS 分别为 33,284 和 5,820 KiB。

- QMP 通过客体键盘发送拼音及数字选词。Zed 打开并保存“你好”，另存文件内容一致，Esc 取消后文件保持不变。Nushell 执行命令写出“测试”。网页字段读回“中文”，地址栏打开本地 `file:///tmp/你好.html`。四个位置都有候选截图，词频文件记录了三组选择。未用剪贴板注入。
- Alt+E 导航到含“中文”的目录，创建、改名、复制、移动并确认删除临时文件。Chromium HTML 文件字段经原生窗口选中 `a`。早期一次运行管理器未响应按键，后续改成通过 Niri 查询焦点再操作。
- LG ULTRAFINE 默认输出的 WASAPI 回环，48 kHz 双声道。930 Hz 原生信号在 80% 和 35% 时峰值分别为 0.09716、0.04260，静音为 0，恢复至 0.04260。HTML Audio 1210 Hz 和 VP8/Opus 视频 1570 Hz 各检出 12 个 100 ms 信号窗，视频播放 12 帧。修复前视频有帧无声且 ALSA 返回设备忙，接入 dmix 后同样的连续播放检查通过。
- WebGPU 硬件适配器和宿主 RTX 4080 Laptop GPU 活动一致，窗口采到 8 个不同三角形位置。进程采样未见禁用库。renderer 与 GPU 通过 seccomp 和权限检查。浏览器进程的 /proc 环境未读出显示字段，使用执行前环境、实际 Wayland 套接字及 GPU 进程映射交叉核对。Chromium 音频 utility 报告 `--service-sandbox-type=none`，以普通用户运行，未添加禁用沙箱参数。
- 证据位于 `dist/m8/smoke.json`、`smoke.log`、`processes.json`、`*-candidate.ppm`、`upload.ppm` 和 `canvas-*.ppm`。串口结束于 `reboot: Power down`。

### M5.2 无 SDL 后端与动态 Canvas

```powershell
task m52:guest  # 在已有 7945HX 节点增量构建并导出，已有 dist/m52-guest 时可跳过
task m52:build  # 部署已校验的 native-min.zip 与客体到独立目录
task m52:test   # CS64 独占可见桌面，保持测试窗口无遮挡
task m52:run
```

默认包为 `../core/dist/v27/native-min.zip`，可用 `ZIP=路径` 指定同一校验值的副本。运行时目录为 `dist/tools/winq-v27-native-min`。根盘按快照启动，首次交互启动仅在 `dist/m52/home.ext4` 不存在时复制空白模板。验收只写测试副本。旧版回退使用 `task m51:run`，仍使用原 SDL、M5.1 镜像和原用户盘。诊断旧客体可用 `task m52:build GUEST=dist/m51` 后执行 `task m52:test`，预期导入失败。再执行默认的 `task m52:build` 恢复新版。

| 固定项 | Git 提交或 SHA-256 |
| --- | --- |
| Core v26-v27 | `b715a916a37f0d09f5d31a3c91927f8b0312383c` |
| QEMU win32-vulkan-display | `a1c87498d96e71d11e3cfbb2d0ae60a2f296062c` |
| virglrenderer win32-vulkan-display | `8bcec45ff8bd7e829522a245fb127079680c6980` |
| native-min.zip | `3b14da2581488c5f57c546a6e098c8f9aa88f1f2b4bd637bd5939f0d270b4898` |
| qemu-system-x86_64.exe | `74e4fda48bdf31db7e6a9923c02fbde6d167a2da52fb8511bed91faadb4b36da` |
| libvirglrenderer-1.dll | `075002d5e21fecfc672467e3440d43b245a85faa033d1ab5f9ef2fb9b11e2b28` |
| native-compat.zip（仅核对） | `94bdcf49eec1dbb438d1e22d80e9256a081537e79a6065c40ecbd5a4078b7599` |
| renderer.zip（仅核对） | `564113b4f5155532260dda30b229dbd3abb9c8adc898a5d1bc1aece26240bc4f` |
| 本次 M5.2 rootfs.ext2 | `85354b924ba47a4ca7a2afc8360dbfd3f858945d1bbfb8094d2f9069cbf10f8c` |
| 本次 chrome | `1fe61f1e7181a53529ef11e4fb3d382ca9d0ac695fc5c408d0a2c44e8931f35f` |

#### 故障和修复

同一 M5.1 镜像（`ec159fad…`）在原 SDL 和新版原生后端均出现 `Instance dropped in popErrorScope` 与 SIGABRT。Dawn 的 `DmaBufImporter::GatherMemoryRequirements` 调用 Venus 查询内存属性。Windows VirGL 普通 GL 纹理无法导出可供 Venus 使用的外部内存，proxy 记录 `unexpected fd_type -1`，随后 `vkGetMemoryResourcePropertiesMESA` 报 `invalid res_id 139`，命令环停止。故障发生在显示后端收到该帧之前。

[m52-webgpu 分支补丁](external/m52/venus-canvas.patch) 基于 M5.1 已打补丁的 Chromium 159.0.8154.112 和内置 Dawn。WebGPU 交换链首次使用尚未写入、无已有 GL 视图的单平面图像时，在同一 Dawn Vulkan 设备分配 LINEAR DMA-BUF，沿用驱动返回的行距、偏移和长度。导出的 fd 保持分配存活。Dawn 和 GL 经原有 NativePixmap、SharedTextureMemory 与 SyncFD 路径共享。保留默认 DMA-BUF，未启用 CPU 帧读回、wl_shm 回退或软件绘制。宿主可使用既有 PBO GPU 拷贝路径。

#### 构建与实测

复用远端 `/storage/brhello/m51` 的 Chromium Ninja 输出和 SDK。增量 Ninja 最终 94 步，日志中 chrome 链接结束于 17.28 秒，未单独计量完整打包与传输耗时。脚本退出时撤回源码补丁，仅在 M5.1 根盘副本替换 chrome 和 Niri PAM 配置。原镜像自启动 Zed 继承了 CAP_WAKE_ALARM，M5.2 在 PAM 限制此权限，实测 Niri 与 Zed 的 CapEff 均为零。镜像和报告导出至 `dist/m52-guest`。Buildroot 2026.11、Linux 6.18.7、Mesa 26.2.8，内核 6,898,688 字节，根盘 2 GiB，含元数据实际占用 1455.14 MiB。登录后启动 Niri 前 MemAvailable 8,000,364 KiB。静态审计 230 个 ELF，运行映射未见 X11、GTK、GLib、Cairo、Pango。GPU、renderer 沙箱和正常 TLS 校验保留。

CS64 本次验收使用 QEMU 11.2.0、WHPX 用户态中断控制器、host CPU、4 vCPU、8 GiB、q35、virtio-vga-gl、blob、1 GiB hostmem、Venus 和 `-display win32-vulkan`。下列记录位于本机 `dist/m52/`。

| 检查 | 结果及证据 |
| --- | --- |
| 窗口与输入 | `display.log` 的 HWND 0x3021776 从 936×576 到 Niri 1280×800，缩至 1152×720 后恢复。鼠标按钮触发 IRQ12，Alt+F3 重开普通浏览器并退出，系统正常 Power down。构建关闭 SDL，19 个 PE 的 240 个导入和 `window.json` 的 129 个运行模块均无 SDL。 |
| 硬件动态呈现 | `cdp.json` 和 `canvas-*.ppm`。RTX 4080 Laptop GPU，Dawn Venus、非回退适配器。61 帧无错误，桌面物理像素中蓝底黄三角的中心横坐标依次为 870、934、956.5、905.5、828、803.5、843.5、918.5。VirGL WebGL2 红三角也有 8 个位置。Wayland 日志的线性 DMA-BUF 45、47、48 反复附着，单平面偏移 0、行距 3196，尺寸 799×810。这是窗口合成缓冲区。 |
| Chromium | 计算 4096 项逐项匹配，首尾 17、16769042。CDP 建页、导航、执行脚本、关闭，HTTPS example.com 返回 200 secure。GPU PID 407 保持不变。`core-processes.json` 无审计错误。 |
| 前序冒烟 | 本轮 Niri 和 Zed 自启动成功。复用 `dist/m51/boot-1798527418428934700.log` 中 Zed 保存重读、Nu 终端、Codex ACP 0.16.0 协议 v1 初始化与认证请求，以及 `dist/m51/agent.ppm` 认证界面。未登录或调用模型。 |

诊断中窗口 DC 曾返回静止画面，验收改用物理客户区对应的桌面 DC。早期两次诊断分别遇到浏览器关闭和快捷键启动超时，其中一次退出时出现 VirGL sampler handle 错误。最终单次验收未复现，未判断长期稳定性。WHPX 启动仍记录寄存器 00002095 写入警告。

### 早期阶段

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

### 7945HX 远程构建（M5.1）

在 CS64 执行以下命令。SSH 默认使用 `root@192.168.1.3`，可通过环境变量 `BR_REMOTE` 指定其他已准备好的节点或 SSH 别名。沿用 Windows OpenSSH 的认证及主机校验。先执行 `task winq` 校验本仓库固定的 WINQ。

```powershell
task remote:doctor
task remote:build STAGE=m51
task remote:status
task remote:export STAGE=m51
task remote:test STAGE=m51
```

- `remote:build` 先执行增量同步，再启动独立的 systemd 临时服务 `buildroot-m51`，SSH 退出后继续。服务在 Debian 容器内以 UID/GID 1000 执行构建和镜像审计。按可用内存及空闲 CPU 计算 Ninja 并行度，单独限制服务内存，不调整宿主全局参数。
- `remote:status` 查询服务、内存、CPU、磁盘、构建结果及最新日志。`remote:stop` 发送 SIGINT，保留中间文件。再次运行 `remote:build` 会复核固定输入并先做 Ninja dry-run。构建失败时检查容器工作目录中的 `m51/remote.log`、`m51/compile.log`、`m51/plan.log` 和 `m51.log`。`remote:sync` 单独同步项目，构建期间拒绝同步。远端 external 是项目托管副本，勿在其中保留私有改动。
- `remote:export` 校验镜像和报告 SHA-256 后更新 `dist/m51`，不触碰交互用户盘。`remote:test` 包含导出，在 CS64 验收，只有固定的 hello.c 编译通过远端 SDK 完成。`remote:all` 串联启动、等待、导出及验收。断开后可通过 status 查询，再单独执行 test。原 smolvm 入口仍可用。
- 节点为 NixOS 27.05、Ryzen 9 7945HX、16 核 32 线程、约 93 GiB 内存，无 Swap。复用 systemd-nspawn，根目录 `/var/lib/machines/br-m51` 位于 ext4。节点需要 SSH、systemd-nspawn、systemd-run 和标准 Linux 工具，无须修改 NixOS 声明式配置。
- 首次准备节点时，使用独立的 Debian 13.8 根目录，提供原 smolvm 的 host 软件包、rsync、setpriv、Python 3.13 和 GCC 14，创建 brhello 用户及同名组（1000）。本次从原容器复制系统程序、动态链接器、必要的系统配置和包版本清单，未复制登录密钥、用户主目录或 SSH 配置。迁移时用 POSIX tar 保留软链接、硬链接、权限和纳秒时间戳，工作目录保持 `/storage/brhello`。复用 Buildroot 2026.11、m0-sdk、m2-sdk、m22/host、niri-src、smithay、m3/rust、m4 的 Zed/ACP 文件及 pkgconf、dl（包括 br-cargo-home）、ccache 和 m51 构建树。临时分块及归档逐个校验 SHA-256。Chromium 从已校验归档解包并恢复 out、构建版本标记和 .unpacked。保留原 smolvm 作为独立构建环境。
- 迁移前已完成 33,020 / 57,311 个步骤。首次远端 dry-run 剩 24,291，完成 2,575 步后暂停并使用正式入口恢复，剩 21,716。以上为增量任务数，不代表全量构建耗时或时间百分比。

### M5.1 原生 Wayland Chromium（核心验收通过，扩展验收未通过）

默认 `task remote:test STAGE=m51` 导出经 SHA-256 校验的镜像并运行单次启动核心检查。独立扩展测试使用 `task m51:extended`。本轮按收窄后的范围复核同一镜像的已有 VM 记录，未重复执行。新拆分的单次启动入口已做语法检查，未另行端到端运行。

迁移约 12 分 45 秒，传输与编译有重叠。比较 Ninja 日志，迁移前 27,325 个目标文件的路径和时间戳均保留。7945HX 上首次 24 并发服务运行 8 分 52 秒，恢复后 23 并发 Ninja 运行 93 分 5 秒，含镜像生成的第二段为 94 分 29 秒。第二段服务内存峰值 24.9 GiB。未测量从零构建总耗时。初次审计发现 GPU 和音频服务预加载 XCB、GLX、ALSA、PulseAudio。由 sandbox-preloads.patch 移除可选调用，另清理 libnspr 的开发脚本 compile-et.pl。该次 Ninja 增量耗时 9.4 秒。

| CS64 诊断组合 | 实测结果 |
| --- | --- |
| 仅 sandbox-preloads.patch | ANGLE OpenGL、GaneshGL、VirGL 的 WebGL2 通过。Dawn 枚举两块 Venus 设备，但 requestAdapter 返回空。两块设备均支持 SYNC_FD，不支持 OPAQUE_FD。 |
| 再加 wayland-webgpu.patch | 仅在纯 Wayland 上使用原生 pixmap、DMA-BUF 与同步文件。NVIDIA Lovelace 离屏黄色中心、蓝色背景读回正确，4,096 项计算全部匹配。动态 Canvas 导致 GPU 进程退出，随后 SharedImage 邮箱丢失。默认 GPU 沙箱因进程已多线程而初始化失败。 |
| 再加 virtio-sandbox.patch | 提前启动 GPU 沙箱，预加载原生 EGL/GLES，限定 DRM 和 Venus 路径。禁止以自动降级后的软件合成作为通过依据。 |

第三组是交付镜像。CS64 使用 WINQ-EMU 11.2、WHPX、host CPU、4 vCPU、8 GiB、1280×800、SDL 和默认 DMA-BUF。rootfs SHA-256 为 `ec159fad54c378b373d97bb41f304fcd83bad922e432e06f9a67246a4159a20b`，实际占用 1455.13 MiB，较 M4 增加 775.27 MiB。浏览器目录共 776,776,935 字节。原始证据在 `dist/m51/venus/`，按核心范围复核的结果为 `dist/m51/result.json` 和 `dist/m51/core-processes.json`。

- Niri 下 Chromium 159.0.8154.112 原生 Wayland 窗口约 988 ms 可见（含轮询）。通过独立 CDP pipe 控制目标创建、导航、JS、输入、截图和退出。example.com HTTPS 200，拒绝无效证书。沿用已通过的 M0–M4 冒烟结果。
- WebGL2 用 ANGLE/VirGL 绘制，中心红色、背景蓝色，宿主 NVIDIA RTX 4080 Laptop GPU 有活动，SDL 采到 8 个不同位置。Dawn/Venus 取得非回退 Lovelace 设备，离屏绘制读回黄色中心、蓝色背景，计算 4096 项逐项比对通过。
- 静态审计覆盖 230 个 ELF，实测进程未发现禁用库。Chromium、Niri 和 Zed 使用 UID 1000。GPU 与 Renderer 均启用 seccomp-BPF 和 NoNewPrivs。仅允许 pam_systemd.c 本地座席赋予 Niri 的 CAP_WAKE_ALARM 及 sandbox_linux.cc 中独立用户与 PID 命名空间 zygote 创建子命名空间所需的 CAP_SYS_ADMIN。网络服务采用上游 sandbox/policy/features.cc 默认值，未启用独立 seccomp。采样间短命进程和未执行的动态加载路径未验证。
- **已知故障**：离屏读回完成后，扩展 WebGPU Canvas 在 DawnOzoneImageRepresentation::BeginAccess → DmaBufImporter::GatherMemoryRequirements 路径触发 SIGABRT，GPU PID 544 被 1358 替代。原始 graphics.json 和 cdp.json 的失败状态保留。下一步区分 vkGetMemoryFdPropertiesKHR 和 vkGetImageMemoryRequirements，保留默认 DMA-BUF 复现。未验证并发、恢复、泄漏和长时间稳定性。

M4 验收完成后使用独立的 `/storage/brhello/m51` 和 `dist/m51/`。沿用 M4 的 SDK、Zed、ACP 缓存及 M4 host pkgconf。smolvm 使用 340 GiB 持久盘，初次编译先后使用 8 和 12 vCPU、32 GiB 内存。不要清理 `dist/m4/home.ext4`。交互启动使用独立的 `dist/m51/home.ext4`，首次从空白 2 GiB 模板创建，不迁移 M4 个人数据。Alt+F3 启动 Chromium，保留 Zed 自启动、Alt+F2 和 Super+Z。

```powershell
task m51:prepare
task build STAGE=m51
task audit STAGE=m51
task export STAGE=m51
task test STAGE=m51
task m51:run
```

[Linux Stable 159.0.8154.112](https://chromium.googlesource.com/chromium/src/+/320e043c27115e490236803d38a3bac84239eff5) 的[官方归档](https://storage.googleapis.com/chromium-browser-official/chromium-159.0.8154.112.tar.xz)及 DEPS、GN 校验值见 [prepare.sh](external/m51/prepare.sh)。归档 4,785,215,712 字节，分段下载与 SHA-256 校验约 413 秒，不含此前中断的下载。完整归档固定第三方源码和 Linux 构建工具，包括 ANGLE a7c66904、Dawn 0538bada、Skia 9512aca3、V8 ac27cdef、Clang 24 c3223914、Rust 1.101.0-nightly 41b321963、Ninja 1.12.1。GN 单独固定在 4df39f48。上游归档中 cr_build_revision 仅含换行，脚本依据独立官方 Clang 包中 bin/clang 的 SHA-256 核对后补齐。保留 GN 版本与未使用参数检查。Chromium 使用归档内 Bullseye sysroot，Buildroot 继续用 GCC 15.3.0、glibc 2.44 SDK。

[GN 参数](external/m51/args.gn)及已解析的依赖边界如下。

| 功能 | 源码入口与配置 |
| --- | --- |
| 窗口与剪贴板 | build/config/ozone.gni 禁用自动平台、X11 和 Headless，指定 Wayland。ui/ozone/platform/wayland 中的 GTK primary selection 和 KWin 名称为 Wayland 协议，需结合最终链接审计。 |
| 主题与事件循环 | ui/linux/linux_ui_factory.cc 提供 fallback。关闭 GTK、Qt5/6、GLib、GIO、PangoCairo，ATK 随 GLib 关闭。保留内置 Fontconfig、FreeType 和 HarfBuzz。 |
| WebRTC | third_party/webrtc/webrtc.gni 继承关闭的 X11，另关 PipeWire，保留网络栈。关闭 ALSA、PulseAudio，摄像头及蓝牙等可选路径仍待审计。 |
| 打印和 PDF | pdf/BUILD.gn 依赖 //printing，chrome/browser/ui 依赖 PDF。关闭预览时测试代码仍引用 print_preview。当前保留内部打印与预览，关闭 CUPS 和 IPP。 |
| D-Bus | 保留系统总线。图中存在 portal_settings 和 secret_portal_key_provider，未安装完整 Portal 或密钥环服务，文件选择及可选加载路径待验证。 |
| 图形 | ANGLE 和 Dawn Vulkan 开启，禁用 SwiftShader。Dawn 的 X11Functions.cpp 由 dawn_use_x11 控制。GN 图与编译输入仍需对照实际进程检查。 |
| 目标库 | //chrome:chrome_initial 引用 NSS、NSPR 和 libpci。M51 追加 Buildroot libnss、pciutils 和 DejaVu 字体，继续使用已有 D-Bus、GBM、udev、xkbcommon。 |

`task m51:prepare` 生成 effective-args.txt 与 deps.txt。构建后记录 libs.txt 和 runtime.txt。交互启动使用 WHPX、host CPU、8192 MiB、1280×800，默认关闭 CDP。测试仅在恢复启动时临时附加 virtio 端口传递调试管道，独立 profile 位于测试盘。测试页面及截图只用于功能探测。最终硬件验收还需要客体进程映射、Dawn 设备、宿主引擎活动和 SDL 窗口像素。

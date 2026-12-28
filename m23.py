from pathlib import Path
import os
import re
import shutil
import socket
import subprocess
import sys

out = Path("dist/m23")


def linux(mode):
    dst = out / mode
    dst.mkdir(parents=True, exist_ok=True)
    stage = "m22" if mode in ("native", "shm") else mode
    src = Path("dist") if stage == "m1" else Path("dist") / stage
    if stage != "m0":
        for name in (
            "bzImage",
            "rootfs.ext2",
            "audit.json",
            "build.txt",
            "packages.json",
        ):
            shutil.copyfile(src / name, dst / name)
    for name in ("test.py", "check.nu", "gpu.py", "gpu.nu", "desktop.py", "desktop.nu"):
        shutil.copyfile(name, dst / name)
    if stage.startswith("m2"):
        shutil.copyfile(
            (out if mode == "native" else src) / "tools.ext2", dst / "tools.ext2"
        )
    os.environ["M22_NATIVE_WSI"] = "1" if mode == "native" else "0"
    if mode == "native":
        p = dst / "desktop.nu"
        script = p.read_text().replace("'MESA_VK_WSI_DEBUG=sw'", "'PROBE_ANIMATE=1'")
        script = script.replace(
            "^/tmp/tools/draw --list",
            """^/tmp/tools/draw --list
^/tmp/tools/draw 1
require ($env.LAST_EXIT_CODE == 0) 'secondary GPU draw'""",
        )
        script = script.replace(
            "print 'QUIT-READY'",
            """client test-reopen '0' 'PRESENTED Vulkan'
print 'REOPEN-READY'
sleep 2sec
^journalctl -b --no-pager -o cat -u test-reopen
print 'QUIT-READY'""",
        ).replace("if $unit == 'test-vk'", "if $unit != 'test-egl'")
        p.write_text(
            script.replace(
                "print 'LAST-READY'\nsleep 2sec", "print 'LAST-READY'\nsleep 5sec"
            )
        )
    subprocess.run([sys.executable, dst / "test.py", stage], check=True)


if sys.argv[1] == "rdp":
    with socket.create_connection(("127.0.0.1", 13389), timeout=5) as conn:
        conn.sendall(bytes.fromhex("030000130ee000000000000100080003000000"))
        reply = conn.makefile("rb").read(19)
        if (
            reply[:6] != bytes.fromhex("030000130ed0")
            or reply[11:12] != b"\x02"
            or len(reply) != 19
        ):
            sys.exit(f"RDP negotiation failed: {reply.hex()}")
        print("RDP negotiation succeeded", reply.hex())
    sys.exit()

if sys.argv[1] in ("m0", "m1", "m2", "native", "shm"):
    linux(sys.argv[1])
    sys.exit()

cfg = Path("../2025.cfg").read_text()
cfg, count = re.subn(r'(?ms)^\[netdev "net0"\].*?(?=^\[)', "", cfg)
assert count == 1
if sys.argv[1] == "vga":
    cfg, count = re.subn(
        r'(?ms)^\[device "gpu0"\].*?(?=^\[)',
        '[device "gpu0"]\n  driver = "VGA"\n\n',
        cfg,
    )
    assert count == 1
elif sys.argv[1] != "venus":
    sys.exit("Expected vga or venus")
Path("dist/m23").mkdir(parents=True, exist_ok=True)
Path("dist/m23/windows.cfg").write_text(cfg)

"""Manage the M5.1 builder from the project root. Only the SSH client reads keys."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile

HOST = os.environ.get("BR_REMOTE", "root@192.168.1.3")
ROOT = "/var/lib/machines/br-m51"
HOME = "/storage/brhello"
UNIT = "buildroot-m51"
DIST = Path(__file__).resolve().parent / "dist/m51"
SSH = ["ssh", "-T", "-oBatchMode=yes", "-oConnectTimeout=10", "--", HOST]
CONTAINER = [
    "systemd-nspawn", "-q", "--settings=no", "--register=no", "--keep-unit",
    "--as-pid2", "--console=pipe", "--resolv-conf=copy-host", "--timezone=off",
    "-D", ROOT, "--chdir=" + HOME, "--setenv=HOME=" + HOME,
    "--setenv=PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
    "--setenv=USER=brhello", "--setenv=LOGNAME=brhello",
    "/usr/bin/setpriv", "--reuid=1000", "--regid=1000", "--clear-groups",
    "--no-new-privs", "/bin/bash", "-ec",
]


def ssh(command, **kwargs):
    return subprocess.run([*SSH, command], check=True, **kwargs)


def inside(script):
    return shlex.join([*CONTAINER, script])


def worker(writable, *, unit=None):
    """One unprivileged transient service. Only its output tree is writable."""
    path = HOME + "/" + writable
    service = ["systemd-run", "-q", "--expand-environment=no", "--collect",
               "-p", "RootDirectory=" + ROOT, "-p", "WorkingDirectory=" + HOME,
               "-p", "MountAPIVFS=yes", "-p", "PrivateDevices=yes", "-p", "PrivateTmp=yes",
               "-p", "NoNewPrivileges=yes", "-p", "ProtectSystem=strict",
               "-p", "ReadWritePaths=+" + path, "-p", "MemoryMax=48G", "-p", "CPUWeight=70",
               "--setenv=PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
               "--setenv=HOME=" + HOME, "--setenv=USER=brhello", "--setenv=LOGNAME=brhello"]
    if unit:
        service += ["--unit=" + unit, "-p", "KillSignal=SIGINT", "-p", "TimeoutStopSec=120"]
    else:
        service += ["--pipe", "--wait"]
    return [*service, "/usr/bin/setpriv", "--reuid=1000", "--regid=1000",
            "--clear-groups", "--no-new-privs", "/bin/bash", "-ec"]


def hello(script):
    # Use the same Debian root and SDK during a concurrent Ninja build, with
    # only private temporary storage writable and no network in the service.
    cmd = ["systemd-run", "-q", "--wait", "--pipe", "--collect",
           "-p", "RootDirectory=" + ROOT, "-p", "WorkingDirectory=" + HOME,
           "-p", "MountAPIVFS=yes", "-p", "PrivateNetwork=yes",
           "-p", "PrivateDevices=yes", "-p", "NoNewPrivileges=yes",
           "-p", "ProtectSystem=strict", "-p", "PrivateTmp=yes",
           "--setenv=PATH=/usr/bin:/bin", "--setenv=HOME=" + HOME,
           "/usr/bin/setpriv", "--reuid=1000", "--regid=1000", "--clear-groups",
           "/bin/bash", "-ec", script]
    return subprocess.run([*SSH, shlex.join(cmd)], capture_output=True, timeout=40)


def idle():
    ssh(f"if systemctl is-active --quiet {UNIT}; then echo 'Build in progress' >&2; exit 1; fi")


def sync():
    idle()
    # Only project sources, excluding ignored build products, SSH and home data.
    names = subprocess.check_output([
        "git", "ls-files", "-z", "--cached", "--others", "--exclude-standard",
        "--", "external", "build.sh", "m1.sh", "run.sh", "sdk.sh", "audit.py",
    ]).decode().split("\0")
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for name in sorted(set(names)):
            path = Path(name)
            if not path.is_file():
                continue
            data = path.read_bytes()
            if path.suffix in {".sh", ".nu", ".py", ".gn", ".patch", ".config"}:
                data = data.replace(b"\r\n", b"\n")
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            entry.mode = 0o755 if name.endswith(".sh") else 0o644
            entry.mtime = int(path.stat().st_mtime)
            tar.addfile(entry, io.BytesIO(data))
    ssh(inside("""tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tar -xzf - -C "$tmp"
test -f "$tmp/external/external.mk"
rsync -rci --perms --delete "$tmp/external/" external/
rsync -rci --perms "$tmp/"*.sh "$tmp/audit.py" ./
"""), input=archive.getvalue())


def start():
    sync()
    # Reserve RAM for the native host and concurrent workloads. Bound this unit only.
    # Sample idle time instead of using load averages left over from a paused job.
    idle_cpus, available = ssh("""
read -r _ _ _ _ start _ < /proc/stat
sleep 1
read -r _ _ _ _ end _ < /proc/stat
echo $(( (end - start) / $(getconf CLK_TCK) ))
awk '/MemAvailable/ {print $2}' /proc/meminfo
""", capture_output=True, text=True).stdout.split()
    budget = min(54, int(available) // 1048576 - 4)
    if budget < 12:
        sys.exit("Insufficient available RAM for Chromium linking")
    jobs = max(1, min(int(idle_cpus), (budget - 6) // 2))
    script = f"""set -o pipefail
export BR_JOBS={jobs}
mkdir -p m51
exec >m51/remote.log 2>&1
echo running >m51/result
trap 'echo "$?" >m51/result' EXIT
date -u
time bash run.sh m51
python3 audit.py m51
date -u
"""
    ssh(shlex.join([
        "systemd-run", "--unit=" + UNIT, "--collect", "-p", "KillSignal=SIGINT",
        "-p", "TimeoutStopSec=120", "-p", f"MemoryHigh={budget-4}G",
        "-p", f"MemoryMax={budget}G", "-p", "CPUWeight=70", "-p", "TasksMax=4096",
        *CONTAINER, script,
    ]))
    print(f"Started {UNIT} with {jobs} jobs, memory limit {budget} GiB")


def status():
    ssh(f"""cd {ROOT}{HOME}
systemctl show {UNIT} -p ActiveState,Result,MemoryCurrent,MemoryPeak,CPUUsageNSec,TasksCurrent
uptime
free -h
df -hT .
for log in m51/result m51.log m51/remote.log; do
    if test -f "$log"; then echo "$log"; tail -n 5 "$log" | cut -c1-320; fi
done""")


def export():
    idle()
    files = ("bzImage", "rootfs.ext2", "empty-home.ext4", "tools.ext2",
             "packages.json", "build.txt", "audit.json")
    DIST.mkdir(exist_ok=True, parents=True)
    # Verify before replacing any image. Never operate on the interactive home disk.
    with tempfile.TemporaryDirectory(dir=DIST) as tmp:
        command = inside("grep -qx 0 m51/result; cd m51/images; sha256sum " + " ".join(files))
        hashes = dict(line.split()[::-1] for line in ssh(
            command, text=True, capture_output=True).stdout.splitlines())
        for name in files:
            path = Path(tmp, name)
            with path.open("wb") as output:
                subprocess.run([SSH[0], "-C", *SSH[1:], inside("cat m51/images/" + name)],
                               stdout=output, check=True)
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != hashes[name]:
                    sys.exit(f"Hash mismatch for {name}")
            print(name, hashes[name], flush=True)
        for name in files:
            Path(tmp, name).replace(DIST / name)
    for name in ["test.py", "check.nu", "gpu.py", "gpu.nu", "desktop.py", "desktop.nu",
                 "external/zed/editor.nu", "external/m4/bridge.py",
                 *Path("external/m4").glob("*.nu")]:
        shutil.copyfile(name, DIST / Path(name).name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("doctor", "sync", "build", "status", "stop", "export", "test", "all"))
    args = parser.parse_args()
    if args.action == "doctor":
        ssh("nixos-version; lscpu | head -18; command -v systemd-nspawn; " +
            f"df -hT {ROOT}; free -h; uptime")
        if subprocess.run([*SSH, f"systemctl is-active --quiet {UNIT}"]).returncode == 0:
            status()
            return
        ssh(inside("id; cat /etc/debian_version; python3 -V; m51/tools/gn --version; "
                   "m2-sdk/bin/x86_64-linux-gcc -dumpfullversion; "
                   "cd m51/chromium-159.0.8154.112; third_party/ninja/ninja --version; "
                   "third_party/llvm-build/Release+Asserts/bin/clang --version; third_party/rust-toolchain/bin/rustc -V"))
    elif args.action == "sync":
        sync()
    elif args.action == "status":
        status()
    elif args.action == "stop":
        ssh(f"systemctl stop {UNIT}")
    elif args.action == "build":
        start()
    else:
        if args.action == "all":
            start()
            ssh(f"while systemctl is-active --quiet {UNIT}; do sleep 10; done; "
                f"grep -x 0 {ROOT}{HOME}/m51/result")
        export()
        if args.action in ("test", "all"):
            env = dict(os.environ, BR_REMOTE=HOST)
            subprocess.run([sys.executable, DIST / "test.py", "m51"], check=True, env=env)


if __name__ == "__main__":
    main()

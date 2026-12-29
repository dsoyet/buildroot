"""Install only audited deltas on the running UX5406SA. Never sync an entire live root."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import subprocess
import tarfile
import time

import m10

ssh = ["ssh", "-T", "-oBatchMode=yes", "-oConnectTimeout=8", "-oStrictHostKeyChecking=yes",
       "-oUserKnownHostsFile=dist/m10/known_hosts", "root@192.168.50.120"]


def run(script):
    subprocess.run([*ssh, "sh -se"], input=script.replace("\r", "").encode(), check=True)


def upload(source, path):
    with subprocess.Popen([*ssh, f"umask 077; cat > {path}"], stdin=subprocess.PIPE) as proc:
        with proc.stdin:
            shutil.copyfileobj(source, proc.stdin, 1024 * 1024)
        if proc.wait():
            raise RuntimeError(path)


def update(out):
    # Keep both recovery generations. Neither is overwritten by the new export.
    m10.verify()
    m10.verify(Path("dist/ux"), ("changes.json",))
    manifest = out / "ux.manifest"
    revision = manifest.read_text().splitlines()[0].split()[1]
    if revision != subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip():
        raise ValueError("Package the current Git revision first")
    if (m10.DIST / "buildroot.efi").read_bytes() != (out / "buildroot.efi").read_bytes():
        raise ValueError("Kernel changes require a paired module and UKI release")
    changes = json.loads((out / "changes.json").read_bytes())
    receipt = out / "deployed.json"
    prior = json.loads(receipt.read_bytes()) if receipt.exists() else {}
    if prior.keys() - changes.keys():
        raise ValueError("Check obsolete files before updating")
    run("umask 077; mkdir /run/ux-deploy")
    try:
        deploy(out, manifest, changes, prior)
        receipt.write_bytes((out / "changes.json").read_bytes())
    finally:
        run("nu -n -c 'rm /run/ux-deploy'")


def deploy(out, manifest, changes, prior):
    run(Path(__file__).with_name("check.sh").read_text() + """
systemctl is-active niri wifi sshd
sshd -t
test ! -e /var/lib/ux/pending
nu -n -c 'if (sys disks | where mount == / | first | get free) < 2gb { error make {msg: "Not enough space"} }'
""")
    folder = "/.ux-" + secrets.token_hex(8)
    commands = ['hash() { nu -n -c "open --raw $1 | hash sha256"; }']
    replace = []
    verify = []
    paths = {}
    for index, (name, item) in enumerate(changes.items()):
        path = PurePosixPath(name)
        if (str(path) != name or ".." in path.parts or
                not re.fullmatch(r"(usr/(lib|bin)/[a-zA-Z0-9_+@./-]+|etc/niri\.kdl)", name)):
            raise ValueError(name)
        dest = "/" + name
        stage = f"{folder}/{index}"
        for directory in reversed(path.parents[:-1]):
            commands.append(f"test ! -L /{directory}")
        expect = prior.get(name, {}).get("sha256", item.get("before"))
        absent = f"test ! -e {dest} && test ! -L {dest}"
        replace.append(f"mkdir -p /{path.parent}")
        if "link" in item:
            target = item["link"]
            if not re.fullmatch(r"(\.\./)?[a-zA-Z0-9_+@.-]+", target):
                raise ValueError(target)
            check = f'test "$(readlink {dest})" = {target}'
            commands.append(f"if test -L {dest}; then {check}; else test ! -e {dest}; fi")
            replace.append(f"echo 'L {dest} - - - - {target}' | systemd-tmpfiles --create -")
            verify.append(check)
            continue
        digest, mode = item["sha256"], item["mode"]
        if mode not in (0o644, 0o755) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(item)
        if expect:
            if not re.fullmatch("[0-9a-f]{64}", expect):
                raise ValueError(expect)
            commands += [f"test ! -L {dest}", f'case "$(hash {dest})" in {expect}|{digest}) ;; *) echo "Modified {dest}"; exit 1;; esac']
        else:
            commands.append(f'if ! ( {absent} ); then test ! -L {dest}; test "$(hash {dest})" = {digest}; fi')
        if prior.get(name) == item:
            commands += [f"test ! -L {dest}", f'test "$(hash {dest})" = {digest}']
            continue
        paths[name] = stage
        commands += [f'test "$(hash {stage})" = {digest}', f"chmod {mode:o} {stage}"]
        if name == "etc/niri.kdl":
            commands.append(f"niri validate --config {stage}")
        replace.append(f'if ! test -f {dest} || test "$(hash {dest})" != {digest}; then mv -f {stage} {dest}; fi')
        verify.append(f'test "$(hash {dest})" = {digest}')
    run(f"umask 077; mkdir {folder}")
    try:
        with manifest.open("rb") as f:
            upload(f, folder + "/manifest")
        with tarfile.open(out / "root.tar.zst", "r|zst") as archive:
            for member in archive:
                name = member.name.removeprefix("./")
                if name in paths:
                    if not member.isfile() or member.uid or member.gid or member.mode != changes[name]["mode"]:
                        raise ValueError(name)
                    print(f"Staging {name} ({member.size} bytes)", flush=True)
                    upload(archive.extractfile(member), paths.pop(name))
        if paths:
            raise ValueError(paths)
        digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
        # Keep a short-lived local recovery copy for the one service carrying SSH.
        script = "\n".join(["set -eu", *commands,
            f"cp -p /usr/bin/wpa_supplicant {folder}/wpa.old",
            *replace, "sync", *verify, "sshd -t",
            f"os adopt {folder}/manifest {digest}",
            "systemctl daemon-reload",
            "systemctl start power-inhibit.socket panel.socket ux-release.socket",
            "systemctl kill --kill-whom=main --signal=HUP systemd-logind.service"])
        subprocess.run([*ssh, "systemd-inhibit --what=sleep:shutdown --mode=block --why=Deployment sh -se"],
                       input=script.encode(), check=True)
        wifi = ("usr/bin/wpa_supplicant", "usr/lib/systemd/system/wifi.service.d/50-panel.conf")
        if (any(changes[p] != prior.get(p) for p in wifi) or
                subprocess.run([*ssh, "test -S /run/wpa_supplicant/wlan0"]).returncode):
            reconnect(folder)
        run("""systemd-run -q --wait --pipe --collect --uid=desktop \\
    -E NIRI_SOCKET=$(echo /run/user/1000/niri*.sock) niri msg action load-config-file
for app in panel power-idle; do
    found=no
    for process in /proc/[0-9]*; do
        case "$(readlink "$process/exe")" in
            "/usr/bin/$app") found=yes ;;
            "/usr/bin/$app (deleted)") kill "${process##*/}" ;;
        esac
    done
    if test "$found" = no; then
        systemd-run -q --wait --pipe --collect --uid=desktop \\
            -E NIRI_SOCKET=$(echo /run/user/1000/niri*.sock) niri msg action spawn -- "/usr/bin/$app"
    fi
done""")
        run(f"rm -rf {folder}")
    except BaseException:
        print(f"Stopped. Inspect {folder} and /var/lib/ux before retrying.", flush=True)
        raise


def reconnect(folder):
    """Reassociate once. Recover the original daemon locally if SSH cannot return."""
    from shlex import quote
    script = f"""sleep 2
systemctl restart wifi
sleep 45
if ! test -f {folder}/confirmed && test -f {folder}/wpa.old; then
    mv /usr/lib/systemd/system/wifi.service.d/50-panel.conf {folder}/wifi.conf
    mv {folder}/wpa.old /usr/bin/wpa_supplicant
    systemctl daemon-reload
    systemctl restart wifi
fi"""
    run("systemd-run --quiet --no-block --collect --expand-environment=no "
        "--unit=ux-wireless /bin/sh -c " + quote(script))
    time.sleep(5)
    end = time.monotonic() + 38
    while time.monotonic() < end:
        try:
            subprocess.run([*ssh, "systemctl is-active --quiet wifi sshd && "
                            "test -S /run/wpa_supplicant/wlan0 && "
                            f"grep -qx up /sys/class/net/wlan0/operstate && touch {folder}/confirmed"],
                           timeout=6, check=True)
            print("Wi-Fi reconnected, SSH and control socket available", flush=True)
            return
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            time.sleep(1)
    raise TimeoutError("SSH after wireless restart. Local recovery scheduled.")

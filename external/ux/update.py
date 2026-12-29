"""Install only audited deltas on the running UX5406SA. Never sync an entire live root."""
import json
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import subprocess
import tarfile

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
    # A complete M10 recovery set stays in dist/m10 and on the builder.
    m10.verify()
    if (m10.DIST / "buildroot.efi").read_bytes() != (out / "buildroot.efi").read_bytes():
        raise ValueError("Kernel changes require the Live installer")
    changes = json.loads((out / "changes.json").read_bytes())
    receipt = out / "deployed.json"
    prior = json.loads(receipt.read_bytes()) if receipt.exists() else {}
    if prior.keys() - changes.keys():
        raise ValueError("Check obsolete files before updating")
    run(Path(__file__).with_name("check.sh").read_text())
    folder = "/.ux-" + secrets.token_hex(8)
    commands = ['hash() { nu -n -c "open --raw $1 | hash sha256"; }']
    replace = []
    verify = []
    paths = {}
    for index, (name, item) in enumerate(changes.items()):
        path = PurePosixPath(name)
        if (str(path) != name or ".." in path.parts or
                not re.fullmatch(r"(usr/(lib|bin)/[a-zA-Z0-9_+./-]+|etc/niri\.kdl)", name)):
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
            if not re.fullmatch(r"(\.\./)?[a-zA-Z0-9_+.-]+", target):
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
        paths[name] = stage
        commands += [f'test "$(hash {stage})" = {digest}', f"chmod {mode:o} {stage}"]
        if name == "etc/niri.kdl":
            commands.append(f"niri validate --config {stage}")
        replace.append(f"mv -f {stage} {dest}")
        verify.append(f'test "$(hash {dest})" = {digest}')
    run(f"umask 077; mkdir {folder}")
    try:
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
        run("\n".join(["set -eu", *commands, *replace, "sync", *verify, "sshd -t"]))
        receipt.write_bytes((out / "changes.json").read_bytes())
    finally:
        run(f"rm -rf {folder}")

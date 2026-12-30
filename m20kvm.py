"""Bootstrap an empty ext4 Home on the M19 KVM host. Never attach an existing user disk."""
import argparse
import hashlib
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import tomllib

import m10
import m18vm
import m19
from m19kvm import host
import remote


def rust_cache():
    """Optional local copy of just the official minimal x86_64 release."""
    base = Path("dist/m21/downloads")
    if not base.exists():
        return {}
    manifest = "dist/channel-rust-1.100.0.toml"
    files = {name: base / name for name in (manifest, manifest + ".sha256", "rustup-init")}
    if hashlib.sha256(files["rustup-init"].read_bytes()).hexdigest() != "dd881cd289f588cae10e098b675fe77e2dc66cba7246a2ef2381f33a0f363c13":
        raise ValueError("Unexpected rustup-init")
    data = files[manifest].read_bytes()
    if hashlib.sha256(data).hexdigest() != "3051e859570f64a8c5acb9d09e87425db52c7d97287c67e8f6d57d7d34ef9258":
        raise ValueError("Unexpected Rust manifest")
    packages = tomllib.loads(data.decode())["pkg"]
    for name in ("cargo", "rustc", "rust-std"):
        item = packages[name]["target"]["x86_64-unknown-linux-gnu"]
        path = item["xz_url"].removeprefix("https://static.rust-lang.org/")
        files[path] = base / path
        if hashlib.sha256(files[path].read_bytes()).hexdigest() != item["xz_hash"]:
            raise ValueError(f"Invalid cached {name}")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", nargs="?", default="m20", choices=("m20", "m21", "m22"))
    stage = parser.parse_args().stage
    src = Path("external/m20")
    fw = Path("dist/winq/bin/bin/share")
    with TemporaryDirectory() as tmp:
        template = Path(tmp) / "template.fd"
        m18vm.variables(fw / "edk2-i386-vars.fd", template)
        files = {"template.fd": template.read_bytes(), "code.fd": (fw / "edk2-x86_64-code.fd").read_bytes(),
                 "kvm.sh": Path("external/m19/kvm.sh"), "inputs/test.sh": src / "test.sh",
                 "inputs/bootstrap.sh": src / "bootstrap.sh", "bootstrap.py": src / "bootstrap.py",
                 "audit.py": src / "audit.py"}
    if stage in ("m21", "m22"):
        for name, path in rust_cache().items():
            files["inputs/rust/" + name] = path.read_bytes()
        files["inputs/test.sh"] = Path("external/m21/test.sh")
        files["inputs/external/m20/bootstrap.sh"] = files.pop("inputs/bootstrap.sh")
        for path in Path("external/m21").glob("*.sh"):
            if path.name != "test.sh":
                files["inputs/" + path.as_posix()] = path
    folder = stage
    if stage == "m22":
        folder = "m22-vm"
        remote.ssh(f"install -d -o 1000 -g 1000 {m10.BASE}/{folder}/m19")
        files["buildroot.efi"] = Path("dist/m21/qemu/buildroot.efi").read_bytes()
        files["inputs/test.sh"] = Path("external/m22/test.sh")
        for path in Path("external/m22").glob("*.sh"):
            if path.name in ("bootstrap.sh", "user.sh"):
                files["inputs/" + path.as_posix()] = path
        gcc = "gcc-15.3.0-m21.tar.gz"
        files["inputs/" + gcc] = (Path("dist/m22/toolchains") / gcc).read_bytes()
    work = remote.ssh(host(f"mktemp -d {folder}/m19/vm-XXXXXX"), capture_output=True, text=True).stdout.strip()
    if not re.fullmatch(folder + r"/m19/vm-[A-Za-z0-9]{6}", work):
        raise ValueError("Unexpected KVM workspace")
    print(f"KVM workspace {work}", flush=True)
    remote.ssh(host(f"cd {work}; tar xf -"), input=m10.archive(files))
    m19.worker(f"cd {work if stage == 'm22' else work[4:]}; python3 bootstrap.py ../../../m19-a/mise/wheels inputs/bootstrap", stage=folder)
    remote.ssh(host(f"cd {work}; exec bash kvm.sh {stage.upper()}"))
    if stage == "m22":
        with Path("dist/m22/kvm.log").open("wb") as log:
            remote.ssh(host(f"cat {work}/install.log"), stdout=log)
        return
    m19.worker(f"cd {work[4:]}; ../../../m51/host/bin/python3 -B audit.py saved saved.efi {stage}", stage=stage)


if __name__ == "__main__":
    main()

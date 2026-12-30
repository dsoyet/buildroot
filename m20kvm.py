"""Bootstrap an empty ext4 Home on the M19 KVM host. Never attach an existing user disk."""
import argparse
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import m10
import m18vm
import m19
from m19kvm import host
import remote


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", nargs="?", default="m20", choices=("m20", "m21"))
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
    if stage == "m21":
        files["inputs/test.sh"] = Path("external/m21/test.sh")
        files["inputs/external/m20/bootstrap.sh"] = files.pop("inputs/bootstrap.sh")
        for path in Path("external/m21").glob("*.sh"):
            if path.name != "test.sh":
                files["inputs/" + path.as_posix()] = path
    work = remote.ssh(host(f"mktemp -d {stage}/m19/vm-XXXXXX"), capture_output=True, text=True).stdout.strip()
    if not re.fullmatch(stage + r"/m19/vm-[A-Za-z0-9]{6}", work):
        raise ValueError("Unexpected KVM workspace")
    print(f"KVM workspace {work}", flush=True)
    remote.ssh(host(f"cd {work}; tar xf -"), input=m10.archive(files))
    m19.worker(f"cd {work[4:]}; python3 bootstrap.py ../../../m19-a/mise/wheels inputs/bootstrap", stage=stage)
    remote.ssh(host(f"cd {work}; exec bash kvm.sh {stage.upper()}"))
    m19.worker(f"cd {work[4:]}; ../../../m51/host/bin/python3 -B audit.py saved saved.efi {stage}", stage=stage)


if __name__ == "__main__":
    main()

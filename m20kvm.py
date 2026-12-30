"""Bootstrap an empty ext4 Home on the M19 KVM host. Never attach an existing user disk."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import m10
import m18vm
import m19
from m19kvm import host
import remote


def main():
    src = Path("external/m20")
    fw = Path("dist/winq/bin/bin/share")
    with TemporaryDirectory() as tmp:
        template = Path(tmp) / "template.fd"
        m18vm.variables(fw / "edk2-i386-vars.fd", template)
        files = {"template.fd": template.read_bytes(), "code.fd": (fw / "edk2-x86_64-code.fd").read_bytes(),
                 "kvm.sh": Path("external/m19/kvm.sh"), "inputs/test.sh": src / "test.sh",
                 "inputs/bootstrap.sh": src / "bootstrap.sh", "bootstrap.py": src / "bootstrap.py",
                 "audit.py": src / "audit.py"}
    work = remote.ssh(host("mktemp -d m20/m19/vm-XXXXXX"), capture_output=True, text=True).stdout.strip()
    if not re.fullmatch(r"m20/m19/vm-[A-Za-z0-9]{6}", work):
        raise ValueError("Unexpected KVM workspace")
    print(f"KVM workspace {work}", flush=True)
    remote.ssh(host(f"cd {work}; tar xf -"), input=m10.archive(files))
    m19.worker(f"cd {work[4:]}; python3 bootstrap.py ../../../m19-a/mise/wheels inputs/bootstrap", stage="m20")
    remote.ssh(host(f"cd {work}; exec bash kvm.sh M20"))
    m19.worker(f"cd {work[4:]}; ../../../m51/host/bin/python3 -B audit.py saved saved.efi", stage="m20")


if __name__ == "__main__":
    main()

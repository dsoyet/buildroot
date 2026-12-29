"""Check initial-namespace /proc observations from the M5.1 test snapshot."""
import json
from pathlib import Path
import re


FORBIDDEN = re.compile(
    r"^(?:lib)?(?:x11|xorg|xwayland|xlib|xcb|xext|xau|xdmcp|xcomposite|xcursor|xdamage|"
    r"xfixes|xft|xi|xinerama|xkbcommon-x11|xkbfile|xmu|xpm|xpresent|xrandr|xrender|"
    r"xshmfence|xss|xt|xtst|xv|xxf86vm|glx|ice|sm|"
    r"gtk\d*|gdk\d*|gdk_pixbuf|glib2?|gobject|gmodule|gthread|gio|atk|atspi|cairo|pango\w*|"
    r"qt\d*\w*|gnome|kde|pipewire|secret|notify)"
    r"(?:$|[._-])", re.I)
SOFTWARE = re.compile(
    r"^(?:lib)?(?:vulkan_lvp|vk_swiftshader|swiftshader|swrast_dri|kms_swrast_dri|llvmpipe|lavapipe)"
    r"(?:$|[._-])", re.I)

UNSAFE = {
    "--no-sandbox", "--disable-sandbox", "--disable-gpu-sandbox", "--disable-seccomp-filter-sandbox",
    "--disable-namespace-sandbox", "--ignore-certificate-errors", "--disable-gpu",
    "--single-process", "--in-process-gpu", "--remote-debugging-port",
}


def inspect(sample, errors):
    phase = sample["phase"]
    roles = set()
    totals = {}
    processes = sample["processes"]
    browser = next((p for p in processes if p["pid"] == sample["pid"]), None)
    for p in processes:
        fields = dict(line.split(":", 1) for line in p["status"])
        exe = Path(p["exe"]).name
        role = next((s[7:] for s in p["flags"] if s.startswith("--type=")), exe)
        if "--utility-sub-type=network.mojom.NetworkService" in p["flags"]:
            role = "network"
        if p is browser:
            role = "browser"
        roles.add(role)
        p["role"] = role
        name = f"{phase} {role} PID {p['pid']}"
        if phase == "exit" and role not in {"zed", "niri"}:
            errors.append(f"{name} survived browser exit")
        # pam_systemd.c grants CAP_WAKE_ALARM on local seats. Chromium
        # sandbox_linux.cc retains CAP_SYS_ADMIN only inside a nested zygote.
        allowed = 0
        if role == "niri" and p["exe"] == "/usr/bin/niri":
            allowed = 1 << 35
        elif (role == "zygote" and browser and p["exe"] == browser["exe"]
              and p["user_ns"] and p["user_ns"] != browser["user_ns"]
              and p["pid_ns"] and p["pid_ns"] != browser["pid_ns"]
              and len(fields["NSpid"].split()) > 1 and int(fields["NoNewPrivs"]) == 1):
            allowed = 1 << 21
        if any(fields[key].split() != ["1000"] * 4 for key in ("Uid", "Gid")) or int(fields["CapEff"], 16) & ~allowed:
            errors.append(f"{name} unexpected credentials")
        if not p["libraries"]:
            errors.append(f"{name} missing mapped libraries")
        for lib in p["libraries"]:
            if FORBIDDEN.match(Path(lib).name) or SOFTWARE.match(Path(lib).name):
                errors.append(f"{name} loaded {lib}")
        for flag in p["flags"]:
            if flag.split("=")[0] in UNSAFE or "swiftshader" in flag.lower():
                errors.append(f"{name} unexpected {flag}")
        p["seccomp_bpf"] = int(fields["Seccomp"]) == 2 and int(fields["Seccomp_filters"]) > 0
        p["no_new_privs"] = bool(int(fields["NoNewPrivs"]))
        if role in {"renderer", "gpu-process"} or "--service-sandbox-type=network" in p["flags"]:
            if not p["seccomp_bpf"] or not p["no_new_privs"]:
                errors.append(f"{name} missing seccomp filter or no_new_privs")
        if role == "renderer" and browser:
            if (len(fields["NSpid"].split()) < 2 or not p["user_ns"] or not p["pid_ns"]
                    or p["user_ns"] == browser["user_ns"] or p["pid_ns"] == browser["pid_ns"]):
                errors.append(f"{name} missing user/PID namespace isolation")
        if phase in {"blank", "gpu"} and role == "gpu-process":
            if not any(lib.endswith("/libvulkan_virtio.so") for lib in p["libraries"]):
                errors.append(f"{name} no Venus ICD mapped")
        group = role if role in {"zed", "niri"} else "chromium"
        usage = totals.setdefault(group, {"rss_kib": 0, "pss_kib": 0})
        for field in ("Rss", "Pss"):
            key = field.lower() + "_kib"
            p[key] = int(fields[field].split()[0])
            usage[key] += p[key]
    sample["totals"] = totals
    if phase != "exit":
        missing = {"browser", "renderer", "gpu-process", "niri", "zed"} - roles
        if missing:
            errors.append(f"{phase} missing roles {sorted(missing)}")
        if (set(sample["display"]) != {"WAYLAND_DISPLAY=wayland-1", "XDG_RUNTIME_DIR=/run/user/1000"}
                or not sample["wayland"]):
            errors.append(f"{phase} unexpected display or missing Wayland socket")
        if browser and (browser["exe"] != "/usr/lib/chromium/chrome"
                        or "--remote-debugging-pipe" not in browser["flags"]):
            errors.append(f"{phase} unexpected Chromium executable or debug transport")
    return roles


def verify(log, gpu=True):
    audit = json.loads(log.with_name("audit.json").read_text())
    samples = []
    errors = []
    roles = set()
    for line in log.read_text(errors="replace").splitlines():
        if line.startswith("BROWSER-SAMPLE "):
            try:
                sample = json.loads(line.removeprefix("BROWSER-SAMPLE "))
                samples.append(sample)
                roles.update(inspect(sample, errors))
            except (KeyError, ValueError, TypeError, IndexError) as exc:
                errors.append(f"Incomplete /proc evidence: {exc}")
    expected = ["blank", "gpu", "exit"] if gpu else ["blank", "exit"]
    if [sample.get("phase") for sample in samples] != expected:
        errors.append(f"Expected samples {expected}")
    if "network" not in roles:
        errors.append("Network service not observed")
    mapped = {lib for sample in samples for p in sample["processes"] for lib in p["libraries"]}
    for name in sorted(mapped - audit["elf"].keys()):
        errors.append(f"Mapped library absent from the audited ELF inventory: {name}")
    path = log.with_name(log.stem + "-processes.json")
    path.write_text(json.dumps({"image_sha256": audit["sha256"], "samples": samples, "errors": errors}, indent=2))
    if errors:
        raise RuntimeError(f"See {path}: {errors[:4]}")

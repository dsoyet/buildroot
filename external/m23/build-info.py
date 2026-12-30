"""Record sources used by the clean Buildroot and driver builds."""

import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess

downloads = Path("dl")
images = Path("out/images")
extra = Path("out/legal-info/extras")
extra.mkdir(exist_ok=True)
sources = {
    "buildroot-2026.11.tar.xz": "https://buildroot.org/downloads/buildroot-2026.11.tar.xz",
    "linux/linux-6.18.7.tar.xz": "https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.7.tar.xz",
}
for package in json.loads((images / "packages.json").read_text()).values():
    for item in package.get("downloads", []):
        name = item["source"]
        key = f"{package['dl_dir']}/{name}"
        # show-info also lists Buildroot mirrors, downloader methods and options.
        url = item["uris"][0].split("|", 1)[-1].split("+", 1)[-1]
        if url.startswith(("http://", "https://", "ftp://")):
            sources[key] = f"{url}/{name}"

# The following sources were checked by the corresponding driver recipes.
for folder, url in [
    ("m8", "https://www.alsa-project.org/files/pub/lib/alsa-lib-1.2.16.1.tar.bz2"),
    ("m10/network", "https://github.com/thom311/libnl/releases/download/libnl3_12_0/libnl-3.12.0.tar.gz"),
    ("m10/network", "https://sources.buildroot.net/wpa_supplicant/wpa_supplicant-2.12.tar.gz"),
    ("m11", "https://sources.buildroot.net/libva/libva-2.24.1.tar.gz"),
    ("m11", "https://sources.buildroot.net/intel-gmmlib/intel-gmmlib-22.10.2.tar.gz"),
    ("m11", "https://sources.buildroot.net/intel-mediadriver/intel-media-26.4.3.tar.gz"),
]:
    name = url.rsplit("/", 1)[1]
    key = f"extras/{name}"
    if not (downloads / key).exists():
        shutil.copyfile(Path(folder, name), downloads / key)
    shutil.copyfile(downloads / key, extra / name)
    directory = Path(folder, name.split(".tar.")[0])
    licenses = extra.parent / "licenses" / directory.name
    licenses.mkdir(exist_ok=True)
    for text in ("LICENSE.md", "COPYING", "README"):
        if (directory / text).is_file():
            shutil.copyfile(directory / text, licenses / text)
    if not any(licenses.iterdir()):
        raise ValueError(f"Missing license for {name}")
    sources[key] = url
for line in Path("repo/external/m10/graphics.sha256").read_text().splitlines():
    _, path = line.split()
    sources[f"debian/{Path(path).name}"] = f"https://mirrors.ustc.edu.cn/debian/{path}"

with (images / "sources.sha256").open("w") as sums, (images / "sources.tsv").open("w") as urls:
    for name, url in sorted(sources.items()):
        with (downloads / name).open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        sums.write(f"{digest}  {name}\n")
        urls.write(f"{digest}\t{name}\t{url}\n")

with (images / "host.txt").open("w") as output:
    print(platform.freedesktop_os_release()["PRETTY_NAME"], platform.release(), file=output, flush=True)
    subprocess.run(["dpkg-query", "-W"], stdout=output, check=True)
    extra_packages = Path("host-deps/deb.sha256")
    if extra_packages.is_file():
        output.write("Additional Debian trixie packages (verified apt downloads)\n")
        output.write(extra_packages.read_text())

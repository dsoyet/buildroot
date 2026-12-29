//! Root owns both the state and content store. Only records in an explicitly
//! adopted UX release can be replaced. Home, secrets and mutable state have no records.
use super::{Result, check, hex, output, run};
use std::collections::BTreeMap;
use std::ffi::{CString, c_char};
use std::fs::{self, File, OpenOptions, Permissions};
use std::io::{Read, Write};
use std::os::unix::fs::{DirBuilderExt, MetadataExt, OpenOptionsExt, PermissionsExt};
use std::path::{Path, PathBuf};
use std::process::Command;

const DISK: &str = "/sys/class/block/nvme0n1";
const ROOT: &str = "ce20d5cf-ac56-402d-b46a-7c7953a1a602";
const ESP: &str = "7d25cbf4-682c-4b77-af05-6e288761c630";
const EFI: &str = "boot/EFI/Linux/buildroot.efi";
const STORE: &str = "/var/lib/ux";
const MODULES: &str = "usr/lib/modules/6.18.7/";
const LIMIT: u64 = 1024 * 1024 * 1024;

#[link(name = "crypto")]
unsafe extern "C" {
    fn SHA256(data: *const u8, len: usize, out: *mut u8) -> *mut u8;
    // x86_64 glibc statvfs starts with bsize, frsize, blocks, bfree, bavail.
    fn statvfs(path: *const c_char, stat: *mut u64) -> i32;
    fn getxattr(path: *const c_char, name: *const c_char, value: *mut u8, size: usize) -> isize;
    fn listxattr(path: *const c_char, list: *mut u8, size: usize) -> isize;
}

fn sha(data: &[u8]) -> String {
    let mut digest = [0; 32];
    let ptr = unsafe { SHA256(data.as_ptr(), data.len(), digest.as_mut_ptr()) };
    assert!(!ptr.is_null());
    digest.iter().map(|n| format!("{n:02x}")).collect()
}

fn space(path: &str, need: u64) -> Result {
    let cpath = CString::new(path)?;
    let mut stat = [0u64; 16];
    check(
        unsafe { statvfs(cpath.as_ptr(), stat.as_mut_ptr()) } == 0
            && stat[1].saturating_mul(stat[4]) > need,
        &format!("Insufficient space on {path}"),
    )
}

fn read(path: impl AsRef<Path>) -> Result<String> {
    Ok(fs::read_to_string(path)?.trim().to_string())
}

fn checked(path: impl AsRef<Path>, hash: &str) -> Result<Vec<u8>> {
    // Use one descriptor even when an operator imports a desktop-owned export.
    let path = path.as_ref();
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(0x20000 | 0x800)
        .open(path)?;
    let meta = file.metadata()?;
    check(
        meta.is_file() && meta.mode() & 0o6022 == 0 && meta.len() <= LIMIT,
        "Invalid artifact metadata",
    )?;
    let mut data = Vec::new();
    file.take(LIMIT + 1).read_to_end(&mut data)?;
    check(
        data.len() as u64 == meta.len() && sha(&data) == hash,
        &format!("SHA-256 mismatch: {}", path.display()),
    )?;
    Ok(data)
}

fn atomic(dest: &Path, data: &[u8], mode: u32, fat: bool) -> Result {
    let tmp = dest.with_file_name(format!(
        ".{}.ux-new",
        dest.file_name().unwrap().to_string_lossy()
    ));
    let mut file = OpenOptions::new()
        .create_new(true)
        .write(true)
        .mode(0o600)
        .open(&tmp)?;
    file.write_all(data)?;
    if !fat {
        file.set_permissions(Permissions::from_mode(mode))?;
    }
    file.sync_all()?;
    drop(file);
    check(
        sha(&fs::read(&tmp)?) == sha(data),
        "Staging verification failed",
    )?;
    fs::rename(tmp, dest)?;
    File::open(dest.parent().unwrap())?.sync_all()?;
    Ok(())
}

#[derive(Clone, PartialEq)]
struct Entry {
    value: String,
    mode: u32, // zero is an immutable symlink
}

struct Release<'a> {
    revision: &'a str,
    base: Option<&'a str>,
    files: BTreeMap<&'a str, Entry>,
    payload: BTreeMap<&'a str, &'a [u8]>,
}

fn parse(data: &[u8]) -> Result<Release<'_>> {
    let end = data
        .windows(2)
        .position(|p| p == b"\n\n")
        .ok_or("Missing manifest")?;
    check(end <= 1024 * 1024, "Oversize manifest")?;
    let mut bytes = &data[end + 2..];
    let mut lines = std::str::from_utf8(&data[..end])?.lines();
    let mut header = lines.next().ok_or("Missing profile")?.split(' ');
    check(header.next() == Some("UX5406SA"), "Wrong profile")?;
    let revision = header.next().ok_or("Missing Git revision")?;
    let base = header.next();
    check(
        hex(revision, 40) && base.is_none_or(|s| hex(s, 64)) && header.next().is_none(),
        "Invalid source version",
    )?;
    let mut files = BTreeMap::new();
    let mut payload = BTreeMap::new();
    for line in lines {
        let fields: Vec<_> = line.split(' ').collect();
        check(matches!(fields.len(), 3 | 4), "Invalid record")?;
        let (value, kind, name) = (fields[0], fields[1], fields[2]);
        check(
            (name.starts_with("usr/bin/")
                || name.starts_with("usr/lib/")
                || matches!(name, "etc/niri.kdl" | EFI))
                && name
                    .bytes()
                    .all(|c| c.is_ascii_alphanumeric() || b"/@_.+-".contains(&c))
                && name.split('/').all(|p| !matches!(p, "." | ".." | "")),
            "Invalid system path",
        )?;
        let mode = match kind {
            "644" | "755" if hex(value, 64) => u32::from_str_radix(kind, 8)?,
            "link" if !value.trim_start_matches("../").contains('/') => 0,
            _ => return Err("Invalid system permissions or hash".into()),
        };
        if fields.len() == 4 {
            let size = fields[3].parse()?;
            check(
                base.is_some() && mode != 0 && size <= bytes.len(),
                "Invalid payload",
            )?;
            let (file, rest) = bytes.split_at(size);
            check(sha(file) == value, "Corrupt payload")?;
            payload.insert(name, file);
            bytes = rest;
        }
        check(
            files
                .insert(
                    name,
                    Entry {
                        value: value.into(),
                        mode,
                    },
                )
                .is_none(),
            "Duplicate entry",
        )?;
    }
    check(
        bytes.is_empty()
            && [
                EFI,
                "usr/bin/busybox",
                "usr/bin/os",
                "usr/lib/os-release",
                "usr/lib/modules/6.18.7/modules.dep",
            ]
            .iter()
            .all(|name| files.contains_key(name))
            && files["usr/bin/busybox"].mode == 0o755,
        "Incomplete UX release",
    )?;
    Ok(Release {
        revision,
        base,
        files,
        payload,
    })
}

pub fn verify_export(path: &Path, rev: &str, hash: &str) -> Result {
    let data = checked(path, hash)?;
    let release = parse(&data)?;
    check(
        release.revision == rev && release.base.is_some(),
        "Export source mismatch",
    )?;
    for name in release.payload.keys() {
        println!("Verified /{name}");
    }
    Ok(())
}

fn object(hash: &str) -> PathBuf {
    Path::new(STORE).join(hash)
}

fn remember(bytes: &[u8]) -> Result<String> {
    let hash = sha(bytes);
    let path = object(&hash);
    if path.try_exists()? {
        checked(&path, &hash)?;
    } else {
        atomic(&path, bytes, 0o600, false)?;
    }
    Ok(hash)
}

fn manifest(release: &Release) -> String {
    let mut data = format!("UX5406SA {}\n", release.revision);
    for (name, entry) in &release.files {
        let mode = if entry.mode == 0 {
            "link".to_owned()
        } else {
            format!("{:o}", entry.mode)
        };
        data.push_str(&format!("{} {mode} {name}\n", entry.value));
    }
    data.push('\n');
    data
}

fn live(name: &str, entry: &Entry, save: bool) -> Result {
    let path = Path::new("/").join(name);
    let dir = path.parent().unwrap();
    let meta = path.symlink_metadata()?;
    check(
        dir.canonicalize()? == dir && meta.uid() == 0 && meta.gid() == 0,
        name,
    )?;
    if entry.mode == 0 {
        return check(
            meta.is_symlink() && path.read_link()? == Path::new(&entry.value),
            name,
        );
    }
    let mode = meta.mode() & 0o7777;
    check(
        meta.is_file()
            && if name == EFI {
                matches!(mode, 0o600 | 0o700)
            } else {
                mode == entry.mode
            },
        &format!("File mode: {name}"),
    )?;
    if name != EFI {
        let cpath = CString::new(path.as_os_str().as_encoded_bytes())?;
        let rc = unsafe {
            getxattr(
                cpath.as_ptr(),
                c"security.capability".as_ptr(),
                std::ptr::null_mut(),
                0,
            )
        };
        let error = std::io::Error::last_os_error();
        check(rc == -1, &format!("File capabilities on {name}"))?;
        match error.raw_os_error() {
            Some(61) => (), // ENODATA
            Some(95) if meta.dev() == fs::metadata("/")?.dev() => {
                // M10's ext4 omits CONFIG_EXT4_FS_SECURITY. Check the visible
                // attribute names too, and retain the full host archive audit.
                let mut keys = [0u8; 4096];
                let n = unsafe { listxattr(cpath.as_ptr(), keys.as_mut_ptr(), keys.len()) };
                check(
                    n >= 0
                        && !keys[..n as usize]
                            .split(|b| *b == 0)
                            .any(|key| key == b"security.capability"),
                    name,
                )?;
            }
            _ => return Err(format!("Cannot inspect {name}: {error}").into()),
        }
    }
    let bytes = checked(&path, &entry.value)?;
    if save {
        remember(&bytes)?;
    }
    Ok(())
}

struct Boot;
impl Drop for Boot {
    fn drop(&mut self) {
        if let Err(e) = run(Command::new("umount").arg("/boot")) {
            eprintln!("Check ESP mount: {e}");
        }
    }
}

fn target() -> Result<Boot> {
    check(
        read("/sys/class/dmi/id/product_name")? == "ASUS Zenbook S 14 UX5406SA_UX5406SA"
            && read(format!("{DISK}/device/serial"))? == "S676NL0W386565"
            && read(format!("{DISK}/device/model"))? == "SAMSUNG MZVL21T0HCLR-00B00",
        "Device mismatch",
    )?;
    for (number, uuid) in [(5, ROOT), (1, ESP)] {
        check(
            read(format!("{DISK}p{number}/uevent"))?
                .lines()
                .any(|l| l == format!("PARTUUID={uuid}")),
            "PARTUUID mismatch",
        )?;
    }
    let mounts = read("/proc/self/mountinfo")?;
    let root = read(format!("{DISK}p5/dev"))?;
    let esp = read(format!("{DISK}p1/dev"))?;
    check(
        mounts
            .lines()
            .any(|l| l.contains(&format!(" {root} / / rw,")) && l.contains(" - ext4 "))
            && !mounts.contains(&format!(" {esp} "))
            && !mounts.contains(" /boot ")
            && read("/proc/cmdline")?
                .split_whitespace()
                .any(|p| p == format!("root=PARTUUID={ROOT}"))
            && read("/etc/os-release")?
                .lines()
                .any(|l| l == "ID=buildroot")
            && output(Command::new("uname").arg("-r"))? == "6.18.7",
        "Unexpected system or mount",
    )?;
    run(Command::new("systemctl").args(["is-active", "--quiet", "niri.service"]))?;
    run(Command::new("/usr/bin/sshd").arg("-t"))?;
    for dir in ["/var/lib", "/boot", "/usr/bin", "/usr/lib"] {
        let path = Path::new(dir);
        check(
            path.canonicalize()? == path && path.metadata()?.dev() == fs::metadata("/")?.dev(),
            dir,
        )?;
    }
    run(Command::new("mount").args([
        "-t",
        "vfat",
        "-o",
        "ro,umask=0077,nosuid,nodev,noexec",
        "/dev/nvme0n1p1",
        "/boot",
    ]))?;
    let boot = Boot;
    check(
        read("/proc/self/mountinfo")?
            .lines()
            .any(|l| l.contains(&format!(" {esp} / /boot ro,")) && l.contains(" - vfat ")),
        "Unexpected ESP mount",
    )?;
    Ok(boot)
}

// Compare embedded UKI inputs. PE timestamps and padding alone must never
// cause an EFI write, even if a newly assembled image has a different hash.
fn sections(data: &[u8]) -> Result<BTreeMap<&[u8], &[u8]>> {
    let word = |i: usize| -> Result<usize> {
        Ok(u32::from_le_bytes(data.get(i..i + 4).ok_or("Truncated PE")?.try_into()?) as usize)
    };
    let pe = word(60)?;
    check(word(pe)? == 0x4550, "Not a PE image")?;
    let count = word(pe + 4)? >> 16;
    let start = pe + 24 + (word(pe + 20)? & 0xffff);
    let mut result = BTreeMap::new();
    for i in 0..count {
        let off = start + i * 40;
        let name = data.get(off..off + 8).ok_or("Truncated section")?;
        let name = &name[..name.iter().position(|&c| c == 0).unwrap_or(8)];
        if matches!(
            name,
            b".linux" | b".initrd" | b".osrel" | b".cmdline" | b".uname"
        ) {
            let addr = word(off + 20)?;
            let len = word(off + 8)?;
            check(len > 0 && len <= word(off + 16)?, "Invalid PE section size")?;
            result.insert(name, data.get(addr..addr + len).ok_or("Truncated UKI")?);
        }
    }
    check(
        result.len() == 5
            && result[b".uname".as_slice()].starts_with(b"6.18.7")
            && result[b".cmdline".as_slice()]
                .starts_with(format!("root=PARTUUID={ROOT} ").as_bytes()),
        "Wrong UKI profile",
    )?;
    Ok(result)
}

fn apply(old: &Release, new: &Release, state: &str) -> Result {
    check(
        old.files.keys().eq(new.files.keys())
            && old.files["usr/bin/busybox"] == new.files["usr/bin/busybox"],
        "Managed paths or BusyBox changed",
    )?;
    let changed: Vec<_> = new
        .files
        .iter()
        .filter(|(n, f)| old.files[*n] != **f)
        .collect();
    check(!changed.is_empty(), "No system changes")?;
    let boot = old.files[EFI] != new.files[EFI];
    let mut reload = false;
    let mut system = boot;
    let mut size = 0;
    for (name, entry) in &changed {
        check(
            entry.mode != 0 && old.files[**name].mode != 0,
            "Links are immutable",
        )?;
        let path = object(&entry.value);
        let data = checked(&path, &entry.value)?;
        size += data.len() as u64;
        match **name {
            EFI => {
                let previous = checked(object(&old.files[EFI].value), &old.files[EFI].value)?;
                check(
                    sections(&previous)? != sections(&data)?,
                    "UKI inputs unchanged",
                )?;
                space("/boot", (previous.len() + data.len()) as u64)?;
            }
            "etc/niri.kdl" => run(Command::new("niri")
                .args(["validate", "--config"])
                .arg(path))?,
            n if n.starts_with("usr/lib/systemd/system/") => reload = true,
            n if n.starts_with(MODULES)
                || n.starts_with("usr/lib/udev/")
                || n == "usr/lib/os-release" =>
            {
                system = true
            }
            _ => (),
        }
    }
    space("/", size + 32 * 1024 * 1024)?;
    // Mark the transaction before the first rename. Any later failure leaves
    // both manifests and all checked objects available to Live recovery.
    atomic(&object("pending"), state.as_bytes(), 0o600, false)?;
    for (&name, entry) in changed {
        if name != EFI {
            let path = Path::new("/").join(name);
            atomic(
                &path,
                &checked(object(&entry.value), &entry.value)?,
                entry.mode,
                false,
            )?;
            live(name, entry, false)?;
            println!("Replaced /{name}");
        }
    }
    if boot {
        run(Command::new("mount").args([
            "-o",
            "remount,rw,umask=0077,nosuid,nodev,noexec",
            "/boot",
        ]))?;
        for (dest, entry) in [
            ("buildroot-previous.efi", &old.files[EFI]),
            ("buildroot.efi", &new.files[EFI]),
        ] {
            let path = Path::new("/boot/EFI/Linux").join(dest);
            atomic(
                &path,
                &checked(object(&entry.value), &entry.value)?,
                0o600,
                true,
            )?;
            checked(path, &entry.value)?;
        }
    }
    if reload {
        run(Command::new("systemctl").arg("daemon-reload"))?;
        println!("Restart the affected units after saving work.");
    }
    if system {
        println!("System restart required. Confirm the existing Buildroot BootNext entry first.");
    } else {
        println!("Changes take effect on next launch. Reopen affected applications.");
    }
    run(Command::new("/usr/bin/sshd").arg("-t"))?;
    fs::rename(object("pending"), object("state"))?;
    File::open(STORE)?.sync_all()?;
    Ok(())
}

// Both CS64 and the local installer must claim this directory before
// checking mounts. A killed installer leaves the guard for inspection.
const DEPLOY: &str = "/run/ux-deploy";
struct Deployment;

impl Deployment {
    fn claim() -> Result<Self> {
        fs::DirBuilder::new().mode(0o700).create(DEPLOY)?;
        Ok(Self)
    }
}

impl Drop for Deployment {
    fn drop(&mut self) {
        if let Err(e) = fs::remove_dir(DEPLOY) {
            eprintln!("Check {DEPLOY}: {e}");
        }
    }
}

pub fn install(input: Option<(&str, &str, Option<&str>)>) -> Result {
    let _deploy = if matches!(input, Some((_, _, None))) {
        // The CS64 controller holds the directory throughout adoption.
        check(Path::new(DEPLOY).is_dir(), "Missing deployment guard")?;
        None
    } else {
        Some(Deployment::claim()?)
    };
    let lock = OpenOptions::new()
        .write(true)
        .create(true)
        .truncate(false)
        .mode(0o600)
        .open("/run/ux.lock")?;
    lock.try_lock().map_err(|_| "Update already in progress")?;
    let _boot = target()?;
    if !Path::new(STORE).try_exists()? {
        fs::DirBuilder::new().mode(0o700).create(STORE)?;
    }
    let meta = fs::symlink_metadata(STORE)?;
    check(
        meta.is_dir()
            && meta.uid() == 0
            && meta.mode() & 0o7777 == 0o700
            && meta.dev() == fs::metadata("/")?.dev(),
        STORE,
    )?;
    check(
        !object("pending").try_exists()?,
        "Incomplete update. Inspect /var/lib/ux/pending before recovery",
    )?;
    let state = object("state");
    if let Some((path, hash, None)) = input {
        let data = checked(path, hash)?;
        let initial = parse(&data)?;
        check(
            initial.base.is_none() && manifest(&initial).as_bytes() == data,
            "Expected an integrated manifest",
        )?;
        let mut space_needed = 32 * 1024 * 1024;
        for (name, entry) in &initial.files {
            if entry.mode != 0 && !object(&entry.value).try_exists()? {
                space_needed += fs::metadata(format!("/{name}"))?.len();
            }
        }
        space("/", space_needed)?;
        for (name, entry) in &initial.files {
            live(name, entry, true)?;
        }
        let current = remember(&data)?;
        let previous = if state.try_exists()? {
            let line = read(&state)?;
            let (_, id, prev) = ids(&line)?;
            if id == current || parse(&checked(object(id), id)?)?.files == initial.files {
                prev.to_owned()
            } else {
                id.to_owned()
            }
        } else {
            current.clone()
        };
        atomic(
            &state,
            format!("{current} {current} {previous}\n").as_bytes(),
            0o600,
            false,
        )?;
        println!("Adopted {} ({current})", initial.revision);
        return Ok(());
    }
    let line = read(&state)?;
    let (base, current, previous) = ids(&line)?;
    let installed = checked(object(current), current)?;
    let old = parse(&installed)?;
    for (name, entry) in &old.files {
        live(name, entry, true)?;
    }
    let next = if let Some((path, hash, Some(rev))) = input {
        let data = checked(path, hash)?;
        let update = parse(&data)?;
        check(
            update.base == Some(base) && update.revision == rev && rev != old.revision,
            "Wrong source version or integrated baseline",
        )?;
        let pinned = checked(object(base), base)?;
        let origin = parse(&pinned)?;
        check(
            update.files.keys().eq(origin.files.keys()),
            "Unrecognized file set",
        )?;
        space("/", 32 * 1024 * 1024 + data.len() as u64)?;
        for (name, entry) in &update.files {
            check(
                (origin.files[name] != *entry) == update.payload.contains_key(name),
                "Manifest and changed files disagree",
            )?;
        }
        for bytes in update.payload.values() {
            remember(bytes)?;
        }
        remember(manifest(&update).as_bytes())?
    } else {
        check(previous != current, "No previous release")?;
        previous.to_owned()
    };
    let bytes = checked(object(&next), &next)?;
    let new = parse(&bytes)?;
    println!("UX5406SA {} -> {}", old.revision, new.revision);
    apply(&old, &new, &format!("{base} {next} {current}\n"))
}

fn ids(line: &str) -> Result<(&str, &str, &str)> {
    let ids: Vec<_> = line.split(' ').collect();
    check(
        ids.len() == 3 && ids.iter().all(|id| hex(id, 64)),
        "Invalid local release state",
    )?;
    Ok((ids[0], ids[1], ids[2]))
}

// Only an explicit operator command may arm the existing, measured firmware entry.
pub fn boot_next() -> Result {
    let _deploy = Deployment::claim()?;
    let _boot = target()?;
    check(!object("pending").try_exists()?, "Incomplete deployment")?;
    let state = read(object("state"))?;
    let (_, current, _) = ids(&state)?;
    let data = checked(object(current), current)?;
    let release = parse(&data)?;
    for (name, entry) in &release.files {
        if *name == EFI || name.starts_with(MODULES) {
            live(name, entry, false)?;
        }
    }
    let dir = "/sys/firmware/efi/efivars";
    let var =
        |name: &str| Path::new(dir).join(format!("{name}-8be4df61-93ca-11d2-aa0d-00e098032b8c"));
    check(
        !read("/proc/self/mountinfo")?.contains(&format!(" {dir} ")),
        "Unexpected efivarfs mount",
    )?;
    run(Command::new("mount").args([
        "-t",
        "efivarfs",
        "-o",
        "nosuid,nodev,noexec",
        "efivarfs",
        dir,
    ]))?;
    let result = (|| -> Result {
        // Boot0001 includes the GPT identifier of p1 and the full Buildroot loader path.
        check(
            sha(&fs::read(var("Boot0001"))?)
                == "f3999670143964f8699f26585e4653dceba2e6de9e6708c1ebaf01d8e0ffb8db",
            "Unexpected Boot0001",
        )?;
        let order = fs::read(var("BootOrder"))?;
        let next = var("BootNext");
        let bytes = [7, 0, 0, 0, 1, 0];
        File::create_new(&next)?.write_all(&bytes)?;
        check(
            fs::read(next)? == bytes && fs::read(var("BootOrder"))? == order,
            "Check firmware variables",
        )?;
        println!("BootNext 0001 verified. No reboot requested.");
        Ok(())
    })();
    run(Command::new("umount").arg(dir))?;
    result
}

//! Root-only transactions. The desktop can supply a public image and a
//! confirmed digest, never a writable destination, helper or shell command.
use super::{Result, check, hex, output, run};
use std::ffi::c_char;
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Seek, SeekFrom};
use std::os::unix::fs::{DirBuilderExt, FileExt, MetadataExt, OpenOptionsExt};
use std::path::Path;
use std::process::Command;

const HELPER: &str = "/usr/libexec/m18";
const CURRENT: &str = "/boot/EFI/Linux/buildroot.efi";
const PREVIOUS: &str = "/boot/EFI/Linux/buildroot-previous.efi";
const TEMP: &str = "/boot/EFI/Linux/.buildroot-new";
const WORK: &str = "/tmp/.m18-maintenance";
const GENERIC: &str = "/tmp/.m18-maintenance/generic.efi";
const NEXT: &str = "/tmp/.m18-maintenance/next.efi";
const LIMIT: u64 = u32::MAX as u64;
pub const WARNING: &str =
    "Rollback also restores previous configuration and user data. /data is unaffected.";

pub enum Action<'a> {
    Save,
    Update(&'a str, &'a str, &'a str),
    Rollback,
}

#[link(name = "crypto")]
unsafe extern "C" {
    fn SHA256_Init(ctx: *mut u64) -> i32;
    fn SHA256_Update(ctx: *mut u64, bytes: *const u8, len: usize) -> i32;
    fn SHA256_Final(out: *mut u8, ctx: *mut u64) -> i32;
    fn statvfs(path: *const c_char, stat: *mut u64) -> i32;
}

fn digest(path: &Path) -> Result<String> {
    let mut file = artifact(path)?;
    let mut out = [0; 32];
    let mut buf = vec![0; 1024 * 1024];
    // SHA256_CTX is 112 bytes in the target's OpenSSL ABI.
    let mut ctx = [0u64; 16];
    unsafe {
        check(SHA256_Init(ctx.as_mut_ptr()) == 1, "SHA256 init failed")?;
        loop {
            let n = file.read(&mut buf)?;
            if n == 0 {
                break;
            }
            check(
                SHA256_Update(ctx.as_mut_ptr(), buf.as_ptr(), n) == 1,
                "SHA256 update failed",
            )?;
        }
        check(
            SHA256_Final(out.as_mut_ptr(), ctx.as_mut_ptr()) == 1,
            "SHA256 final failed",
        )?;
    }
    Ok(out.iter().map(|n| format!("{n:02x}")).collect())
}

fn artifact(path: &Path) -> Result<File> {
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(0x20000 | 0x800)
        .open(path)?;
    let meta = file.metadata()?;
    check(
        meta.is_file()
            && matches!(meta.uid(), 0 | 1000)
            && meta.mode() & 0o6022 == 0
            && (1..=LIMIT).contains(&meta.len()),
        "Invalid UKI permissions or size",
    )?;
    Ok(file)
}

fn space(need: u64) -> Result {
    let mut stat = [0u64; 16];
    check(
        unsafe { statvfs(c"/boot".as_ptr(), stat.as_mut_ptr()) } == 0
            && stat[1].saturating_mul(stat[4]) > need + 1024 * 1024,
        "Insufficient ESP space",
    )
}

fn read(path: impl AsRef<Path>) -> Result<String> {
    Ok(fs::read_to_string(path)?.trim().to_owned())
}

fn cmdline(path: &Path) -> Result<String> {
    let mut file = artifact(path)?;
    let mut offset = [0; 4];
    file.read_exact_at(&mut offset, 60)?;
    file.seek(SeekFrom::Start(u32::from_le_bytes(offset) as u64))?;
    let mut pe = [0; 24];
    file.read_exact(&mut pe)?;
    check(pe.starts_with(b"PE\0\0"), "Bad PE signature")?;
    file.seek(SeekFrom::Current(
        u16::from_le_bytes(pe[20..22].try_into()?) as i64,
    ))?;
    for _ in 0..u16::from_le_bytes(pe[6..8].try_into()?) {
        let mut h = [0; 40];
        file.read_exact(&mut h)?;
        if h.starts_with(b".cmdline") {
            let len = u32::from_le_bytes(h[8..12].try_into()?);
            check(len < 4096, "Oversize UKI command line")?;
            let mut args = vec![0; len as usize];
            file.read_exact_at(&mut args, u32::from_le_bytes(h[20..24].try_into()?) as u64)?;
            return Ok(String::from_utf8(args)?.trim_end_matches('\0').to_owned());
        }
    }
    Err("Missing UKI command line".into())
}

fn field<'a>(line: &'a str, key: &str) -> Result<&'a str> {
    let mut fields = line
        .split_ascii_whitespace()
        .filter_map(|s| s.strip_prefix(key));
    let value = fields.next().ok_or("Missing UKI metadata")?;
    check(fields.next().is_none(), "Duplicate UKI metadata")?;
    Ok(value)
}

fn verify(path: &Path) -> Result<String> {
    let line = cmdline(path)?;
    let id = output(Command::new(HELPER).arg("verify").arg(path))?;
    check(
        !id.is_empty()
            && field(&line, "m18.id=")? == id
            && field(&line, "m18.profile=")? == read("/usr/lib/m18-profile")?
            && hex(field(&line, "m18.rev=")?, 40),
        "Wrong UKI profile, version or identity",
    )?;
    Ok(id)
}

pub fn verify_export(path: &Path, rev: &str, hash: &str) -> Result {
    check(
        hex(rev, 40) && hex(hash, 64) && digest(path)? == hash,
        "Invalid public UKI hash or revision",
    )?;
    verify(path)?;
    let line = cmdline(path)?;
    check(
        field(&line, "m18.rev=")? == rev && field(&line, "m18.kind=")? == "public",
        "Expected public UKI of the requested revision",
    )
}

struct Boot;
impl Drop for Boot {
    fn drop(&mut self) {
        if let Err(e) = run(Command::new("/usr/bin/umount").arg("/boot")) {
            eprintln!("Check ESP mount: {e}");
        }
    }
}

fn target() -> Result<Boot> {
    let dev = match read("/usr/lib/m18-profile")?.as_str() {
        "ux" => {
            let disk = "/sys/class/block/nvme0n1";
            check(
                read("/sys/class/dmi/id/product_name")? == "ASUS Zenbook S 14 UX5406SA_UX5406SA"
                    && read(format!("{disk}/device/serial"))? == "S676NL0W386565"
                    && read(format!("{disk}/device/model"))? == "SAMSUNG MZVL21T0HCLR-00B00",
                "Wrong device",
            )?;
            for (n, uuid) in [
                (5, "ce20d5cf-ac56-402d-b46a-7c7953a1a602"),
                (1, "7d25cbf4-682c-4b77-af05-6e288761c630"),
            ] {
                check(
                    read(format!("{disk}p{n}/uevent"))?
                        .lines()
                        .any(|s| s == format!("PARTUUID={uuid}")),
                    "Wrong partition",
                )?;
            }
            "nvme0n1p1"
        }
        "qemu" => {
            check(
                read("/sys/class/block/vda/serial")? == "m18-esp",
                "Wrong VM disk",
            )?;
            let mut label = [0; 11];
            File::open("/dev/vda1")?.read_exact_at(&mut label, 71)?;
            check(&label == b"M18ESP     ", "Wrong VM ESP label")?;
            "vda1"
        }
        _ => return Err("Unsupported profile".into()),
    };
    let mounts = read("/proc/self/mountinfo")?;
    let esp = read(format!("/sys/class/block/{dev}/dev"))?;
    check(
        mounts.lines().any(|s| {
            s.split_whitespace().nth(4) == Some("/")
                && s.split_whitespace()
                    .nth(5)
                    .is_some_and(|opts| opts.split(',').any(|v| v == "rw"))
                && ["tmpfs", "rootfs", "ramfs"]
                    .iter()
                    .any(|t| s.contains(&format!(" - {t} ")))
        }) && !mounts.contains(&format!(" {esp} "))
            && !mounts.contains(" /boot ")
            && Path::new("/boot").canonicalize()? == Path::new("/boot")
            && read("/etc/os-release")?
                .lines()
                .any(|s| s == "ID=buildroot")
            && read("/proc/sys/kernel/osrelease")?.starts_with("6.18.")
            && Path::new("/sys/firmware/efi").is_dir(),
        "Unexpected boot system or mounts",
    )?;
    run(Command::new("/usr/bin/mount").args([
        "-t",
        "vfat",
        "-o",
        "ro,umask=0077,nosuid,nodev,noexec",
        &format!("/dev/{dev}"),
        "/boot",
    ]))?;
    let boot = Boot;
    check(
        read("/proc/self/mountinfo")?
            .lines()
            .any(|s| s.contains(&format!(" {esp} / /boot ro,")) && s.contains(" - vfat ")),
        "Wrong ESP mount",
    )?;
    Ok(boot)
}

struct Guard(&'static str);
impl Guard {
    fn claim(path: &'static str) -> Result<Self> {
        fs::DirBuilder::new().mode(0o700).create(path)?;
        Ok(Self(path))
    }
}
impl Drop for Guard {
    fn drop(&mut self) {
        if self.0 == WORK {
            for path in [GENERIC, NEXT] {
                let _ = fs::remove_file(path);
            }
        }
        if let Err(e) = fs::remove_dir(self.0) {
            eprintln!("Inspect {}: {e}", self.0);
        }
    }
}

fn copy(source: &str, dest: &str) -> Result {
    let mut src = artifact(Path::new(source))?;
    let mut dst = OpenOptions::new()
        .create_new(true)
        .write(true)
        .mode(0o600)
        .open(dest)?;
    let size = std::io::copy(&mut src.by_ref().take(LIMIT + 1), &mut dst)?;
    check(
        size <= LIMIT && size == src.metadata()?.len(),
        "Source length changed",
    )?;
    dst.sync_all()?;
    Ok(())
}

fn rename(src: &str, dest: &str) -> Result {
    fs::rename(src, dest)?;
    File::open("/boot/EFI/Linux")?.sync_all()?;
    Ok(())
}

fn stage(source: &str, expected: &str) -> Result {
    copy(source, TEMP)?;
    check(
        digest(Path::new(TEMP))? == expected,
        "ESP copy failed SHA-256 verification",
    )
}

pub fn install(action: Action<'_>) -> Result {
    let _deploy = Guard::claim("/run/ux-deploy")?;
    let lock = OpenOptions::new()
        .write(true)
        .create(true)
        .truncate(false)
        .mode(0o600)
        .open("/run/ux.lock")?;
    lock.try_lock()
        .map_err(|_| "Maintenance already in progress")?;
    let _boot = target()?;
    let _work = Guard::claim(WORK)?;
    check(
        !Path::new(TEMP).try_exists()?,
        "Inspect incomplete ESP transaction before continuing",
    )?;
    let current = Path::new(CURRENT);
    let old_id = verify(current)?;
    let old_hash = digest(current)?;
    let old_size = fs::metadata(current)?.len();
    space(old_size)?;
    let mut helper = Command::new(HELPER);
    let next = match action {
        Action::Save => {
            run(Command::new(HELPER).args(["check-current", CURRENT]))?;
            run(helper.args(["repack", CURRENT, NEXT]))?;
            NEXT
        }
        Action::Update(path, rev, hash) => {
            run(Command::new(HELPER).args(["check-current", CURRENT]))?;
            check(
                field(&cmdline(current)?, "m18.rev=")? != rev,
                "Already installed revision",
            )?;
            copy(path, GENERIC)?;
            verify_export(Path::new(GENERIC), rev, hash)?;
            run(helper.args(["merge", CURRENT, GENERIC, NEXT]))?;
            NEXT
        }
        Action::Rollback => {
            println!("{WARNING}");
            PREVIOUS
        }
    };
    let new_id = verify(Path::new(next))?;
    check(new_id != old_id, "UKI identity unchanged")?;
    if next == NEXT {
        let line = cmdline(Path::new(next))?;
        let old = cmdline(current)?;
        let rev = if let Action::Update(_, rev, _) = action {
            rev
        } else {
            field(&old, "m18.rev=")?
        };
        check(
            field(&line, "m18.kind=")? == "private" && field(&line, "m18.rev=")? == rev,
            "Unexpected repacked UKI",
        )?;
    }
    let new_hash = digest(Path::new(next))?;
    let old_previous = if Path::new(PREVIOUS).try_exists()? {
        fs::metadata(PREVIOUS)?.len()
    } else {
        0
    };
    space(old_size + fs::metadata(next)?.len().saturating_sub(old_previous))?;
    // Keep the current filename bootable throughout. A power failure
    // between renames leaves a verified copy in TEMP for recovery.
    run(Command::new("/usr/bin/mount").args([
        "-o",
        "remount,rw,umask=0077,nosuid,nodev,noexec",
        "/boot",
    ]))?;
    stage(CURRENT, &old_hash)?;
    if next == PREVIOUS {
        rename(PREVIOUS, CURRENT)?;
        rename(TEMP, PREVIOUS)?;
    } else {
        rename(TEMP, PREVIOUS)?;
        stage(NEXT, &new_hash)?;
        rename(TEMP, CURRENT)?;
    }
    check(
        digest(current)? == new_hash && digest(Path::new(PREVIOUS))? == old_hash,
        "ESP verification failed",
    )?;
    if matches!(action, Action::Save) {
        fs::write("/run/m18-installed-id", new_id)?;
    }
    println!("Installed {new_hash}. No reboot requested.");
    Ok(())
}

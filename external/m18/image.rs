//! M10 PE template, followed by its early microcode and one newc/Zstd frame.
use std::{
    env, fs,
    io::Write,
    os::unix::{fs::OpenOptionsExt, process::CommandExt},
    process::Command,
};
mod tree;
type Result<T = ()> = std::result::Result<T, Box<dyn std::error::Error>>;
fn require(ok: bool, msg: &str) -> Result {
    if !ok {
        return Err(msg.to_owned().into());
    }
    Ok(())
}

#[link(name = "crypto")]
unsafe extern "C" {
    fn SHA256(input: *const u8, size: usize, out: *mut u8) -> *mut u8;
}
#[link(name = "zstd", kind = "static")]
unsafe extern "C" {
    fn ZSTD_compressBound(size: usize) -> usize;
    fn ZSTD_compress(out: *mut u8, cap: usize, data: *const u8, size: usize, level: i32) -> usize;
    fn ZSTD_getFrameContentSize(data: *const u8, size: usize) -> u64;
    fn ZSTD_decompress(out: *mut u8, cap: usize, data: *const u8, size: usize) -> usize;
}

fn hash(data: &[u8]) -> [u8; 32] {
    let mut out = [0; 32];
    assert!(!unsafe { SHA256(data.as_ptr(), data.len(), out.as_mut_ptr()) }.is_null());
    out
}
fn zstd(data: &[u8], encode: bool) -> Result<Vec<u8>> {
    let n = data.len();
    let size = if encode {
        unsafe { ZSTD_compressBound(n) }
    } else {
        unsafe { ZSTD_getFrameContentSize(data.as_ptr(), n) as usize }
    };
    require(size > 0 && size < 1 << 33, "Invalid archive size")?;
    let mut out = Vec::new();
    out.try_reserve_exact(size)?;
    let used = unsafe {
        if encode {
            ZSTD_compress(out.as_mut_ptr(), size, data.as_ptr(), n, 2)
        } else {
            ZSTD_decompress(out.as_mut_ptr(), size, data.as_ptr(), n)
        }
    };
    require(
        used <= size && (encode || used == size),
        "Invalid Zstandard frame",
    )?;
    unsafe { out.set_len(used) };
    Ok(out)
}
fn u32at(d: &[u8], i: usize) -> usize {
    u32::from_le_bytes(d[i..i + 4].try_into().unwrap()) as usize
}
fn put(d: &mut [u8], i: usize, v: usize) {
    d[i..i + 4].copy_from_slice(&u32::try_from(v).unwrap().to_le_bytes())
}
fn align(n: usize, a: usize) -> usize {
    n.next_multiple_of(a)
}
struct Image {
    bytes: Vec<u8>,
    pe: usize,
    table: usize,
    profile: String,
    rev: String,
    id: String,
    public: bool,
}
impl Image {
    fn open(path: &str) -> Result<Self> {
        let d = fs::read(path)?;
        require(d.starts_with(b"MZ") && d.len() > 4096, "Not an EFI image")?;
        let pe = u32at(&d, 60);
        require(
            d.get(pe..pe + 8) == Some(&b"PE\0\0\x64\x86\x0b\0"[..]),
            "Unknown M10 PE layout",
        )?;
        let table = pe + 24 + 240;
        require(
            table + 440 <= d.len()
                && u32at(&d, pe + 24 + 32) == 4096
                && u32at(&d, pe + 24 + 36) == 512,
            "PE alignment",
        )?;
        for (i, name) in [".osrel", ".cmdline", ".uname", ".linux", ".initrd"]
            .iter()
            .enumerate()
        {
            let a = table + 40 * (6 + i);
            require(
                d[a..].starts_with(name.as_bytes())
                    && u32at(&d, a + 8) > 0
                    && u32at(&d, a + 8) <= u32at(&d, a + 16)
                    && u32at(&d, a + 20) + u32at(&d, a + 16) <= d.len(),
                "Invalid UKI sections",
            )?;
        }
        Ok(Self {
            bytes: d,
            pe,
            table,
            profile: String::new(),
            rev: String::new(),
            id: String::new(),
            public: false,
        })
    }
    fn section(&self, i: usize) -> &[u8] {
        let a = self.table + i * 40;
        let start = u32at(&self.bytes, a + 20);
        &self.bytes[start..start + u32at(&self.bytes, a + 8)]
    }
    fn early(&self) -> usize {
        if self.profile == "ux" { 0x14200 } else { 0 }
    }
    fn digest(&mut self) -> Result<String> {
        let start = u32at(&self.bytes, self.table + 7 * 40 + 20);
        let cmd = self.section(7);
        let pos = start + cmd.len().checked_sub(64).ok_or("Short command line")?;
        let old = self.bytes[pos..pos + 64].to_vec();
        self.bytes[pos..pos + 64].fill(b'0');
        let id = hash(&self.bytes)
            .iter()
            .map(|v| format!("{v:02x}"))
            .collect();
        self.bytes[pos..pos + 64].copy_from_slice(&old);
        Ok(id)
    }
    fn verified(path: &str) -> Result<Self> {
        let mut img = Self::open(path)?;
        let line = std::str::from_utf8(img.section(7))?.to_owned();
        let field = |key: &str| {
            line.split_ascii_whitespace()
                .find_map(|s| s.strip_prefix(key))
                .ok_or("Missing UKI identity")
        };
        img.profile = field("m18.profile=")?.to_owned();
        img.rev = field("m18.rev=")?.to_owned();
        img.id = field("m18.id=")?.to_owned();
        img.public = field("m18.kind=")? == "public";
        require(
            line == img.cmdline() && img.id.len() == 64 && img.digest()? == img.id,
            "UKI identity/hash mismatch",
        )?;
        require(
            img.section(9).get(514..518) == Some(b"HdrS")
                && img
                    .section(10)
                    .get(img.early()..)
                    .is_some_and(|s| s.starts_with(&[40, 181, 47, 253])),
            "Bad kernel or initrd",
        )?;
        Ok(img)
    }
    fn cmdline(&self) -> String {
        let console = if self.profile == "qemu" {
            "console=ttyS0 "
        } else {
            ""
        };
        let kind = if self.public { "public" } else { "private" };
        format!(
            "rw net.ifnames=0 {console}m18.profile={} m18.rev={} m18.kind={kind} m18.id={}",
            self.profile, self.rev, self.id
        )
    }
    fn current(&self) -> Result {
        let line = fs::read_to_string("/proc/cmdline")?;
        let boot = line
            .split_whitespace()
            .find_map(|s| s.strip_prefix("m18.id="))
            .ok_or("Not M18")?;
        let installed = fs::read_to_string("/run/m18-installed-id").unwrap_or_default();
        require(
            (boot == self.id || installed.trim() == self.id)
                && fs::read_to_string("/usr/lib/m18-profile")?.trim() == self.profile,
            "Boot the installed UKI before saving or updating",
        )
    }
    fn write(mut self, path: &str, kernel: Option<&str>, archive: Vec<u8>) -> Result {
        let frame = zstd(&archive, true)?;
        drop(archive);
        let early = self.early();
        require(
            early == 0 || self.section(10).starts_with(b"070701"),
            "Missing microcode",
        )?;
        let mut tail = self.section(10)[..early].to_vec();
        tail.extend(frame);
        let a = self.table + 9 * 40;
        let k = if let Some(k) = kernel {
            fs::read(k)?
        } else {
            self.section(9).to_vec()
        };
        let mut rva = u32at(&self.bytes, a + 12);
        self.bytes.truncate(u32at(&self.bytes, a + 20));
        for (a, data) in [(a, k), (a + 40, tail)] {
            let start = self.bytes.len();
            let raw = align(data.len(), 512);
            require(start + raw < 0x80000000, "UKI exceeds PE size limit")?;
            for (offset, v) in [(8, data.len()), (12, rva), (16, raw), (20, start)] {
                put(&mut self.bytes, a + offset, v)
            }
            self.bytes.extend_from_slice(&data);
            self.bytes.resize(start + raw, 0);
            rva += align(data.len(), 4096);
        }
        put(&mut self.bytes, self.pe + 24 + 56, rva);
        put(&mut self.bytes, self.pe + 24 + 64, 0);
        let a = self.table + 7 * 40;
        let start = u32at(&self.bytes, a + 20);
        self.id = "0".repeat(64);
        let line = self.cmdline();
        require(
            line.len() < 512
                && self.rev.len() == 40
                && self.rev.bytes().all(|c| c.is_ascii_hexdigit()),
            "Invalid release",
        )?;
        put(&mut self.bytes, a + 8, line.len());
        self.bytes[start..start + 512].fill(0);
        self.bytes[start..start + line.len()].copy_from_slice(line.as_bytes());
        self.id = self.digest()?;
        let final_line = self.cmdline();
        self.bytes[start..start + line.len()].copy_from_slice(final_line.as_bytes());
        let mut file = fs::OpenOptions::new()
            .create_new(true)
            .mode(0o600)
            .write(true)
            .open(path)?;
        file.write_all(&self.bytes)?;
        file.sync_all()?;
        drop(self.bytes);
        require(Self::verified(path)?.id == self.id, "UKI readback")
    }
}
fn main() -> Result {
    if std::process::id() == 1 {
        tree::restore()?;
        return Err(Command::new("/usr/lib/systemd/systemd").exec().into());
    }
    let args: Vec<_> = env::args().collect();
    match args[1..]
        .iter()
        .map(String::as_str)
        .collect::<Vec<_>>()
        .as_slice()
    {
        ["verify", path] => println!("{}", Image::verified(path)?.id),
        ["check-current", path] => Image::verified(path)?.current()?,
        ["build", template, profile, rev, root, out] => {
            let mut img = Image::open(template)?;
            require(matches!(*profile, "qemu" | "ux"), "Unknown profile")?;
            img.profile = profile.to_string();
            img.public = true;
            img.rev = rev.to_string();
            img.write(
                out,
                (*profile == "qemu").then_some("m18/bzImage"),
                tree::archive(tree::Source::Public(root), None)?,
            )?;
        }
        ["provision", public, root, out] => {
            let mut img = Image::verified(public)?;
            require(
                img.public
                    && img.profile == "ux"
                    && root.starts_with("/tmp/")
                    && fs::read_to_string(format!("{root}/usr/lib/m18-version"))?.trim() == img.rev,
                "Wrong staging tree",
            )?;
            img.public = false;
            img.write(
                out,
                None,
                tree::archive(tree::Source::Provision(root), None)?,
            )?;
        }
        ["repack", current, out] => {
            let mut img = Image::verified(current)?;
            img.current()?;
            img.public = false;
            img.write(out, None, tree::archive(tree::Source::Running, None)?)?;
        }
        ["merge", current, new, out] => {
            let old = Image::verified(current)?;
            old.current()?;
            let mut img = Image::verified(new)?;
            require(
                img.public && img.profile == old.profile,
                "Invalid update origin",
            )?;
            img.public = false;
            let archive = tree::archive(
                tree::Source::Running,
                Some(zstd(&img.section(10)[img.early()..], false)?),
            )?;
            img.write(out, None, archive)?;
        }
        _ => return Err("Invalid image operation".into()),
    }
    Ok(())
}

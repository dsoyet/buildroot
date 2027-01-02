// Included in the one-time helper's tree module. The complete M19 archive,
// including its original public baseline, stays in memory on the device.
use super::{Image, zstd};

const PREVIOUS: &str = "4e3c12c7c78011b1ede6756ab7bbc656a28198a9";

fn context() -> Result {
    unsafe extern "C" {
        fn geteuid() -> u32;
    }
    let work = std::env::current_dir()?;
    let meta = work.metadata()?;
    let id = mount_id(&File::open(&work)?)?;
    let id = id.split_whitespace().nth(1).ok_or("Missing mount id")?;
    require(
        unsafe { geteuid() } == 0
            && work.parent() == Some(Path::new("/tmp"))
            && work.as_os_str().as_bytes().starts_with(b"/tmp/m19.")
            && meta.uid() == 0
            && meta.mode() & 0o7777 == 0o700
            && fs::read_to_string("/proc/self/mountinfo")?
                .lines()
                .any(|line| {
                    line.split_whitespace().next() == Some(id)
                        && ["tmpfs", "ramfs", "rootfs"]
                            .iter()
                            .any(|t| line.contains(&format!(" - {t} ")))
                }),
        "Run as root from a private /tmp/m19.* RAM directory",
    )?;
    let cmd = fs::read_to_string("/proc/cmdline")?;
    require(
        fs::read_to_string("/usr/lib/m18-version")?.trim() == PREVIOUS
            && fs::read_to_string("/usr/lib/m18-profile")?.trim() == "ux"
            && cmd.split_ascii_whitespace().any(|v| v == "m18.profile=ux")
            && cmd
                .split_ascii_whitespace()
                .any(|v| v == "m18.kind=private")
            && cmd
                .split_ascii_whitespace()
                .any(|v| v.strip_prefix("m18.rev=") == Some(PREVIOUS)),
        "Expected the running M18 private UX release",
    )
}

fn contents<'a>(nodes: &'a Tree, name: &str) -> Result<&'a [u8]> {
    let node = nodes.get(name.as_bytes()).ok_or("Missing system file")?;
    require(
        node.mode & MASK == REG && node.link.is_empty(),
        "Unexpected system file",
    )?;
    Ok(&node.data)
}

fn import(nodes: &mut Tree, root: &Path) -> Result {
    // Optional files may be absent on systems with no saved policy or extra
    // wireless profiles. The panel also creates an empty store on first boot.
    for (name, optional, private) in [
        ("etc/machine-id", false, false),
        ("etc/ssh/operator.pub", false, true),
        ("etc/ssh/ssh_host_ed25519_key", false, true),
        ("etc/ssh/ssh_host_ed25519_key.pub", true, false),
        ("etc/wpa_supplicant.conf", false, true),
        ("etc/shadow", false, true),
        ("var/lib/panel/networks.conf", true, true),
        ("var/lib/power/ac", true, false),
        ("var/lib/power/battery", true, false),
    ] {
        let path = root.join(name);
        let mut file = match File::options()
            .read(true)
            .custom_flags(0x20000 | 0x800)
            .open(&path)
        {
            Err(e) if optional && e.kind() == io::ErrorKind::NotFound => continue,
            result => result?,
        };
        let m = file.metadata()?;
        require(
            path.canonicalize()? == path
                && m.is_file()
                && m.uid() == 0
                && m.gid() == 0
                && m.nlink() == 1
                && m.mode() & 0o7133 == 0
                && (!private || m.mode() & 0o077 == 0)
                && m.len() <= 1024 * 1024
                && (m.len() > 0 || name == "var/lib/panel/networks.conf"),
            &format!("Unsafe identity file: {name}"),
        )?;
        let mut data = Vec::new();
        file.by_ref().take(m.len() + 1).read_to_end(&mut data)?;
        require(
            data.len() as u64 == m.len() && stamp(&m) == stamp(&path.symlink_metadata()?),
            "Device configuration changed",
        )?;
        if name == "etc/machine-id" {
            let id = data.trim_ascii();
            require(
                id.len() == 32 && id.iter().all(u8::is_ascii_hexdigit),
                "Invalid machine ID",
            )?;
        }
        if name == "etc/shadow" {
            // Keep password fields and aging information byte-for-byte. The
            // account name is the only difference allowed between the tables.
            let rows = data
                .split_inclusive(|&c| c == b'\n')
                .map(|line| {
                    if let Some(fields) = line.strip_prefix(b"desktop:") {
                        [b"share:".as_slice(), fields].concat()
                    } else {
                        line.to_vec()
                    }
                })
                .collect::<Vec<_>>();
            data = rows.concat();
            let users = |s: &[u8]| {
                s.split(|&c| c == b'\n')
                    .filter(|l| !l.is_empty())
                    .map(|l| l.split(|&c| c == b':').next().unwrap().to_vec())
                    .collect::<Vec<_>>()
            };
            require(
                users(&data) == users(contents(nodes, name)?),
                "Account table changed",
            )?;
        }
        if name.starts_with("var/lib/") {
            let (dir, _) = name.rsplit_once('/').unwrap();
            let mode = if private { 0o700 } else { 0o755 };
            nodes
                .entry(dir.as_bytes().to_vec())
                .or_insert_with(|| Node {
                    mode: DIR | mode,
                    ..Default::default()
                });
        }
        nodes.insert(
            name.as_bytes().to_vec(),
            Node {
                mode: m.mode(),
                time: m.mtime().try_into()?,
                data,
                ..Default::default()
            },
        );
    }
    Ok(())
}

fn convert(rev: &str, sha: &str, source: &Path) -> Result {
    let mut img = Image::verified("buildroot.efi")?;
    let digest: String = hash(&img.bytes)
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect();
    require(
        digest == sha && img.public && img.profile == "ux" && img.rev == rev,
        "Expected a matching public M19 UX image",
    )?;
    let mut nodes = unpack(&zstd(&img.section(10)[img.early()..], false)?)?;
    require(
        contents(&nodes, "usr/lib/m19-version")?.trim_ascii() == rev.as_bytes()
            && contents(&nodes, "usr/lib/m19-profile")?.trim_ascii() == b"ux"
            && !contents(&nodes, ".m19-base")?.is_empty()
            && nodes
                .get(b"home/share".as_slice())
                .is_some_and(|n| n.mode == (DIR | 0o700) && n.uid == 0 && n.gid == 0)
            && !nodes.keys().any(|p| {
                (p.starts_with(b"home/") && p != b"home/share")
                    || p.starts_with(b"mnt/")
                    || p.starts_with(b"data/")
            })
            && contents(&nodes, "etc/passwd")?
                .split(|&c| c == b'\n')
                .any(|l| {
                    l.starts_with(b"share:x:1000:1000:")
                        && l.ends_with(b":/home/share:/usr/bin/desktop-shell")
                })
            && contents(&nodes, "etc/group")?
                .split(|&c| c == b'\n')
                .any(|l| l.starts_with(b"share:x:1000:"))
            && contents(&nodes, "etc/fstab")?.starts_with(
                b"PARTUUID=ce20d5cf-ac56-402d-b46a-7c7953a1a602 /home/share ext4 rw,nosuid,nodev,",
            ),
        "Unexpected M19 filesystem layout",
    )?;
    import(&mut nodes, source)?;
    let archive = encode(nodes)?;
    let expected = hash(&archive);
    img.public = false;
    img.write("private.efi", None, archive)?;
    let next = Image::verified("private.efi")?;
    require(
        !next.public
            && next.rev == rev
            && next.profile == "ux"
            && hash(&zstd(&next.section(10)[next.early()..], false)?) == expected,
        "Private image readback failed",
    )?;
    println!(
        "Verified private M19 UX image for {rev} ({} bytes)",
        next.bytes.len()
    );
    Ok(())
}

pub fn provision() -> Result {
    let args: Vec<_> = std::env::args().collect();
    require(args.len() == 3, "Usage: m19-provision REV SHA256")?;
    context()?;
    convert(&args[1], &args[2], Path::new("/"))
}

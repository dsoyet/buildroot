// Reuse the UKI newc, SHA-256 and Zstd code. Only the public builder packs.
pub fn sdk_pack(root: &str, out: &str) -> Result {
    let mut scan = Scan {
        live: false,
        mount: String::new(),
        stamps: Stamps::new(),
        links: BTreeMap::new(),
        nodes: Tree::new(),
    };
    scan.walk(&File::open(root)?, b"", true)?;
    for node in scan.nodes.values_mut() {
        require(
            matches!(node.mode & MASK, DIR | REG | LINK)
                && node.mode & 0o6000 == 0
                && node.attrs.is_empty(),
            "Unexpected SDK metadata",
        )?;
        node.time = 0; // Keep the same digest across packaging runs.
    }
    fs::write(out, super::zstd(&encode(scan.nodes)?, true)?)?;
    Ok(())
}

fn sdk_hash(data: &[u8]) -> String {
    hash(data).iter().map(|v| format!("{v:02x}")).collect()
}

fn sdk_files(nodes: &Tree, root: &Path, install: bool) -> Result {
    for (name, n) in nodes {
        let p = root.join(OsStr::from_bytes(name));
        let kind = n.mode & MASK;
        let link = !n.link.is_empty() && n.link != *name;
        let src = root.join(OsStr::from_bytes(&n.link));
        if install {
            match kind {
                DIR => fs::create_dir(&p)?,
                LINK => std::os::unix::fs::symlink(OsStr::from_bytes(&n.data), &p)?,
                REG if link => fs::hard_link(&src, &p)?,
                REG => {
                    use std::io::Write;
                    File::options()
                        .write(true)
                        .create_new(true)
                        .mode(n.mode & 0o700)
                        .open(&p)?
                        .write_all(&n.data)?;
                }
                _ => return Err("Invalid SDK file".into()),
            }
        }
        let m = p.symlink_metadata()?;
        let ok = m.mode() & MASK == kind
            && match kind {
                DIR => true,
                LINK => fs::read_link(&p)?.as_os_str().as_bytes() == n.data,
                REG if link => m.ino() == src.metadata()?.ino(),
                REG => m.mode() & 0o700 == n.mode & 0o700 && fs::read(&p)? == n.data,
                _ => false,
            };
        if !ok {
            return Err(format!("SDK file mismatch: {}", p.display()).into());
        }
    }
    Ok(())
}

pub fn sdk_init(archive: &str) -> Result {
    require(
        fs::read_to_string("/proc/self/status")?
            .lines()
            .any(|l| l.starts_with("Uid:\t1000\t1000\t"))
            && fs::read_to_string("/proc/mounts")?.contains(" /home/share ext4 rw,"),
        "Run as share with Home mounted",
    )?;
    let bytes = fs::read(archive)?;
    let digest = sdk_hash(&bytes);
    require(
        digest == fs::read_to_string("/usr/lib/native-sdk.sha256")?.trim(),
        "SDK checksum mismatch for this UKI",
    )?;
    let nodes = unpack(&super::zstd(&bytes, false)?)?;
    let manifest = nodes
        .get(b"ABI.SHA256".as_slice())
        .ok_or("Missing SDK ABI")?;
    for line in std::str::from_utf8(&manifest.data)?.lines() {
        let (expected, file) = line.split_once("  ").ok_or("Bad ABI entry")?;
        require(
            sdk_hash(&fs::read(Path::new("/").join(file))?) == expected,
            "SDK ABI mismatch",
        )?;
    }

    let base = Path::new("/home/share/.local/share/buildroot/sdk");
    fs::create_dir_all(base)?;
    require(base.canonicalize()? == base, "Unexpected SDK path")?;
    let dest = base.join(digest);
    if dest.try_exists()? {
        require(dest.symlink_metadata()?.is_dir(), "Invalid SDK directory")?;
        sdk_files(&nodes, &dest, false)?;
    } else {
        let tmp = base.join(format!(".install-{}", std::process::id()));
        fs::create_dir(&tmp)?;
        let result = sdk_files(&nodes, &tmp, true).and_then(|()| Ok(fs::rename(&tmp, &dest)?));
        if let Err(err) = result {
            let _ = fs::remove_dir_all(&tmp);
            return Err(err);
        }
    }
    println!("Verified SDK at {}", dest.display());
    Ok(())
}

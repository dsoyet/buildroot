//! A newc entry holds content and basic metadata. Extended attributes are restored
//! by PID 1 before starting systemd. The baseline contains digests, never old data.
use super::{Result, hash, require};
use std::{
    collections::{BTreeMap, BTreeSet},
    ffi::{CString, OsStr},
    fs::{self, File, Metadata},
    io::{self, Read},
    os::{
        fd::AsRawFd,
        unix::{
            ffi::OsStrExt,
            fs::{MetadataExt, OpenOptionsExt},
        },
    },
    path::Path,
};

const BASE: &[u8] = b".m18-base";
const ATTR: &[u8] = b".m18-xattrs";
const DIR: u32 = 0o040000;
const REG: u32 = 0o100000;
const LINK: u32 = 0o120000;
const MASK: u32 = 0o170000;
type Tree = BTreeMap<Vec<u8>, Node>;
type Index = BTreeMap<Vec<u8>, [u8; 32]>;
#[derive(Default)]
struct Node {
    mode: u32,
    uid: u32,
    gid: u32,
    time: u32,
    data: Vec<u8>,
    attrs: Vec<u8>,
    link: Vec<u8>,
}

fn push(buf: &mut Vec<u8>, data: &[u8]) {
    buf.extend(u32::try_from(data.len()).unwrap().to_le_bytes());
    buf.extend(data);
}
fn take<'a>(s: &mut &'a [u8]) -> Result<&'a [u8]> {
    let size = u32::from_le_bytes(s.split_off(..4).ok_or("Short metadata")?.try_into()?);
    Ok(s.split_off(..size as usize).ok_or("Truncated metadata")?)
}
fn safe(name: &[u8]) -> Result {
    require(
        name.split(|&c| c == b'/')
            .all(|p| !p.is_empty() && p != b"." && p != b"..")
            && !name.contains(&0),
        "Unsafe archive path",
    )
}

unsafe extern "C" {
    fn llistxattr(p: *const i8, list: *mut u8, size: usize) -> isize;
    fn lgetxattr(p: *const i8, k: *const i8, v: *mut u8, size: usize) -> isize;
    fn lsetxattr(p: *const i8, k: *const i8, v: *const u8, size: usize, flags: i32) -> i32;
}
fn attributes(path: &Path) -> Result<Vec<u8>> {
    let p = CString::new(path.as_os_str().as_bytes())?;
    let mut list = vec![0; 65536];
    let n = unsafe { llistxattr(p.as_ptr(), list.as_mut_ptr(), list.len()) };
    if n < 0 {
        return Err(io::Error::last_os_error().into());
    }
    let mut keys = list[..n as usize]
        .split(|&b| b == 0)
        .filter(|k| !k.is_empty())
        .collect::<Vec<_>>();
    keys.sort();
    let mut out = vec![];
    for key in keys {
        let k = CString::new(key)?;
        let mut value = vec![0; 65536];
        let n = unsafe { lgetxattr(p.as_ptr(), k.as_ptr(), value.as_mut_ptr(), value.len()) };
        if n < 0 {
            return Err(io::Error::last_os_error().into());
        }
        push(&mut out, key);
        push(&mut out, &value[..n as usize]);
    }
    Ok(out)
}

pub fn restore() -> Result {
    let path = Path::new("/.m18-xattrs");
    let data = fs::read(path)?;
    let mut s = data.as_slice();
    while !s.is_empty() {
        let name = take(&mut s)?;
        safe(name)?;
        let p = CString::new(name)?;
        let mut a = take(&mut s)?;
        while !a.is_empty() {
            let k = CString::new(take(&mut a)?)?;
            let v = take(&mut a)?;
            if unsafe { lsetxattr(p.as_ptr(), k.as_ptr(), v.as_ptr(), v.len(), 0) } != 0 {
                return Err(io::Error::last_os_error().into());
            }
        }
    }
    fs::remove_file(path)?;
    Ok(())
}

fn stamp(m: &Metadata) -> [u64; 6] {
    [
        m.dev(),
        m.ino(),
        m.len(),
        m.ctime() as u64,
        m.ctime_nsec() as u64,
        m.mode() as u64,
    ]
}
type Stamps = BTreeMap<Vec<u8>, [u64; 6]>;
fn mount_id(file: &File) -> Result<String> {
    let data = fs::read_to_string(format!("/proc/self/fdinfo/{}", file.as_raw_fd()))?;
    Ok(data
        .lines()
        .find(|l| l.starts_with("mnt_id:"))
        .ok_or("Missing mount id")?
        .to_owned())
}
struct Scan {
    live: bool,
    mount: String,
    stamps: Stamps,
    links: BTreeMap<u64, Vec<u8>>,
    nodes: Tree,
}
impl Scan {
    fn walk(&mut self, parent: &File, prefix: &[u8], read: bool) -> Result {
        let dir = format!("/proc/self/fd/{}", parent.as_raw_fd());
        let mut names = fs::read_dir(dir)?.collect::<io::Result<Vec<_>>>()?;
        names.sort_by_key(|e| e.file_name());
        for entry in names {
            let mut name = prefix.to_vec();
            if !name.is_empty() {
                name.push(b'/')
            }
            name.extend(entry.file_name().as_bytes());
            let p = entry.path();
            let m = p.symlink_metadata()?;
            let kind = m.mode() & MASK;
            // Unix sockets are transient process endpoints, not service state.
            if kind == 0o140000 {
                continue;
            }
            let excluded = matches!(
                name.as_slice(),
                b"proc" | b"sys" | b"dev" | b"run" | b"tmp" | b"boot" | b"data"
            );
            require(!excluded || kind == DIR, "Unsafe mount point")?;
            require(
                matches!(kind, DIR | REG | LINK | 0o010000),
                "Unsupported special file in root",
            )?;
            // Pin directories and files. O_NOFOLLOW and O_NONBLOCK also protect
            // against a rename to a symlink or FIFO while enumerating user data.
            let file = if kind == DIR || kind == REG {
                let f = File::options()
                    .read(true)
                    .custom_flags(0x20000 | 0x800 | (if kind == DIR { 0x10000 } else { 0 }))
                    .open(&p)?;
                require(
                    stamp(&f.metadata()?) == stamp(&m),
                    "File changed during scan",
                )?;
                Some(f)
            } else {
                None
            };
            let mounted = if self.live
                && let Some(f) = &file
            {
                mount_id(f)? != self.mount
            } else {
                false
            };
            if mounted && !excluded {
                require(kind == DIR, "External file mount, unmount before saving")?;
            }
            let skip = mounted || excluded;
            if !skip {
                self.stamps.insert(name.clone(), stamp(&m));
            }
            if read {
                let mut node = Node {
                    mode: m.mode(),
                    uid: m.uid(),
                    gid: m.gid(),
                    time: m.mtime().try_into()?,
                    ..Default::default()
                };
                if !self.live {
                    // The pinned UX17 tar has exactly these non-root owners.
                    (node.uid, node.gid) = match name.as_slice() {
                        b"usr/libexec/dbus-daemon-launch-helper" => (0, 101),
                        b"var/lib/systemd/network" => (102, 105),
                        b"var/log/journal" => (0, 104),
                        b"var/www" => (33, 33),
                        n if n == b"home/desktop" || n.starts_with(b"home/desktop/") => {
                            (1000, 1000)
                        }
                        _ => (0, 0),
                    }
                }
                if skip {
                    node.mode = DIR
                        | match name.as_slice() {
                            b"tmp" => 0o1777,
                            b"boot" => 0o700,
                            _ => 0o755,
                        };
                    node.uid = 0;
                    node.gid = 0;
                } else {
                    node.attrs = attributes(&p)?;
                    if kind == REG {
                        if m.nlink() > 1 {
                            node.link = self
                                .links
                                .entry(m.ino())
                                .or_insert_with(|| name.clone())
                                .clone();
                        }
                        if node.link.is_empty() || node.link == name {
                            require(m.len() <= u32::MAX as u64, "File too large for newc")?;
                            file.as_ref().unwrap().read_to_end(&mut node.data)?;
                        }
                    } else if kind == LINK {
                        node.data = fs::read_link(&p)?.as_os_str().as_bytes().to_owned()
                    }
                    require(
                        stamp(&p.symlink_metadata()?) == stamp(&m),
                        "Root changed while reading",
                    )?;
                }
                self.nodes.insert(name.clone(), node);
            }
            if kind == DIR && !skip {
                self.walk(file.as_ref().unwrap(), &name, read)?
            }
        }
        Ok(())
    }
}

// A stable stat scan alone is insufficient for an open database transaction.
fn writers(stamps: &Stamps) -> Result {
    let files: BTreeSet<_> = stamps
        .values()
        .filter(|m| m[5] as u32 & MASK == REG)
        .map(|m| (m[0], m[1]))
        .collect();
    for proc in fs::read_dir("/proc")? {
        let p = proc?.path();
        if !p
            .file_name()
            .unwrap()
            .as_bytes()
            .iter()
            .all(u8::is_ascii_digit)
        {
            continue;
        }
        let check = || -> Result {
            for fd in fs::read_dir(p.join("fd"))? {
                let fd = fd?;
                let Ok(m) = fd.path().metadata() else {
                    continue;
                };
                if !files.contains(&(m.dev(), m.ino())) {
                    continue;
                }
                let info = fs::read_to_string(p.join("fdinfo").join(fd.file_name()))?;
                let flags = info
                    .lines()
                    .find_map(|l| l.strip_prefix("flags:"))
                    .ok_or("Unknown writer")?;
                require(
                    u32::from_str_radix(flags.trim(), 8)? & 3 == 0,
                    "Active root file writer; close it and retry",
                )?;
            }
            Ok(())
        };
        if let Err(e) = check()
            && p.exists()
        {
            return Err(e);
        }
    }
    Ok(())
}

fn index(nodes: &Tree) -> Index {
    nodes
        .iter()
        .filter(|(n, _)| n.as_slice() != BASE && n.as_slice() != ATTR)
        .map(|(name, n)| {
            let mut buf = Vec::new();
            for v in [n.mode, n.uid, n.gid] {
                buf.extend(v.to_le_bytes())
            }
            push(&mut buf, &n.attrs);
            push(&mut buf, &n.link);
            buf.extend(hash(&n.data));
            (name.clone(), hash(&buf))
        })
        .collect()
}
fn special(data: Vec<u8>) -> Node {
    Node {
        mode: REG | 0o600,
        data,
        ..Default::default()
    }
}
fn unpack(data: &[u8]) -> Result<Tree> {
    let mut nodes = Tree::new();
    let mut pos = 0;
    let mut links = BTreeMap::new();
    loop {
        let h = data.get(pos..pos + 110).ok_or("Short newc header")?;
        require(h.starts_with(b"070701"), "Bad newc header")?;
        let mut f = [0u32; 13];
        for (v, x) in f.iter_mut().zip(h[6..].chunks_exact(8)) {
            *v = u32::from_str_radix(std::str::from_utf8(x)?, 16)?
        }
        pos += 110;
        let end = pos + f[11] as usize;
        let name = data
            .get(pos..end)
            .and_then(|s| s.strip_suffix(&[0]))
            .ok_or("Bad name")?;
        safe(name)?;
        if name == b"TRAILER!!!" {
            break;
        }
        pos = super::align(end, 4);
        let end = pos + f[6] as usize;
        let link = if f[4] > 1 {
            links.entry(f[0]).or_insert_with(|| name.to_vec()).clone()
        } else {
            vec![]
        };
        let node = Node {
            mode: f[1],
            uid: f[2],
            gid: f[3],
            time: f[5],
            link,
            data: data.get(pos..end).ok_or("Short data")?.to_vec(),
            attrs: vec![],
        };
        require(
            nodes.insert(name.to_vec(), node).is_none(),
            "Duplicate path",
        )?;
        pos = super::align(end, 4)
    }
    let attrs = nodes.remove(ATTR).ok_or("Missing attributes")?;
    let mut s = attrs.data.as_slice();
    while !s.is_empty() {
        nodes.get_mut(take(&mut s)?).ok_or("Missing file")?.attrs = take(&mut s)?.to_owned()
    }
    Ok(nodes)
}
fn update(mut local: Tree, mut new: Tree) -> Result<Tree> {
    let mut base = Index::new();
    let mut s = local.get(BASE).ok_or("Missing baseline")?.data.as_slice();
    while !s.is_empty() {
        base.insert(take(&mut s)?.to_vec(), take(&mut s)?.try_into()?);
    }
    let here = index(&local);
    let next = index(&new);
    for name in base.keys().chain(here.keys()).collect::<BTreeSet<_>>() {
        if here.get(name) == base.get(name) || here.get(name) == next.get(name) {
            continue;
        }
        if next.get(name) != base.get(name) {
            return Err(format!("Update conflict at /{:?}", OsStr::from_bytes(name)).into());
        }
        if let Some(n) = local.remove(name) {
            new.insert(name.clone(), n);
        } else {
            new.remove(name);
        }
    }
    Ok(new)
}
fn encode(mut nodes: Tree) -> Result<Vec<u8>> {
    let mut attrs = vec![];
    let mut groups = BTreeMap::new();
    for (name, n) in &nodes {
        if let Some(i) = name.iter().rposition(|&c| c == b'/') {
            if !nodes.get(&name[..i]).is_some_and(|n| n.mode & MASK == DIR) {
                return Err(format!("Parent conflict for {:?}", OsStr::from_bytes(name)).into());
            }
        }
        if !n.attrs.is_empty() {
            push(&mut attrs, name);
            push(&mut attrs, &n.attrs)
        }
        if !n.link.is_empty() {
            *groups.entry(n.link.clone()).or_insert(0u32) += 1
        }
    }
    require(
        !nodes.contains_key(ATTR) && !nodes.contains_key(b"TRAILER!!!".as_slice()),
        "Reserved archive file",
    )?;
    nodes.insert(ATTR.to_vec(), special(attrs));
    let mut out = vec![];
    let mut ids = BTreeMap::new();
    for (i, (name, n)) in nodes
        .into_iter()
        .chain([(b"TRAILER!!!".to_vec(), Node::default())])
        .enumerate()
    {
        let mut id = i as u32 + 1;
        let mut links = 1;
        if !n.link.is_empty() {
            if name == n.link {
                ids.insert(name.clone(), id);
            }
            id = *ids.get(&n.link).ok_or("Hard link conflict")?;
            links = groups[&n.link];
        }
        out.extend(b"070701");
        for v in [
            id,
            n.mode,
            n.uid,
            n.gid,
            links,
            n.time,
            n.data.len().try_into()?,
            0,
            0,
            0,
            0,
            (name.len() + 1) as u32,
            0,
        ] {
            out.extend(format!("{v:08x}").as_bytes())
        }
        out.extend(name);
        out.push(0);
        out.resize(super::align(out.len(), 4), 0);
        out.extend(n.data);
        out.resize(super::align(out.len(), 4), 0);
    }
    Ok(out)
}
pub enum Source<'a> {
    Public(&'a str),
    Provision(&'a str),
    Running,
}

pub fn archive(source: Source<'_>, update_data: Option<Vec<u8>>) -> Result<Vec<u8>> {
    let (path, live, staged) = match source {
        Source::Public(path) => (path, false, false),
        Source::Provision(path) => (path, false, true),
        Source::Running => ("/", true, false),
    };
    let root = File::open(path)?;
    let mut scan = Scan {
        live: live || staged,
        mount: mount_id(&root)?,
        stamps: Stamps::new(),
        links: BTreeMap::new(),
        nodes: Tree::new(),
    };
    scan.walk(&root, b"", true)?;
    if live {
        writers(&scan.stamps)?;
        let before = std::mem::take(&mut scan.stamps);
        scan.walk(&root, b"", false)?;
        require(before == scan.stamps, "Root changed while saving; retry")?;
        writers(&scan.stamps)?;
        if let Some(data) = update_data {
            let new = unpack(&data)?;
            drop(data);
            scan.nodes = update(scan.nodes, new)?;
        }
    } else if !staged {
        let mut base = vec![];
        for (name, sum) in index(&scan.nodes) {
            push(&mut base, &name);
            push(&mut base, &sum)
        }
        scan.nodes.insert(BASE.to_vec(), special(base));
    }
    require(
        scan.nodes.contains_key(BASE)
            && scan.nodes.contains_key(b"init".as_slice())
            && scan
                .nodes
                .contains_key(b"usr/lib/systemd/systemd".as_slice()),
        "Incomplete root",
    )?;
    encode(scan.nodes)
}

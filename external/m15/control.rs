//! One request per systemd-accepted Unix stream. Never print received data.
mod protocol;

use anyhow::{Context, Result, ensure};
use protocol::{Request, Wireless};
use std::{
    env,
    fs::{self, File},
    io::{Read, Write},
    os::{
        fd::FromRawFd,
        unix::{
            fs::OpenOptionsExt,
            net::{UnixDatagram, UnixStream},
        },
    },
    process::{self, Command, Stdio},
    time::{Duration, Instant},
};

const STORE: &str = "/var/lib/panel/networks.conf";
const CTRL: &str = "/run/wpa_supplicant";

#[link(name = "systemd")]
unsafe extern "C" {
    fn sd_uid_is_on_seat(uid: u32, require_active: i32, seat: *const libc::c_char) -> i32;
}

#[link(name = "crypto")]
unsafe extern "C" {
    fn PKCS5_PBKDF2_HMAC_SHA1(
        password: *const libc::c_char,
        len: i32,
        salt: *const u8,
        salt_len: i32,
        iterations: i32,
        out_len: i32,
        out: *mut u8,
    ) -> i32;
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn psk(ssid: &[u8], password: &str) -> Result<String> {
    if password.len() == 64 && password.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Ok(password.to_owned());
    }
    ensure!(
        (8..=63).contains(&password.len()),
        "invalid WPA passphrase length"
    );
    let mut key = [0u8; 32];
    // Standard WPA2-PSK derivation in the existing OpenSSL library.
    let ok = unsafe {
        PKCS5_PBKDF2_HMAC_SHA1(
            password.as_ptr().cast(),
            password.len() as i32,
            ssid.as_ptr(),
            ssid.len() as i32,
            4096,
            32,
            key.as_mut_ptr(),
        )
    };
    ensure!(ok == 1, "WPA key derivation failed");
    Ok(hex(&key))
}

// Decode wpa_supplicant's printf_encode output before deriving a key or displaying an SSID.
fn decode(encoded: &str) -> Option<Vec<u8>> {
    let mut ssid = Vec::new();
    let mut bytes = encoded.bytes();
    while let Some(byte) = bytes.next() {
        ssid.push(if byte == b'\\' {
            match bytes.next()? {
                b'x' => {
                    let hi = char::from(bytes.next()?).to_digit(16)?;
                    let lo = char::from(bytes.next()?).to_digit(16)?;
                    (hi * 16 + lo) as u8
                }
                b'r' => b'\r',
                b'n' => b'\n',
                b't' => b'\t',
                b'e' => 27,
                other => other,
            }
        } else {
            byte
        });
    }
    (1..=32).contains(&ssid.len()).then_some(ssid)
}

fn save_store(contents: &str) -> Result<()> {
    let temp = format!("{STORE}.new");
    let mut file = File::options()
        .create(true)
        .truncate(true)
        .write(true)
        .mode(0o600)
        .open(&temp)?;
    file.write_all(contents.as_bytes())?;
    file.sync_all()?;
    fs::rename(temp, STORE)?;
    Ok(())
}

// Runtime IDs are reusable and two profiles may have the same SSID. Only the
// panel-generated id_str can link a confirmed choice to one stored stanza.
fn without_profile(contents: &str, profile: &str) -> Result<String> {
    let header = format!("network={{\n    id_str=\"{profile}\"\n");
    let mut kept = String::new();
    let mut matches = 0;
    for entry in contents.split_inclusive("}\n") {
        ensure!(
            entry.starts_with("network={\n") && entry.ends_with("}\n"),
            "bad profile store"
        );
        if entry.starts_with(&header) {
            matches += 1;
        } else {
            kept.push_str(entry);
        }
    }
    ensure!(matches == 1, "profile changed");
    Ok(kept)
}

struct Wpa {
    socket: UnixDatagram,
    attached: bool,
    path: String,
}

impl Drop for Wpa {
    fn drop(&mut self) {
        if self.attached {
            let _ = self.socket.send(b"DETACH");
        }
        let _ = fs::remove_file(&self.path);
    }
}

impl Wpa {
    fn new(label: &str) -> Result<Self> {
        let path = format!("{CTRL}/.{label}-{}", process::id());
        let this = Self {
            socket: UnixDatagram::bind(&path)?,
            attached: false,
            path,
        };
        this.socket.set_read_timeout(Some(Duration::from_secs(2)))?;
        this.socket
            .set_write_timeout(Some(Duration::from_secs(2)))?;
        this.socket.connect(format!("{CTRL}/wlan0"))?;
        Ok(this)
    }

    fn read(&self) -> Result<String> {
        let mut data = [0; 16384];
        let len = self.socket.recv(&mut data)?;
        Ok(String::from_utf8(data[..len].to_vec())?)
    }

    fn query(&self, cmd: &str) -> Result<String> {
        self.socket.send(cmd.as_bytes())?;
        let response = self.read()?;
        ensure!(!response.starts_with("FAIL"), "wireless request rejected");
        Ok(response)
    }

    fn ok(&self, cmd: &str) -> Result<()> {
        ensure!(self.query(cmd)?.trim() == "OK", "unexpected wireless reply");
        Ok(())
    }

    fn status(&self) -> Result<Wireless> {
        let mut wifi = Wireless::default();
        let status = self.query("STATUS")?;
        if status.lines().any(|line| line == "wpa_state=COMPLETED") {
            wifi.connected = status
                .lines()
                .find_map(|line| line.strip_prefix("id=")?.parse().ok());
        }
        for entry in self.query("LIST_NETWORKS")?.lines().skip(1) {
            let mut fields = entry.split('\t');
            let id = fields.next().context("network ID")?.parse()?;
            if let Some(ssid) = fields.next().and_then(decode) {
                wifi.known
                    .push((id, String::from_utf8_lossy(&ssid).into_owned()));
                if id != 0
                    && let Ok(tag) = self.query(&format!("GET_NETWORK {id} id_str"))
                {
                    let tag = tag.trim().trim_matches('"');
                    if tag
                        .strip_prefix("panel-")
                        .is_some_and(|s| s.len() == 32 && s.bytes().all(|b| b.is_ascii_hexdigit()))
                    {
                        wifi.removable.push((id, tag.to_owned()));
                    }
                }
            }
        }
        Ok(wifi)
    }

    fn monitor() -> Result<Self> {
        let mut monitor = Self::new("events")?;
        monitor.ok("ATTACH")?;
        monitor.attached = true;
        Ok(monitor)
    }

    fn wait_for(&self, event: &str, timeout: u64) -> Result<()> {
        let deadline = Instant::now() + Duration::from_secs(timeout);
        loop {
            self.socket
                .set_read_timeout(Some(deadline.saturating_duration_since(Instant::now())))?;
            let line = self.read()?;
            let kind = line
                .split_once('>')
                .and_then(|(_, text)| text.split_whitespace().next());
            if kind == Some(event) {
                return Ok(());
            }
            ensure!(
                !matches!(
                    kind,
                    Some("CTRL-EVENT-SCAN-FAILED" | "CTRL-EVENT-SSID-TEMP-DISABLED")
                ),
                "wireless operation failed"
            );
        }
    }

    fn scan(&self) -> Result<Wireless> {
        let monitor = Self::monitor()?;
        self.ok("SCAN")?;
        monitor.wait_for("CTRL-EVENT-SCAN-RESULTS", 10)?;
        let mut wifi = self.status()?;
        for line in self.query("SCAN_RESULTS")?.lines().skip(1) {
            let mut fields = line.split('\t').skip(3);
            let Some(flags) = fields.next() else { continue };
            let Some(ssid) = fields.next().and_then(decode) else {
                continue;
            };
            if !flags.contains("[ESS]") {
                continue;
            }
            let secure = flags.contains("PSK");
            if !secure
                && ["WPA", "WEP", "RSN", "OWE", "SAE"]
                    .iter()
                    .any(|f| flags.contains(f))
            {
                continue;
            }
            let network = (ssid, secure);
            if !wifi.nearby.contains(&network) {
                wifi.nearby.push(network);
            }
        }
        Ok(wifi)
    }

    fn select(&self, id: u32) -> Result<Wireless> {
        let monitor = Self::monitor()?;
        self.ok(&format!("SELECT_NETWORK {id}"))?;
        let mut status = self.status()?;
        if status.connected != Some(id) {
            monitor.wait_for("CTRL-EVENT-CONNECTED", 14)?;
            status = self.status()?;
        }
        ensure!(status.connected == Some(id), "association failed");
        // SELECT_NETWORK temporarily disables other profiles.
        self.ok("ENABLE_NETWORK all")?;
        Ok(status)
    }

    fn connect(&self, req: Request) -> Result<Wireless> {
        let _lock = File::open("/var/lib/panel")?;
        _lock.try_lock()?;
        let old = self.status()?;
        if let Request::Forget { id, profile } = req {
            ensure!(
                old.removable
                    .iter()
                    .any(|(n, tag)| *n == id && *tag == profile),
                "protected or stale profile"
            );
            let original = fs::read_to_string(STORE)?;
            save_store(&without_profile(&original, &profile)?)?;
            if let Err(error) = self.ok(&format!("REMOVE_NETWORK {id}")) {
                save_store(&original)?;
                return Err(error);
            }
            return self.status();
        }
        let mut added = None;
        let result = (|| match req {
            Request::Disconnect => {
                self.ok("DISCONNECT")?;
                self.status()
            }
            Request::Connect(id) => {
                ensure!(old.known.iter().any(|n| n.0 == id), "unknown network");
                self.select(id)
            }
            Request::Join { ssid, password } => {
                ensure!((1..=32).contains(&ssid.len()), "invalid SSID");
                let key = password.map(|p| psk(&ssid, &p)).transpose()?;
                let id: u32 = self.query("ADD_NETWORK")?.trim().parse()?;
                added = Some(id);
                let ssid = hex(&ssid);
                let auth = if key.is_some() { "WPA-PSK" } else { "NONE" };
                self.ok(&format!("SET_NETWORK {id} ssid {ssid}"))?;
                self.ok(&format!("SET_NETWORK {id} key_mgmt {auth}"))?;
                let mut nonce = [0u8; 16];
                File::open("/dev/urandom")?.read_exact(&mut nonce)?;
                let tag = format!("panel-{}", hex(&nonce));
                self.ok(&format!("SET_NETWORK {id} id_str \"{tag}\""))?;
                let mut stanza = format!(
                    "network={{\n    id_str=\"{tag}\"\n    ssid={ssid}\n    key_mgmt={auth}\n"
                );
                if let Some(key) = key {
                    self.ok(&format!("SET_NETWORK {id} psk {key}"))?;
                    stanza.push_str(&format!("    psk={key}\n"));
                }
                let status = self.select(id)?;
                let mut contents = fs::read_to_string(STORE)?;
                contents.push_str(&stanza);
                contents.push_str("}\n");
                save_store(&contents)?;
                Ok(status)
            }
            _ => unreachable!(),
        })();
        if result.is_err() {
            if let Some(id) = added {
                let _ = self.ok(&format!("REMOVE_NETWORK {id}"));
            }
            if let Some(id) = old.connected {
                let _ = self.ok(&format!("SELECT_NETWORK {id}"));
            }
            let _ = self.ok("ENABLE_NETWORK all");
        }
        result
    }
}

fn serve(socket: &mut UnixStream) -> Result<Wireless> {
    use Request::*;
    socket.set_read_timeout(Some(Duration::from_secs(2)))?;
    let mut buf = Vec::new();
    socket.take(1025).read_to_end(&mut buf)?;
    ensure!(buf.len() <= 1024, "request too long");
    let req: Request = serde_json::from_slice(&buf)?;
    ensure!(
        unsafe { sd_uid_is_on_seat(1000, 1, c"seat0".as_ptr()) } > 0,
        "inactive session"
    );
    let (program, args): (&str, &[&str]) = match req {
        Status => return Wpa::new("client")?.status(),
        Scan => return Wpa::new("client")?.scan(),
        Join { .. } | Connect(_) | Disconnect | Forget { .. } => {
            return Wpa::new("client")?.connect(req);
        }
        Performance => ("/usr/bin/power", &["performance"]),
        Balanced => ("/usr/bin/power", &["balanced"]),
        Powersave => ("/usr/bin/power", &["powersave"]),
        Suspend => ("/usr/bin/power", &["suspend"]),
        PowerOff => (
            "/usr/bin/systemctl",
            &["--check-inhibitors=yes", "poweroff"],
        ),
        Reboot => ("/usr/bin/systemctl", &["--check-inhibitors=yes", "reboot"]),
    };
    // The one-shot service starts with 0077 to protect wireless data. The
    // existing power CLI publishes the configured policy for desktop readers.
    if program == "/usr/bin/power" && args != ["suspend"] {
        unsafe { libc::umask(0o022) };
    }
    let result = Command::new(program)
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .status()?;
    ensure!(result.success(), "action failed");
    Ok(Wireless::default())
}

fn main() -> Result<()> {
    ensure!(unsafe { libc::geteuid() } == 0, "system service only");
    if env::args().nth(1).as_deref() == Some("init") {
        File::options()
            .append(true)
            .create(true)
            .mode(0o600)
            .open(STORE)?;
        return Ok(());
    }
    // systemd passes only connections accepted on root:desktop mode 0660.
    ensure!(unsafe { libc::prctl(libc::PR_SET_DUMPABLE, 0, 0, 0, 0) } == 0);
    let mut socket = unsafe { UnixStream::from_raw_fd(0) };
    let response = serve(&mut socket).ok();
    serde_json::to_writer(&mut socket, &response)?;
    Ok(())
}

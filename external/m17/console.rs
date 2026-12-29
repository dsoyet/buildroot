// The graphical user can request a release. Only a person at the separate
// kernel console can confirm it. Never take a privileged command or path.
use super::{Result, check, hex, update};
use std::fs::{self, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::os::fd::AsRawFd;
use std::os::unix::net::UnixStream;
use std::time::Duration;

fn archive(rev: &str) -> String {
    format!("/home/desktop/buildroot/dist/ux/{rev}.ux")
}

pub fn request(args: &[&str]) -> Result {
    let request = match args {
        ["update", path, rev, sha] if hex(rev, 40) && hex(sha, 64) => {
            check(
                fs::canonicalize(path)? == std::path::Path::new(&archive(rev)),
                "Use the verified project export",
            )?;
            update::verify_export(std::path::Path::new(path), rev, sha)?;
            format!("update {rev} {sha}")
        }
        ["rollback"] => "rollback".to_string(),
        _ => return Err("Usage: os update FILE REV SHA256 | rollback".into()),
    };
    let mut socket = UnixStream::connect("/run/ux-release.sock")?;
    writeln!(socket, "{request}")?;
    eprintln!("Switch to Ctrl+Alt+F2 and verify the release within 60s. Return with Ctrl+Alt+F1.");
    let mut response = String::new();
    socket.read_to_string(&mut response)?;
    print!("{response}");
    check(
        response.ends_with("Done\n"),
        "Release declined or failed. Check the system journal.",
    )
}

#[repr(C)]
struct PollFd {
    fd: i32,
    events: i16,
    revents: i16,
}
unsafe extern "C" {
    fn poll(fds: *mut PollFd, count: usize, timeout: i32) -> i32;
    fn tcflush(fd: i32, queue: i32) -> i32;
}

pub fn confirm() -> Result {
    let socket =
        UnixStream::from(std::os::fd::AsFd::as_fd(&std::io::stdin()).try_clone_to_owned()?);
    socket.set_read_timeout(Some(Duration::from_secs(3)))?;
    let mut request = String::new();
    BufReader::new(socket.take(128)).read_line(&mut request)?;
    let fields: Vec<_> = request.trim().split(' ').collect();
    let path;
    let (action, prompt) = match fields.as_slice() {
        ["update", rev, sha] if hex(rev, 40) && hex(sha, 64) => {
            path = archive(rev);
            (
                Some((path.as_str(), *sha, Some(*rev))),
                format!("Install {rev}\nSHA-256 {sha}"),
            )
        }
        ["rollback"] => (None, "Restore the previous UX release".to_string()),
        _ => return Err("Invalid request".into()),
    };
    let mut tty = OpenOptions::new()
        .read(true)
        .write(true)
        .open("/dev/tty2")?;
    let fd = tty.as_raw_fd();
    let mut pfd = PollFd {
        fd,
        events: 1,
        revents: 0,
    };
    check(unsafe { tcflush(fd, 0) } == 0, "Console not ready")?;
    writeln!(
        tty,
        "\x1b[2J\x1b[HBuildroot UX5406SA\n{prompt}\nType YES to proceed or press Enter to cancel."
    )?;
    let mut answer = [0u8; 8];
    check(
        unsafe { poll(&mut pfd, 1, 60000) } == 1
            && fs::read_to_string("/sys/class/tty/tty0/active")?.trim() == "tty2"
            && tty.read(&mut answer)? == 4
            && &answer[..4] == b"YES\n",
        "No console confirmation",
    )?;
    writeln!(tty, "Confirmed. Return to the terminal with Ctrl+Alt+F1.")?;
    update::install(action)?;
    println!("Done");
    Ok(())
}

use std::io::{Read, Write};
use std::net::Shutdown;
use std::os::unix::net::UnixStream;
use std::os::unix::process::{CommandExt, ExitStatusExt};
use std::time::Duration;

unsafe extern "C" {
    fn geteuid() -> u32;
}

fn suspend(root: bool) -> Result {
    if root {
        // SD_LOGIND_ROOT_CHECK_INHIBITORS also covers noninteractive requests.
        return Err(Command::new("/usr/bin/busctl")
            .args([
                "call",
                "org.freedesktop.login1",
                "/org/freedesktop/login1",
                "org.freedesktop.login1.Manager",
                "SuspendWithFlags",
                "t",
                "1",
            ])
            .exec()
            .into());
    }

    // Same restricted action as the desktop panel. No user arguments cross the boundary.
    let mut panel = UnixStream::connect("/run/panel.sock")?;
    panel.set_read_timeout(Some(Duration::from_secs(30)))?;
    panel.write_all(br#""Suspend""#)?;
    panel.shutdown(Shutdown::Write)?;
    let mut response = String::new();
    panel.read_to_string(&mut response)?;
    if !response.starts_with('{') {
        return Err("suspend refused, check systemd-inhibit --list".into());
    }
    Ok(())
}

fn inhibit(root: bool, mut args: env::ArgsOs) -> Result<ExitCode> {
    let cmd = args.next().ok_or("usage: power inhibit COMMAND [ARG...]")?;
    if root {
        return Err(Command::new("/usr/bin/systemd-inhibit")
            .args([
                "--what=sleep:idle",
                "--mode=block",
                "--who=power",
                "--why=System maintenance",
                "--",
            ])
            .arg(cmd)
            .args(args)
            .exec()
            .into());
    }
    let mut lock = UnixStream::connect("/run/power-inhibit.sock")?;
    lock.set_read_timeout(Some(Duration::from_secs(5)))?;
    let mut ack = [0];
    lock.read_exact(&mut ack)?;
    if ack != *b"1" {
        return Err("could not acquire sleep inhibitor".into());
    }
    // Only this unprivileged parent retains the connection until the command exits.
    let status = Command::new(cmd).args(args).status()?;
    let code = status
        .code()
        .unwrap_or_else(|| 128 + status.signal().unwrap_or(1));
    Ok(ExitCode::from(code as u8))
}

fn main() -> ExitCode {
    let mut args = env::args_os();
    args.next();
    // SAFETY: Linux geteuid takes no arguments, returns uid_t and cannot fail.
    let root = unsafe { geteuid() } == 0;
    let result = match args.next().as_deref().and_then(|s| s.to_str()) {
        Some("suspend") if args.len() == 0 => suspend(root).map(|_| ExitCode::SUCCESS),
        Some("inhibit") => inhibit(root, args),
        _ => return controls(),
    };
    result.unwrap_or_else(|err| {
        eprintln!("power: {err}");
        ExitCode::FAILURE
    })
}

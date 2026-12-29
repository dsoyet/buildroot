//! User commands talk only to the device's pinned SSH alias. The two write
//! operations run separately, with explicit local administrator authorization.
mod console;
mod update;

use std::env;
use std::fs::{self, File};
use std::io::Write;
use std::os::unix::process::CommandExt;
use std::path::Path;
use std::process::{Command, ExitCode};

type Result<T = ()> = std::result::Result<T, Box<dyn std::error::Error>>;
const HOST: &str = "ux-builder";
const REPO: &str = "ux-builder:os.git";

unsafe extern "C" {
    fn geteuid() -> u32;
}

fn check(ok: bool, reason: &str) -> Result {
    if !ok {
        return Err(reason.to_string().into());
    }
    Ok(())
}

fn run(cmd: &mut Command) -> Result {
    check(cmd.status()?.success(), &format!("{cmd:?} failed"))
}

fn output(cmd: &mut Command) -> Result<String> {
    let result = cmd.output()?;
    if !result.status.success() {
        std::io::stderr().write_all(&result.stderr)?;
        return Err(format!("{cmd:?} failed").into());
    }
    Ok(String::from_utf8(result.stdout)?.trim().to_owned())
}

fn hex(value: &str, n: usize) -> bool {
    value.len() == n
        && value
            .bytes()
            .all(|c| c.is_ascii_hexdigit() && !c.is_ascii_uppercase())
}

fn head() -> Result<String> {
    let rev = output(Command::new("git").args(["rev-parse", "--verify", "HEAD"]))?;
    check(
        hex(&rev, 40) && Path::new("external/m17/build.sh").is_file(),
        "Run in the project root",
    )?;
    check(
        output(Command::new("git").args(["status", "--porcelain"]))?.is_empty(),
        "Commit project changes before building",
    )?;
    Ok(rev)
}

fn ssh(action: &str) -> Command {
    let mut cmd = Command::new("ssh");
    cmd.args([
        "-T",
        "-oBatchMode=yes",
        "-oStrictHostKeyChecking=yes",
        HOST,
        action,
    ]);
    cmd
}

fn export(rev: &str) -> Result {
    let sum = output(ssh("checksum").arg(rev))?;
    let hash = sum
        .strip_suffix("  release.ux")
        .ok_or("Unexpected checksum")?;
    check(hex(hash, 64), "Invalid checksum")?;
    let dir = Path::new("dist/ux");
    fs::create_dir_all(dir)?;
    let tmp = dir.join(format!("{rev}.partial"));
    let mut file = File::create_new(&tmp)?;
    run(ssh("export").arg(rev).stdout(file.try_clone()?))?;
    file.flush()?;
    file.sync_all()?;
    update::verify_export(&tmp, rev, hash)?;
    let dest = dir.join(format!("{rev}.ux"));
    fs::rename(tmp, &dest)?;
    println!("Verified {} {rev} {hash}", dest.display());
    Ok(())
}

fn dispatch(args: &[String]) -> Result {
    let args: Vec<_> = args.iter().map(String::as_str).collect();
    let uid = unsafe { geteuid() };
    if uid == 1000 && matches!(args.first(), Some(&("update" | "rollback"))) {
        return console::request(&args);
    }
    let admin = matches!(
        args.first(),
        Some(&("adopt" | "update" | "rollback" | "confirm" | "boot-next"))
    );
    if args.as_slice() == ["version"] {
        println!("{}", include_str!("version").trim());
        return Ok(());
    }
    check(
        if admin { uid == 0 } else { uid == 1000 },
        if admin {
            "Administrator confirmation required"
        } else {
            "Run as desktop"
        },
    )?;
    if env::var_os("UX_INHIBITED").is_none() && !matches!(args.as_slice(), ["status" | "cancel"]) {
        let mut cmd = if admin {
            let mut c = Command::new("/usr/bin/systemd-inhibit");
            c.args([
                "--what=sleep:shutdown",
                "--mode=block",
                "--why=UX5406SA maintenance",
            ]);
            c
        } else {
            let mut c = Command::new("/usr/bin/power");
            c.arg("inhibit");
            c
        };
        return Err(cmd
            .env("UX_INHIBITED", "1")
            .arg("/usr/bin/os")
            .args(args)
            .exec()
            .into());
    }
    match args.as_slice() {
        [action @ ("status" | "logs" | "cancel")] => run(&mut ssh(action)),
        [action @ ("sync" | "build" | "resume")] => {
            let rev = head()?;
            if *action != "resume" {
                // Do not move the user's default branch or transfer any working files.
                run(Command::new("git").args(["push", REPO, &format!("{rev}:refs/ux/{rev}")]))?;
            }
            if *action != "sync" {
                run(ssh(action).arg(&rev))?;
            }
            println!("{action} {rev}");
            Ok(())
        }
        ["export"] => export(&head()?),
        ["confirm"] => console::confirm(),
        ["boot-next"] => update::boot_next(),
        ["adopt", path, hash] => update::install(Some((path, hash, None))),
        ["update", path, rev, hash] => update::install(Some((path, hash, Some(rev)))),
        ["rollback"] => update::install(None),
        _ => Err("Usage: os sync|build|status|logs|cancel|resume|export|version\nAdmin: os adopt MANIFEST SHA256 | update FILE REV SHA256 | rollback".into()),
    }
}

fn main() -> ExitCode {
    match dispatch(&env::args().skip(1).collect::<Vec<_>>()) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("os: {e}");
            ExitCode::FAILURE
        }
    }
}

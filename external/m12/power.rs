//! Power controls for the UX5406SA. The kernel exposes active intel_pstate with HWP/EPP.
use std::env;
use std::fs::{self, File};
use std::io::ErrorKind;
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};

type Result<T = ()> = std::result::Result<T, Box<dyn std::error::Error>>;
const BAT: &str = "/sys/class/power_supply/BAT0";
const PANEL: &str = "/sys/class/backlight/intel_backlight";
const CONFIG: &str = "/var/lib/power";
const LOW: u64 = 15;
const GOVERNOR: &str = "scaling_governor";
const EPP: &str = "energy_performance_preference";
const MODES: [(&str, &str, &str); 3] = [
    ("performance", "performance", "performance"),
    ("balanced", "powersave", "balance_performance"),
    ("powersave", "powersave", "power"),
];

fn read(path: impl AsRef<Path>) -> Result<String> {
    let path = path.as_ref();
    Ok(fs::read_to_string(path)
        .map_err(|e| format!("{}: {e}", path.display()))?
        .trim()
        .to_owned())
}

fn number(dir: &str, attr: &str) -> Result<u64> {
    Ok(read(Path::new(dir).join(attr))?.parse()?)
}

fn save(path: &Path, value: &str) -> Result {
    let temp = path.with_extension("new");
    fs::write(&temp, format!("{value}\n"))?;
    fs::rename(temp, path)?;
    Ok(())
}

fn source() -> Result<&'static str> {
    match read("/sys/class/power_supply/AC0/online")?.as_str() {
        "1" => Ok("ac"),
        "0" => Ok("battery"),
        _ => Err("unknown power source".into()),
    }
}

fn configured(which: &str) -> Result<String> {
    let path = Path::new(CONFIG).join(which);
    if path.try_exists()? {
        return read(path);
    }
    Ok(if which == "ac" {
        "balanced"
    } else {
        "powersave"
    }
    .into())
}

struct Policy {
    dir: PathBuf,
    governor: String,
    epp: String,
}

impl Policy {
    // intel_pstate refuses non-performance EPP while the performance governor is active.
    fn set(&self, governor: &str, epp: &str) -> Result {
        for (attr, value) in [(GOVERNOR, governor), (EPP, epp)] {
            let path = self.dir.join(attr);
            if read(&path)? != value {
                fs::write(&path, value).map_err(|e| format!("{}: {e}", path.display()))?;
                if read(&path)? != value {
                    return Err(format!("{} did not accept {value}", path.display()).into());
                }
            }
        }
        Ok(())
    }
}

fn policies() -> Result<Vec<Policy>> {
    if read("/sys/devices/system/cpu/intel_pstate/status")? != "active" {
        return Err("expected active intel_pstate".into());
    }
    let mut policies = Vec::new();
    for entry in fs::read_dir("/sys/devices/system/cpu/cpufreq")? {
        let entry = entry?;
        if entry.file_name().as_encoded_bytes().starts_with(b"policy") {
            let dir = entry.path();
            if read(dir.join("scaling_driver"))? != "intel_pstate" {
                return Err("unexpected CPU driver".into());
            }
            policies.push(Policy {
                governor: read(dir.join(GOVERNOR))?,
                epp: read(dir.join(EPP))?,
                dir,
            });
        }
    }
    if policies.is_empty() {
        return Err("no CPUFreq policies".into());
    }
    policies.sort_by(|a, b| a.dir.cmp(&b.dir));
    Ok(policies)
}

fn select(mode: Option<&str>, which: Option<&str>) -> Result {
    // Serialize AC events with administrative changes. No writable sysfs access for desktop.
    let lock = File::options()
        .create(true)
        .append(true)
        .open(Path::new(CONFIG).join("lock"))?;
    lock.lock()?;
    let active = source()?;
    let which = which.unwrap_or(active);
    let saved = configured(which)?;
    let name = mode.unwrap_or(&saved);
    let (_, governor, epp) = MODES
        .into_iter()
        .find(|m| m.0 == name)
        .ok_or("invalid policy")?;
    let cpus = if which == active {
        policies()?
    } else {
        Vec::new()
    };
    let result = cpus
        .iter()
        .try_for_each(|p| p.set(governor, epp))
        .and_then(|_| {
            if mode.is_some() {
                save(&Path::new(CONFIG).join(which), name)?;
            }
            Ok(())
        });
    if let Err(e) = result {
        for p in &cpus {
            if let Err(err) = p.set(&p.governor, &p.epp) {
                eprintln!("Failed to restore CPU policy: {err}");
            }
        }
        return Err(e);
    }
    println!("{which} {name} ({} active policies)", cpus.len());
    Ok(())
}

fn estimate(state: &str, now: u64, full: u64, rate: u64) -> String {
    let (label, energy) = match state {
        "Charging" if rate > 0 && full >= now => ("to full", full - now),
        "Discharging" if rate > 0 => ("remaining", now),
        _ => return "unavailable".into(),
    };
    let minutes = energy * 60 / rate;
    format!("{}h {:02}m {label}", minutes / 60, minutes % 60)
}

fn status() -> Result {
    let active = source()?;
    let state = read(Path::new(BAT).join("status"))?;
    let capacity = number(BAT, "capacity")?;
    let now = number(BAT, "energy_now")?;
    let full = number(BAT, "energy_full")?;
    let rate = number(BAT, "power_now")?;
    println!("AC: {}", if active == "ac" { "online" } else { "offline" });
    println!(
        "BAT0: {capacity}% {state}, {:.2}/{:.2} Wh, {:.2} W",
        now as f64 / 1e6,
        full as f64 / 1e6,
        rate as f64 / 1e6
    );
    println!("Estimate: {}", estimate(&state, now, full, rate));
    if active == "battery" && capacity <= LOW {
        println!("Low battery. Connect AC power.");
    }
    println!(
        "Configured: ac={} battery={}",
        configured("ac")?,
        configured("battery")?
    );
    let cpus = policies()?;
    let first = &cpus[0];
    if cpus
        .iter()
        .all(|p| p.governor == first.governor && p.epp == first.epp)
    {
        let mode = MODES
            .iter()
            .find(|m| m.1 == first.governor && m.2 == first.epp)
            .map_or("custom", |m| m.0);
        println!(
            "Mode: {mode} (intel_pstate, {} policies, governor={}, EPP={})",
            cpus.len(),
            first.governor,
            first.epp
        );
    } else {
        println!("Mode: mixed");
        for p in cpus {
            println!("{} governor={} EPP={}", p.dir.display(), p.governor, p.epp);
        }
    }
    let lid = read("/proc/acpi/button/lid/LID/state")?;
    println!(
        "Lid: {}",
        lid.split_whitespace().last().unwrap_or("unknown")
    );
    let raw = number(PANEL, "brightness")?;
    let max = number(PANEL, "max_brightness")?;
    println!("Brightness: {}% ({raw}/{max})", (raw * 100 + max / 2) / max);
    Ok(())
}

fn brightness(arg: &str) -> Result {
    let state = env::var_os("XDG_STATE_HOME")
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .or_else(|| env::var_os("HOME").map(|s| PathBuf::from(s).join(".local/state")))
        .ok_or("missing state directory")?
        .join("power");
    let path = state.join("brightness");
    if arg == "restore" && !path.try_exists()? {
        return Ok(());
    }
    fs::create_dir_all(&state)?;
    let lock = File::open(state)?;
    lock.lock()?;
    let max = number(PANEL, "max_brightness")?;
    let current = number(PANEL, "brightness")?;
    let target = match arg {
        "restore" => read(&path)?.parse::<u64>()?.clamp(1, max),
        "up" => (current + max / 20).min(max),
        "down" => current.saturating_sub(max / 20).max(1),
        _ => {
            let percent: u64 = arg.parse()?;
            if !(1..=100).contains(&percent) {
                return Err("brightness must be 1..100".into());
            }
            ((percent * max + 50) / 100).max(1)
        }
    };
    let result = Command::new("/usr/bin/busctl")
        .args([
            "call",
            "org.freedesktop.login1",
            "/org/freedesktop/login1/session/self",
            "org.freedesktop.login1.Session",
            "SetBrightness",
            "ssu",
            "backlight",
            "intel_backlight",
            &target.to_string(),
        ])
        .status()?;
    if !result.success() || number(PANEL, "brightness")? != target {
        return Err("could not set brightness in the active session".into());
    }
    if arg != "restore" {
        save(&path, &target.to_string())?;
    }
    Ok(())
}

fn check_low() -> Result {
    let marker = Path::new("/run/power-low/warned");
    let percent = number(BAT, "capacity")?;
    if percent > LOW {
        if marker.try_exists()? {
            fs::remove_file(marker)?;
        }
    } else if source()? == "battery" {
        match File::create_new(marker) {
            Ok(_) => {
                eprintln!("<4>Low battery ({percent}%). Connect AC power.");
                if !Command::new("/usr/bin/audio")
                    .arg("test")
                    .status()?
                    .success()
                {
                    eprintln!("<4>Could not play low battery tone.");
                }
            }
            Err(e) if e.kind() == ErrorKind::AlreadyExists => {}
            Err(e) => return Err(e.into()),
        }
    }
    Ok(())
}

fn run() -> Result {
    let args = env::args().skip(1).collect::<Vec<_>>();
    let args = args.iter().map(String::as_str).collect::<Vec<_>>();
    match args.as_slice() {
        [] | ["status"] => status(),
        ["brightness", value] => brightness(value),
        ["apply"] => select(None, None),
        ["check-low"] => check_low(),
        [name @ ("performance" | "balanced" | "powersave")] => select(Some(name), None),
        [
            name @ ("performance" | "balanced" | "powersave"),
            which @ ("ac" | "battery"),
        ] => select(Some(name), Some(which)),
        _ => Err(
            "usage: power status | performance|balanced|powersave [ac|battery] | brightness 1..100"
                .into(),
        ),
    }
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("power: {e}");
            ExitCode::FAILURE
        }
    }
}

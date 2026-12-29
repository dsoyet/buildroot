use inputx_pinyin::{L0Snapshot, PinyinDict};
use std::{
    env, fs,
    io::{self, Write},
    os::unix::fs::OpenOptionsExt,
    path::{Path, PathBuf},
};

pub const PAGE: usize = 5;

pub struct Engine {
    pub chinese: bool,
    pub input: String,
    pub page: usize,
    pub candidates: Vec<String>,
    dict: PinyinDict,
    mode: PathBuf,
    ranking: PathBuf,
}

fn user_file(var: &str, default: &str, name: &str) -> PathBuf {
    env::var_os(var)
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .unwrap_or_else(|| PathBuf::from(env::var_os("HOME").unwrap()).join(default))
        .join("pinyin")
        .join(name)
}

fn save(path: &Path, data: &str) {
    let tmp = path.with_extension(format!("tmp-{}", std::process::id()));
    let write = || -> io::Result<()> {
        fs::create_dir_all(path.parent().unwrap())?;
        let mut file = fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&tmp)?;
        file.write_all(data.as_bytes())?;
        fs::rename(&tmp, path)
    };
    if let Err(e) = write() {
        eprintln!("Cannot save {}: {e}", path.display());
    }
}

impl Engine {
    pub fn new() -> Self {
        let mode = user_file("XDG_CONFIG_HOME", ".config", "mode");
        let ranking = user_file("XDG_DATA_HOME", ".local/share", "ranking.tsv");
        let dict = PinyinDict::embedded();
        let mut snapshot = L0Snapshot::default();
        for line in fs::read_to_string(&ranking).unwrap_or_default().lines() {
            let mut fields = line.split('\t');
            if let (Some(key), Some(word), Some(value)) =
                (fields.next(), fields.next(), fields.next())
            {
                if value == "pin" {
                    snapshot.pins.push((key.into(), word.into()));
                } else if let Ok(count @ 1..=2) = value.parse::<u32>() {
                    snapshot.pick_counts.push((key.into(), word.into(), count));
                }
            }
        }
        dict.import_l0(snapshot);
        Self {
            chinese: fs::read_to_string(&mode).is_ok_and(|s| s.trim() == "zh"),
            input: String::new(),
            page: 0,
            candidates: Vec::new(),
            dict,
            mode,
            ranking,
        }
    }

    pub fn toggle(&mut self) {
        self.chinese = !self.chinese;
        save(&self.mode, if self.chinese { "zh\n" } else { "en\n" });
    }

    pub fn reset(&mut self) {
        self.input.clear();
        self.page = 0;
        self.candidates.clear();
    }

    pub fn update(&mut self) {
        self.page = 0;
        self.dict.lookup_into(&self.input, &mut self.candidates);
        if self.candidates.is_empty()
            && !self.input.is_empty()
            && let Some((_, word)) = self.dict.best_composition(&self.input)
        {
            self.candidates.push(word);
        }
    }

    pub fn select(&self, index: usize) -> Option<String> {
        let word = self.candidates.get(self.page * PAGE + index)?;
        self.dict.record_pick(&self.input, word);
        let snapshot = self.dict.export_l0();
        let mut data = String::new();
        for (code, text) in snapshot.pins {
            data.push_str(&format!("{code}\t{text}\tpin\n"));
        }
        for (code, text, count) in snapshot.pick_counts {
            data.push_str(&format!("{code}\t{text}\t{count}\n"));
        }
        save(&self.ranking, &data);
        Some(word.clone())
    }
}

pub fn punctuation(key: char) -> Option<char> {
    Some(match key {
        ',' => '，',
        '.' => '。',
        '?' => '？',
        '!' => '！',
        ':' => '：',
        ';' => '；',
        '\\' => '、',
        '(' => '（',
        ')' => '）',
        '<' => '《',
        '>' => '》',
        '[' => '【',
        ']' => '】',
        _ => return None,
    })
}

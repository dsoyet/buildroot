use alacritty_terminal::{
    Term,
    event::{EventListener, WindowSize},
    grid::Dimensions,
    index::{Column, Line, Point, Side},
    selection::{Selection, SelectionRange, SelectionType},
    term::{RenderableCursor, TermDamage, TermMode, cell::Cell, color::Colors, viewport_to_point},
    vte::ansi::{Color, Rgb},
};
use winit::{
    dpi::PhysicalPosition,
    event::KeyEvent,
    keyboard::{Key, ModifiersState, NamedKey as K},
};

#[derive(Clone, Copy)]
pub struct Size(pub WindowSize);

impl Dimensions for Size {
    fn columns(&self) -> usize {
        self.0.num_cols.into()
    }
    fn screen_lines(&self) -> usize {
        self.0.num_lines.into()
    }
    fn total_lines(&self) -> usize {
        self.screen_lines()
    }
}

impl Size {
    pub fn location(self, offset: usize, pos: PhysicalPosition<f64>) -> (Point, Side) {
        let x = pos.x / f64::from(self.0.cell_width);
        let y = pos.y / f64::from(self.0.cell_height);
        let pt = Point::new(
            (y as usize).min(self.screen_lines() - 1),
            Column((x as usize).min(self.columns() - 1)),
        );
        let side = if x > pt.column.0 as f64 + 0.5 {
            Side::Right
        } else {
            Side::Left
        };
        (viewport_to_point(offset, pt), side)
    }
}

// Keep the PTY lock only while taking a snapshot of changed rows. GPU work and
// font rasterization must not stall the reader or delay terminal responses.
pub struct Update {
    pub rows: Vec<(usize, Vec<Cell>)>,
    pub cursor: RenderableCursor,
    pub offset: usize,
    pub selection: Option<SelectionRange>,
    pub colors: Colors,
}

impl Update {
    pub fn take<T: EventListener>(
        term: &mut Term<T>,
        full: bool,
        old: Option<SelectionRange>,
    ) -> Self {
        let contents = term.renderable_content();
        let selection = contents.selection;
        let cursor = contents.cursor;
        let offset = contents.display_offset;
        let colors = *contents.colors;
        let mut dirty = vec![full || selection != old; term.screen_lines()];
        match term.damage() {
            TermDamage::Full => dirty.fill(true),
            TermDamage::Partial(lines) => {
                for l in lines {
                    dirty[l.line] = true;
                }
            }
        }
        term.reset_damage();
        let mut rows = Vec::new();
        for (i, changed) in dirty.into_iter().enumerate() {
            if changed {
                let row = &term.grid()[Line(i as i32 - offset as i32)];
                rows.push((
                    i,
                    (0..term.columns())
                        .map(|col| row[Column(col)].clone())
                        .collect(),
                ));
            }
        }
        Self {
            rows,
            cursor,
            offset,
            selection,
            colors,
        }
    }
}

pub fn select_word<T>(term: &mut Term<T>) {
    let mut point = term.grid().cursor.point;
    point.column = Column(point.column.0.saturating_sub(1));
    term.selection = Some(Selection::new(SelectionType::Semantic, point, Side::Left));
}

pub fn paste(text: &str, mode: TermMode) -> String {
    let text = text.replace("\r\n", "\n").replace('\r', "\n");
    if mode.contains(TermMode::BRACKETED_PASTE) {
        format!("\x1b[200~{}\x1b[201~", text.replace(['\x1b', '\u{9b}'], ""))
    } else {
        // Do not submit untrusted lines to a program without bracketed paste.
        text.chars()
            .map(|c| if c.is_control() { ' ' } else { c })
            .collect()
    }
}

pub fn key_sequence(event: &KeyEvent, mods: ModifiersState, mode: TermMode) -> Option<String> {
    let ctrl = mods.control_key();
    let shift = mods.shift_key();
    let alt = mods.alt_key();
    let modifier = 1 + shift as u8 + 2 * alt as u8 + 4 * ctrl as u8;
    let prefix = if alt { "\x1b" } else { "" };
    let simple = |s: &str| Some(format!("{prefix}{s}"));
    let Key::Named(key) = event.logical_key else {
        let s = event.text.as_deref()?;
        if ctrl && s.len() == 1 {
            let byte = s.as_bytes()[0].to_ascii_uppercase();
            match byte {
                b'@'..=b'_' => return simple(&char::from(byte & 31).to_string()),
                b'?' => return simple("\x7f"),
                _ => (),
            }
        }
        return simple(s);
    };
    let (code, end) = match key {
        K::Enter => return simple("\r"),
        K::Tab if shift => return Some("\x1b[Z".into()),
        K::Tab => return simple("\t"),
        K::Space => return simple(if ctrl { "\0" } else { " " }),
        K::Backspace => return simple(if ctrl { "\x08" } else { "\x7f" }),
        K::Escape => return simple("\x1b"),
        K::ArrowUp => (1, 'A'),
        K::ArrowDown => (1, 'B'),
        K::ArrowRight => (1, 'C'),
        K::ArrowLeft => (1, 'D'),
        K::Home => (1, 'H'),
        K::End => (1, 'F'),
        K::Insert => (2, '~'),
        K::Delete => (3, '~'),
        K::PageUp => (5, '~'),
        K::PageDown => (6, '~'),
        K::F1 => (1, 'P'),
        K::F2 => (1, 'Q'),
        K::F3 => (1, 'R'),
        K::F4 => (1, 'S'),
        K::F5 => (15, '~'),
        K::F6 => (17, '~'),
        K::F7 => (18, '~'),
        K::F8 => (19, '~'),
        K::F9 => (20, '~'),
        K::F10 => (21, '~'),
        K::F11 => (23, '~'),
        K::F12 => (24, '~'),
        _ => return None,
    };
    Some(if modifier > 1 {
        format!("\x1b[{code};{modifier}{end}")
    } else if end == '~' {
        format!("\x1b[{code}~")
    } else if mode.contains(TermMode::APP_CURSOR) || ('P'..='S').contains(&end) {
        format!("\x1bO{end}")
    } else {
        format!("\x1b[{end}")
    })
}

pub const BACKGROUND: [u8; 3] = [19, 24, 33];

pub fn indexed(colors: &Colors, i: usize) -> [u8; 3] {
    const BASE: [[u8; 3]; 16] = [
        [35, 40, 48],
        [240, 115, 115],
        [132, 203, 145],
        [242, 198, 110],
        [113, 165, 245],
        [199, 145, 246],
        [94, 205, 209],
        [208, 217, 230],
        [110, 123, 142],
        [255, 154, 154],
        [163, 230, 173],
        [255, 221, 150],
        [150, 191, 255],
        [224, 179, 255],
        [139, 231, 235],
        [248, 250, 255],
    ];
    if i < alacritty_terminal::term::color::COUNT
        && let Some(Rgb { r, g, b }) = colors[i]
    {
        return [r, g, b];
    }
    match i {
        0..=15 => BASE[i],
        16..=231 => {
            let value = |n| [0, 95, 135, 175, 215, 255][n % 6];
            let k = i - 16;
            [value(k / 36), value(k / 6), value(k)]
        }
        232..=255 => [8 + 10 * (i - 232) as u8; 3],
        257 => BACKGROUND,
        259..=266 => BASE[i - 259].map(|c| c / 2),
        267 => BASE[15],
        268 => BASE[7].map(|c| c / 2),
        _ => [223, 231, 241],
    }
}

pub fn rgb(colors: &Colors, color: Color) -> [u8; 3] {
    match color {
        Color::Spec(Rgb { r, g, b }) => [r, g, b],
        Color::Named(name) => indexed(colors, name as usize),
        Color::Indexed(index) => indexed(colors, index as usize),
    }
}

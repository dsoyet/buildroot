mod font;
mod pty;
mod render;
mod terminal;

use alacritty_terminal::{
    event::Event,
    grid::Scroll,
    selection::{Selection, SelectionRange, SelectionType},
    term::{TermMode, point_to_viewport},
    vte::ansi::Rgb,
};
use anyhow::{Context, Result, bail, ensure};
use font::Fonts;
use pty::Session;
use render::Renderer;
use serde::Deserialize;
use smithay_clipboard::Clipboard;
use std::{
    env, fs, io,
    path::{Path, PathBuf},
    sync::Arc,
};
use terminal::{Size, Update};
use winit::{
    application::ApplicationHandler,
    dpi::{LogicalSize, PhysicalPosition, PhysicalSize},
    event::{ElementState, Ime, KeyEvent, MouseButton, MouseScrollDelta, WindowEvent},
    event_loop::{ActiveEventLoop, EventLoop, EventLoopProxy},
    keyboard::{KeyCode as Code, ModifiersState, PhysicalKey},
    platform::wayland::WindowAttributesExtWayland,
    raw_window_handle::{HasDisplayHandle, RawDisplayHandle},
    window::{Window, WindowId},
};

#[derive(Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Settings {
    font_size: i32,
    scrollback: usize,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            font_size: 16,
            scrollback: 10_000,
        }
    }
}

impl Settings {
    fn load(home: &Path) -> Result<Self> {
        let path = env::var_os("XDG_CONFIG_HOME")
            .map(PathBuf::from)
            .filter(|path| path.is_absolute())
            .unwrap_or_else(|| home.join(".config"))
            .join("terminal/config.json");
        match fs::read(&path) {
            Ok(bytes) => {
                let s: Self =
                    serde_json::from_slice(&bytes).with_context(|| path.display().to_string())?;
                ensure!(
                    (8..=48).contains(&s.font_size) && s.scrollback <= 100_000,
                    "Expected font_size 8..48 and scrollback 0..100000"
                );
                Ok(s)
            }
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(Self::default()),
            Err(e) => Err(e.into()),
        }
    }
}

// Each Niri window owns an independent process, Vulkan surface and PTY.
struct Terminal {
    clipboard: Clipboard,
    session: Session,
    renderer: Renderer,
    window: Arc<Window>,
    fonts: Fonts,
    size: Size,
    default_size: i32,
    font_size: i32,
    mods: ModifiersState,
    mouse: PhysicalPosition<f64>,
    dragging: bool,
    wheel: f64,
    preedit: String,
    ime_area: Option<(PhysicalPosition<u32>, PhysicalSize<u32>)>,
    focused: bool,
    full: bool,
    selection: Option<SelectionRange>,
}

impl Terminal {
    fn open(el: &ActiveEventLoop, proxy: EventLoopProxy<Event>) -> Result<Self> {
        let home = PathBuf::from(env::var_os("HOME").context("Missing HOME")?);
        let settings = Settings::load(&home).unwrap_or_else(|e| {
            eprintln!("Ignoring terminal configuration: {e:#}");
            Settings::default()
        });
        let mut args = env::args_os().skip(1);
        let directory = args.next().map(PathBuf::from).unwrap_or(home);
        ensure!(
            directory.is_dir() && args.next().is_none(),
            "Usage: terminal [DIRECTORY]"
        );
        let window = Arc::new(
            el.create_window(
                Window::default_attributes()
                    .with_name("terminal", "terminal")
                    .with_title("Terminal")
                    .with_inner_size(LogicalSize::new(840., 560.))
                    .with_min_inner_size(LogicalSize::new(240., 140.)),
            )?,
        );
        window.set_ime_allowed(true);
        let RawDisplayHandle::Wayland(handle) = window.display_handle()?.as_raw() else {
            bail!("Wayland required")
        };
        // Clipboard drops before window, and exiting() drops both before winit
        // destroys its wl_display.
        let clipboard = unsafe { Clipboard::new(handle.display.as_ptr()) };
        let renderer = pollster::block_on(Renderer::new(window.clone()))?;
        let mut fonts = Fonts::new()?;
        let font_size = settings.font_size;
        let size = fonts.layout(
            window.inner_size(),
            font_size as f32 * window.scale_factor() as f32,
        );
        let session = Session::open(proxy, size, directory, settings.scrollback)?;
        window.request_redraw();
        Ok(Self {
            clipboard,
            session,
            renderer,
            window,
            fonts,
            size,
            default_size: font_size,
            font_size,
            mods: ModifiersState::empty(),
            mouse: PhysicalPosition::default(),
            dragging: false,
            wheel: 0.,
            preedit: String::new(),
            ime_area: None,
            focused: false,
            full: true,
            selection: None,
        })
    }

    fn resize(&mut self) {
        let size = self.window.inner_size();
        if size.width == 0 || size.height == 0 {
            return;
        }
        self.renderer.resize(size);
        self.size = self.fonts.layout(
            size,
            self.font_size as f32 * self.window.scale_factor() as f32,
        );
        self.session.resize(self.size);
        self.full = true;
        self.window.request_redraw();
    }

    fn redraw(&mut self) -> Result<()> {
        let size = self.window.inner_size();
        if size.width == 0 || size.height == 0 {
            return Ok(());
        }
        for attempt in 0..2 {
            let data = Update::take(&mut *self.session.term.lock(), self.full, self.selection);
            self.selection = data.selection;
            if self.focused
                && let Some(p) = point_to_viewport(data.offset, data.cursor.point)
            {
                let width = self.size.0.cell_width as u32;
                let height = self.size.0.cell_height as u32;
                let area = (
                    PhysicalPosition::new(width * p.column.0 as u32, height * p.line as u32),
                    PhysicalSize::new(width, height),
                );
                if self.ime_area != Some(area) {
                    self.window.set_ime_cursor_area(area.0, area.1);
                    self.ime_area = Some(area);
                }
            }
            if self
                .renderer
                .update(
                    &data,
                    &mut self.fonts,
                    self.size,
                    &self.preedit,
                    self.focused,
                )
                .is_some()
            {
                self.full = false;
                return self.renderer.draw(&self.window);
            }
            ensure!(attempt == 0, "Visible glyphs exceed atlas capacity");
            self.fonts.clear();
            self.full = true;
        }
        unreachable!()
    }

    fn input(&mut self, text: String) {
        {
            let mut term = self.session.term.lock();
            term.selection = None;
            if term.grid().display_offset() > 0 {
                term.scroll_display(Scroll::Bottom);
            }
        }
        self.session.write(text);
        self.window.request_redraw();
    }

    fn zoom(&mut self, delta: i32) {
        self.font_size = if delta == 0 {
            self.default_size
        } else {
            (self.font_size + delta).clamp(8, 48)
        };
        self.resize();
    }

    fn scroll(&self, scroll: Scroll) {
        self.session.term.lock().scroll_display(scroll);
        self.window.request_redraw();
    }

    fn key(&mut self, event: KeyEvent) {
        let ctrl = self.mods.control_key();
        let shift = self.mods.shift_key();
        let mode = self.session.mode();
        if let PhysicalKey::Code(code) = event.physical_key {
            match code {
                Code::KeyC if ctrl && shift => {
                    if let Some(text) = self
                        .session
                        .term
                        .lock()
                        .selection_to_string()
                        .filter(|s| !s.is_empty())
                    {
                        self.clipboard.store(text);
                    }
                    return;
                }
                Code::KeyV if ctrl && shift => {
                    match self.clipboard.load() {
                        Ok(text) => self.input(terminal::paste(&text, mode)),
                        Err(e) => eprintln!("Cannot paste: {e}"),
                    }
                    return;
                }
                Code::ArrowLeft if ctrl && shift => {
                    terminal::select_word(&mut self.session.term.lock());
                    return self.window.request_redraw();
                }
                Code::Equal | Code::NumpadAdd if ctrl => return self.zoom(1),
                Code::Minus | Code::NumpadSubtract if ctrl => return self.zoom(-1),
                Code::Digit0 if ctrl => return self.zoom(0),
                Code::PageUp if shift => return self.scroll(Scroll::PageUp),
                Code::PageDown if shift => return self.scroll(Scroll::PageDown),
                Code::End if shift => return self.scroll(Scroll::Bottom),
                _ => (),
            }
        }
        if let Some(text) = terminal::key_sequence(&event, self.mods, mode) {
            self.input(text);
        }
    }

    fn select(&self, start: bool) {
        let mut term = self.session.term.lock();
        let (point, side) = self.size.location(term.grid().display_offset(), self.mouse);
        if start {
            term.selection = Some(Selection::new(SelectionType::Simple, point, side));
        } else if let Some(selection) = &mut term.selection {
            selection.update(point, side);
        }
        self.window.request_redraw();
    }

    fn wheel(&mut self, delta: MouseScrollDelta) {
        self.wheel += match delta {
            MouseScrollDelta::LineDelta(_, y) => f64::from(y),
            MouseScrollDelta::PixelDelta(pos) => pos.y / f64::from(self.size.0.cell_height),
        };
        let lines = self.wheel as i32;
        if lines == 0 {
            return;
        }
        self.wheel -= lines as f64;
        if self.mods.control_key() {
            return self.zoom(lines.signum());
        }
        if self.session.mode().contains(TermMode::ALT_SCREEN) && !self.mods.shift_key() {
            let key = if lines > 0 { 'A' } else { 'B' };
            let prefix = if self.session.mode().contains(TermMode::APP_CURSOR) {
                'O'
            } else {
                '['
            };
            self.input(format!("\x1b{prefix}{key}").repeat(lines.unsigned_abs().min(24) as usize));
        } else {
            self.scroll(Scroll::Delta(lines));
        }
    }

    fn event(&mut self, event: WindowEvent) -> Result<()> {
        match event {
            WindowEvent::RedrawRequested => self.redraw()?,
            WindowEvent::Resized(_) | WindowEvent::ScaleFactorChanged { .. } => self.resize(),
            WindowEvent::Focused(focused) => {
                self.focused = focused;
                self.ime_area = None;
                if !focused {
                    self.mods = ModifiersState::empty();
                    self.dragging = false;
                    self.preedit.clear();
                }
                if self.session.mode().contains(TermMode::FOCUS_IN_OUT) {
                    self.session
                        .write(if focused { "\x1b[I" } else { "\x1b[O" }.into());
                }
                self.window.request_redraw();
            }
            WindowEvent::ModifiersChanged(mods) => self.mods = mods.state(),
            WindowEvent::KeyboardInput {
                event,
                is_synthetic: false,
                ..
            } if event.state.is_pressed() => self.key(event),
            WindowEvent::Ime(Ime::Commit(text)) => {
                self.preedit.clear();
                self.input(text);
            }
            WindowEvent::Ime(Ime::Preedit(text, _)) => {
                self.preedit = text;
                self.window.request_redraw();
            }
            WindowEvent::Ime(Ime::Disabled) => {
                self.preedit.clear();
                self.window.request_redraw();
            }
            WindowEvent::MouseWheel { delta, .. } => self.wheel(delta),
            WindowEvent::CursorMoved { position, .. } => {
                self.mouse = position;
                if self.dragging {
                    self.select(false);
                }
            }
            WindowEvent::MouseInput {
                state,
                button: MouseButton::Left,
                ..
            } => {
                self.dragging = state == ElementState::Pressed;
                self.select(self.dragging);
            }
            _ => (),
        }
        Ok(())
    }
}

struct App {
    proxy: EventLoopProxy<Event>,
    terminal: Option<Terminal>,
    error: Option<anyhow::Error>,
}

impl ApplicationHandler<Event> for App {
    fn resumed(&mut self, el: &ActiveEventLoop) {
        if self.terminal.is_none() {
            match Terminal::open(el, self.proxy.clone()) {
                Ok(t) => self.terminal = Some(t),
                Err(e) => {
                    self.error = Some(e);
                    el.exit();
                }
            }
        }
    }

    fn user_event(&mut self, el: &ActiveEventLoop, event: Event) {
        let Some(t) = &mut self.terminal else {
            return;
        };
        match event {
            Event::Wakeup => t.window.request_redraw(),
            Event::Exit | Event::ChildExit(_) => el.exit(),
            Event::PtyWrite(text) => t.session.write(text),
            Event::TextAreaSizeRequest(reply) => t.session.write(reply(t.size.0)),
            Event::ColorRequest(i, reply) => {
                let [r, g, b] = terminal::indexed(t.session.term.lock().colors(), i);
                t.session.write(reply(Rgb { r, g, b }));
            }
            Event::Title(title) => t.window.set_title(&title),
            Event::ResetTitle => t.window.set_title("Terminal"),
            _ => (),
        }
    }

    fn window_event(&mut self, el: &ActiveEventLoop, _: WindowId, event: WindowEvent) {
        if matches!(event, WindowEvent::CloseRequested | WindowEvent::Destroyed) {
            el.exit();
        } else if let Some(t) = &mut self.terminal
            && let Err(e) = t.event(event)
        {
            self.error = Some(e);
            el.exit();
        }
    }

    fn exiting(&mut self, _: &ActiveEventLoop) {
        self.terminal = None;
    }
}

fn main() -> Result<()> {
    // SAFETY: geteuid has no preconditions.
    ensure!(
        unsafe { libc::geteuid() } != 0,
        "Start Terminal as the desktop user"
    );
    let el = EventLoop::with_user_event().build()?;
    let mut app = App {
        proxy: el.create_proxy(),
        terminal: None,
        error: None,
    };
    el.run_app(&mut app)?;
    match app.error {
        Some(e) => Err(e),
        None => Ok(()),
    }
}

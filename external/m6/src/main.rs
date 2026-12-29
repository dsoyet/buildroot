mod engine;
mod popup;

use engine::{Engine, PAGE, punctuation};
use popup::Popup;
use std::{collections::HashSet, os::fd::AsFd};
use wayland_client::{
    Connection, Dispatch, QueueHandle, WEnum, delegate_noop,
    globals::{GlobalListContents, registry_queue_init},
    protocol::{
        wl_compositor::WlCompositor,
        wl_keyboard::{KeyState, KeymapFormat},
        wl_region::WlRegion,
        wl_registry,
        wl_seat::WlSeat,
        wl_surface::WlSurface,
    },
};
use wayland_protocols::wp::text_input::zv3::client::zwp_text_input_v3::{
    ChangeCause, ContentHint, ContentPurpose,
};
use wayland_protocols_misc::{
    zwp_input_method_v2::client::{
        zwp_input_method_keyboard_grab_v2::{
            Event as KeyEvent, ZwpInputMethodKeyboardGrabV2 as Grab,
        },
        zwp_input_method_manager_v2::ZwpInputMethodManagerV2 as Manager,
        zwp_input_method_v2::{Event, ZwpInputMethodV2 as Method},
        zwp_input_popup_surface_v2::ZwpInputPopupSurfaceV2 as Role,
    },
    zwp_virtual_keyboard_v1::client::{
        zwp_virtual_keyboard_manager_v1::ZwpVirtualKeyboardManagerV1 as KeyboardManager,
        zwp_virtual_keyboard_v1::ZwpVirtualKeyboardV1 as Keyboard,
    },
};
use xkbcommon::xkb::{self, Keysym};

#[derive(Default)]
struct Context {
    active: bool,
    private: bool,
    reset: bool,
    external_edit: bool,
}

struct State {
    im: Method,
    keyboard: Keyboard,
    grab: Option<Grab>,
    keymap: Option<xkb::State>,
    consumed: HashSet<u32>,
    serial: u32,
    pending: Context,
    engine: Engine,
    redraw: bool,
}

impl State {
    fn finish(&mut self, text: String) {
        if text.is_empty() {
            self.im.set_preedit_string(String::new(), 0, 0);
        } else {
            self.im.commit_string(text);
        }
        self.im.commit(self.serial);
        self.engine.reset();
        self.redraw = true;
    }

    fn cancel(&mut self) {
        if !self.engine.input.is_empty() {
            self.finish(String::new());
        }
    }

    fn preedit(&mut self) {
        self.engine.update();
        let end = self.engine.input.len() as i32;
        self.im
            .set_preedit_string(self.engine.input.clone(), end, end);
        self.im.commit(self.serial);
        self.redraw = true;
    }

    // Return true only for keys handled here. Forward all other keys unchanged.
    fn press(&mut self, key: u32) -> bool {
        let Some(map) = &self.keymap else {
            return false;
        };
        let sym = map.key_get_one_sym((key + 8).into());
        let held = |name: &str| map.mod_name_is_active(name, xkb::STATE_MODS_EFFECTIVE);
        if sym.is_modifier_key() {
            return false;
        }
        if held(xkb::MOD_NAME_ALT) || held(xkb::MOD_NAME_LOGO) || held(xkb::MOD_NAME_CTRL) {
            let toggle = sym == Keysym::space
                && held(xkb::MOD_NAME_CTRL)
                && !held(xkb::MOD_NAME_SHIFT)
                && !held(xkb::MOD_NAME_ALT)
                && !held(xkb::MOD_NAME_LOGO);
            self.cancel();
            if toggle {
                self.engine.toggle();
            }
            return toggle;
        }
        if !self.engine.chinese {
            return false;
        }
        let ch = sym.key_char().unwrap_or_default();
        if ch.is_ascii_lowercase() {
            if self.engine.input.len() < 32 {
                self.engine.input.push(ch);
                self.preedit();
            }
            return true;
        }

        let composing = !self.engine.input.is_empty();
        if let Some(mark) = punctuation(ch) {
            let mut text = if composing {
                self.engine
                    .select(0)
                    .unwrap_or_else(|| self.engine.input.clone())
            } else {
                String::new()
            };
            text.push(mark);
            self.finish(text);
            return true;
        }
        if !composing {
            return false;
        }

        match sym {
            Keysym::Escape => self.cancel(),
            Keysym::BackSpace => {
                self.engine.input.pop();
                self.preedit();
            }
            Keysym::Return | Keysym::KP_Enter => self.finish(self.engine.input.clone()),
            Keysym::Page_Up | Keysym::minus => {
                self.engine.page = self.engine.page.saturating_sub(1);
                self.redraw = true;
            }
            Keysym::Page_Down | Keysym::equal => {
                if (self.engine.page + 1) * PAGE < self.engine.candidates.len() {
                    self.engine.page += 1;
                    self.redraw = true;
                }
            }
            _ if ch == ' ' || ch.is_ascii_digit() => {
                let n = if ch == ' ' {
                    1
                } else {
                    ch as usize - '0' as usize
                };
                if (1..=PAGE).contains(&n)
                    && let Some(text) = self.engine.select(n - 1)
                {
                    self.finish(text);
                }
            }
            _ => {
                self.cancel();
                return false;
            }
        }
        true
    }
}

impl Dispatch<Method, ()> for State {
    fn event(
        s: &mut Self,
        _: &Method,
        event: Event,
        _: &(),
        _: &Connection,
        qh: &QueueHandle<Self>,
    ) {
        match event {
            Event::Activate => {
                s.pending = Context {
                    active: true,
                    reset: true,
                    ..Context::default()
                }
            }
            Event::Deactivate => {
                s.pending = Context {
                    reset: true,
                    ..Context::default()
                }
            }
            Event::ContentType { hint, purpose } => {
                s.pending.private = hint.into_result().is_ok_and(|h| {
                    h.intersects(ContentHint::HiddenText | ContentHint::SensitiveData)
                }) || matches!(
                    purpose,
                    WEnum::Value(ContentPurpose::Password | ContentPurpose::Pin)
                );
            }
            Event::TextChangeCause {
                cause: WEnum::Value(ChangeCause::Other),
            } => s.pending.external_edit = true,
            Event::Done => {
                s.serial = s.serial.wrapping_add(1);
                if s.pending.reset || s.pending.private {
                    s.redraw |= !s.engine.input.is_empty();
                    s.engine.reset();
                } else if s.pending.external_edit {
                    s.cancel();
                }
                s.pending.reset = false;
                s.pending.external_edit = false;
                if s.pending.active && !s.pending.private {
                    s.grab.get_or_insert_with(|| s.im.grab_keyboard(qh, ()));
                } else if let Some(grab) = s.grab.take() {
                    grab.release();
                    s.keymap = None;
                    s.consumed.clear();
                }
            }
            Event::Unavailable => {
                eprintln!("Input method unavailable");
                std::process::exit(1);
            }
            _ => {}
        }
    }
}

impl Dispatch<Grab, ()> for State {
    fn event(
        s: &mut Self,
        grab: &Grab,
        event: KeyEvent,
        _: &(),
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if s.grab.as_ref() != Some(grab) {
            return;
        }
        match event {
            KeyEvent::Keymap {
                format: WEnum::Value(KeymapFormat::XkbV1),
                fd,
                size,
            } => {
                s.keyboard
                    .keymap(KeymapFormat::XkbV1 as u32, fd.as_fd(), size);
                let context = xkb::Context::new(xkb::CONTEXT_NO_FLAGS);
                // The compositor owns the immutable XKB mapping for this grab.
                let map = unsafe {
                    xkb::Keymap::new_from_fd(
                        &context,
                        fd,
                        size as usize,
                        xkb::KEYMAP_FORMAT_TEXT_V1,
                        xkb::KEYMAP_COMPILE_NO_FLAGS,
                    )
                };
                s.keymap = map.ok().flatten().map(|m| xkb::State::new(&m));
            }
            KeyEvent::Modifiers {
                mods_depressed,
                mods_latched,
                mods_locked,
                group,
                ..
            } => {
                if let Some(map) = &mut s.keymap {
                    map.update_mask(mods_depressed, mods_latched, mods_locked, 0, 0, group);
                }
                s.keyboard
                    .modifiers(mods_depressed, mods_latched, mods_locked, group);
            }
            KeyEvent::Key {
                key,
                time,
                state: WEnum::Value(state),
                ..
            } => {
                if state == KeyState::Pressed && s.press(key) {
                    s.consumed.insert(key);
                } else if state != KeyState::Released || !s.consumed.remove(&key) {
                    s.keyboard.key(time, key, state as u32);
                }
            }
            _ => {}
        }
    }
}

impl Dispatch<wl_registry::WlRegistry, GlobalListContents> for State {
    fn event(
        _: &mut Self,
        _: &wl_registry::WlRegistry,
        _: wl_registry::Event,
        _: &GlobalListContents,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
    }
}

delegate_noop!(State: ignore WlCompositor);
delegate_noop!(State: ignore WlSeat);
delegate_noop!(State: ignore WlSurface);
delegate_noop!(State: ignore WlRegion);
delegate_noop!(State: ignore Role);
delegate_noop!(State: ignore Manager);
delegate_noop!(State: ignore KeyboardManager);
delegate_noop!(State: ignore Keyboard);

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let conn = Connection::connect_to_env()?;
    let (globals, mut queue) = registry_queue_init::<State>(&conn)?;
    let qh = queue.handle();
    let seat: WlSeat = globals.bind(&qh, 1..=1, ())?;
    let manager: Manager = globals.bind(&qh, 1..=1, ())?;
    let vk: KeyboardManager = globals.bind(&qh, 1..=1, ())?;
    let compositor: WlCompositor = globals.bind(&qh, 1..=4, ())?;
    let im = manager.get_input_method(&seat, &qh, ());
    let surface = compositor.create_surface(&qh, ());
    let empty = compositor.create_region(&qh, ());
    surface.set_input_region(Some(&empty));
    empty.destroy();
    let _role = im.get_input_popup_surface(&surface, &qh, ());
    let mut state = State {
        im,
        keyboard: vk.create_virtual_keyboard(&seat, &qh, ()),
        grab: None,
        keymap: None,
        consumed: HashSet::new(),
        serial: 0,
        pending: Context::default(),
        engine: Engine::new(),
        redraw: false,
    };
    let mut popup = None;
    loop {
        queue.blocking_dispatch(&mut state)?;
        if std::mem::take(&mut state.redraw) {
            if state.engine.input.is_empty() {
                surface.attach(None, 0, 0);
                surface.commit();
            } else {
                if popup.is_none() {
                    popup = Some(Popup::new(&conn, &surface)?);
                }
                popup.as_ref().unwrap().draw(&state.engine)?;
            }
        }
    }
}

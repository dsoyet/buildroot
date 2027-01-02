mod wire;

use rustix::{
    event::{PollFd, PollFlags, Timespec, poll},
    fs::{OFlags, fcntl_getfl, fcntl_setfl},
    pipe::{PipeFlags, pipe_with},
};
use std::{
    fs::{File, OpenOptions},
    io::{self, Read, Write},
    os::{fd::AsFd, unix::fs::FileTypeExt},
    sync::Mutex,
    time::{Duration, Instant},
};
use wayland_client::{
    Connection, Dispatch, Proxy, QueueHandle, delegate_noop, event_created_child,
    globals::{GlobalListContents, registry_queue_init},
    protocol::{wl_registry, wl_seat::WlSeat},
};
use wayland_protocols::ext::data_control::v1::client::{
    ext_data_control_device_v1::{self as device, ExtDataControlDeviceV1 as Device},
    ext_data_control_manager_v1::ExtDataControlManagerV1 as Manager,
    ext_data_control_offer_v1::{self as offer, ExtDataControlOfferV1 as Offer},
    ext_data_control_source_v1::{self as source, ExtDataControlSourceV1 as Source},
};
use wire::*;

const PORT: &str = "/dev/virtio-ports/com.redhat.spice.0";
const MIME: [&str; 3] = ["text/plain;charset=utf-8", "UTF8_STRING", "text/plain"];
// Smithay reports our own set_selection back to this same data device.
const MARKER: &str = "application/x-m8-clipboard-owner";
const WAIT: Duration = Duration::from_secs(3);

#[derive(Default)]
struct Formats {
    own: bool,
    text: Option<(usize, String)>,
}

impl Formats {
    fn add(&mut self, mime: String) {
        self.own |= mime == MARKER;
        if let Some(rank) = MIME.iter().position(|s| s.eq_ignore_ascii_case(&mime))
            && self.text.as_ref().is_none_or(|(old, _)| rank < *old)
        {
            self.text = Some((rank, mime));
        }
    }
}

struct State {
    device: Device,
    manager: Manager,
    guest: Option<(Offer, String)>,
    host: Option<Source>,
    readers: Vec<File>,
    requested: Option<Instant>,
    announce: Option<u32>,
    ready: bool,
    finished: bool,
}

impl State {
    fn drop_guest(&mut self) {
        if let Some((offer, _)) = self.guest.take() {
            offer.destroy();
        }
        self.announce = None;
    }

    fn drop_host(&mut self) {
        if let Some(source) = self.host.take() {
            source.destroy();
        }
        self.readers.clear();
        self.requested = None;
    }

    fn selection(&mut self, id: Option<Offer>) {
        // Smithay cancels a replaced source before broadcasting the new offer.
        // While our current source is live, a queued offer predates it or is its echo.
        if self.host.is_some() {
            if let Some(offer) = id {
                offer.destroy();
            }
            return;
        }
        let mut next = None;
        if let Some(offer) = id {
            let formats = offer.data::<Mutex<Formats>>().unwrap().lock().unwrap();
            if formats.own {
                offer.destroy();
                return;
            }
            if let Some((_, mime)) = &formats.text {
                next = Some((offer.clone(), mime.clone()));
            } else {
                offer.destroy();
            }
        }
        let released = self.guest.is_some() && next.is_none();
        self.drop_guest();
        if next.is_some() {
            self.announce = Some(GRAB);
        } else if released {
            self.announce = Some(RELEASE);
        }
        self.guest = next;
    }

    fn host_message(
        &mut self,
        port: &File,
        conn: &Connection,
        qh: &QueueHandle<Self>,
    ) -> io::Result<()> {
        let (kind, payload) = receive(port)?;
        if kind == CAPS {
            if payload.len() < 8 || word(&payload[4..]) & FEATURES != FEATURES {
                return Err(io::ErrorKind::Unsupported.into());
            }
            if word(&payload) != 0 {
                send(port, CAPS, &[])?;
            }
            self.ready = true;
            return Ok(());
        }
        if !self.ready || payload.len() < 4 || word(&payload) != 0 {
            return Ok(());
        }
        let body = &payload[4..];
        match kind {
            GRAB if body.chunks_exact(4).any(|f| word(f) == 1) => {
                self.drop_guest();
                let src = self.manager.create_data_source(qh, ());
                for mime in MIME.into_iter().chain([MARKER]) {
                    src.offer(mime.into());
                }
                self.device.set_selection(Some(&src));
                // Destroy the previous source only after replacing the selection.
                self.drop_host();
                self.host = Some(src);
            }
            RELEASE | GRAB if self.host.is_some() => {
                self.device.set_selection(None);
                self.drop_host();
            }
            REQUEST if body.len() == 4 && word(body) == 1 => {
                if let Some((offer, mime)) = &self.guest {
                    // Flush before waiting for the application to write the pipe.
                    let (read, write) = pipe_with(PipeFlags::CLOEXEC)?;
                    offer.receive(mime.clone(), write.as_fd());
                    drop(write);
                    conn.flush().map_err(io::Error::other)?;
                    let mut bytes = Vec::new();
                    let file = File::from(read);
                    if transfer(&file, PollFlags::IN, || {
                        let mut buf = [0; 16384];
                        let n = (&file).read(&mut buf)?;
                        bytes.extend(&buf[..n]);
                        Ok(n == 0 || bytes.len() > LIMIT)
                    })
                    .is_ok()
                        && utf8(&bytes)
                        && !bytes.is_empty()
                    {
                        return send(port, DATA, &bytes);
                    }
                    self.drop_guest();
                    send(port, RELEASE, &[])?;
                }
            }
            DATA if self.requested.take().is_some() => {
                if body.len() >= 4 && word(body) == 1 && utf8(&body[4..]) {
                    for file in self.readers.drain(..) {
                        let mut rest = &body[4..];
                        let _ = transfer(&file, PollFlags::OUT, || {
                            let n = (&file).write(rest)?;
                            rest = &rest[n..];
                            Ok(rest.is_empty() || n == 0)
                        });
                    }
                } else {
                    self.readers.clear();
                }
            }
            _ => {}
        }
        Ok(())
    }
}

fn transfer(
    file: &File,
    flags: PollFlags,
    mut step: impl FnMut() -> io::Result<bool>,
) -> io::Result<()> {
    fcntl_setfl(file, fcntl_getfl(file)? | OFlags::NONBLOCK)?;
    let start = Instant::now();
    let mut fds = [PollFd::new(file, flags)];
    loop {
        let remaining = WAIT.saturating_sub(start.elapsed());
        if remaining.is_zero()
            || poll(&mut fds, Some(&Timespec::try_from(remaining).unwrap()))? == 0
        {
            return Err(io::ErrorKind::TimedOut.into());
        }
        if step()? {
            return Ok(());
        }
    }
}

impl Dispatch<Device, ()> for State {
    event_created_child!(State, Device, [device::EVT_DATA_OFFER_OPCODE => (Offer, Mutex::new(Formats::default()))]);
    fn event(
        state: &mut Self,
        _: &Device,
        event: device::Event,
        _: &(),
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        match event {
            device::Event::Selection { id } => state.selection(id),
            device::Event::PrimarySelection { id: Some(offer) } => offer.destroy(),
            device::Event::Finished => state.finished = true,
            _ => {}
        }
    }
}

impl Dispatch<Offer, Mutex<Formats>> for State {
    fn event(
        _: &mut Self,
        _: &Offer,
        event: offer::Event,
        formats: &Mutex<Formats>,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if let offer::Event::Offer { mime_type } = event {
            formats.lock().unwrap().add(mime_type);
        }
    }
}

impl Dispatch<Source, ()> for State {
    fn event(
        state: &mut Self,
        src: &Source,
        event: source::Event,
        _: &(),
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if state.host.as_ref() != Some(src) {
            return;
        }
        match event {
            source::Event::Send { mime_type, fd }
                if MIME.contains(&mime_type.as_str()) && state.readers.len() < 8 =>
            {
                state.readers.push(File::from(fd));
            }
            source::Event::Cancelled => state.drop_host(),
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
delegate_noop!(State: ignore WlSeat);
delegate_noop!(State: ignore Manager);

fn main() -> Result<(), Box<dyn std::error::Error>> {
    if rustix::process::geteuid().is_root() {
        return Err("Requires the desktop user".into());
    }
    let conn = Connection::connect_to_env()?;
    let (globals, mut queue) = registry_queue_init::<State>(&conn)?;
    let qh = queue.handle();
    let seat: WlSeat = globals.bind(&qh, 1..=1, ())?;
    let manager: Manager = globals.bind(&qh, 1..=1, ())?;
    let mut state = State {
        device: manager.get_data_device(&seat, &qh, ()),
        manager,
        guest: None,
        host: None,
        readers: vec![],
        requested: None,
        announce: None,
        ready: false,
        finished: false,
    };
    queue.roundtrip(&mut state)?;
    let port = OpenOptions::new().read(true).write(true).open(PORT)?;
    if !port.metadata()?.file_type().is_char_device() {
        return Err("Invalid VirtIO port".into());
    }
    loop {
        queue.dispatch_pending(&mut state)?;
        if state.finished {
            return Err("Data control device stopped".into());
        }
        queue.flush()?;
        if state.ready
            && let Some(kind) = state.announce.take()
        {
            send(&port, kind, &[])?;
        }
        if !state.readers.is_empty() && state.requested.is_none() {
            send(&port, REQUEST, &[])?;
            state.requested = Some(Instant::now());
        }
        let Some(guard) = queue.prepare_read() else {
            continue;
        };
        let timeout = state
            .requested
            .map(|t| Timespec::try_from(WAIT.saturating_sub(t.elapsed())).unwrap());
        let mut fds = [
            PollFd::new(&conn, PollFlags::IN),
            PollFd::new(&port, PollFlags::IN),
        ];
        if poll(&mut fds, timeout.as_ref())? == 0 {
            state.readers.clear();
            state.requested = None;
            continue;
        }
        if !fds[0].revents().is_empty() {
            guard.read()?;
        } else {
            drop(guard);
        }
        if !fds[1].revents().is_empty() {
            state.host_message(&port, &conn, &qh)?;
        }
    }
}

#[test]
fn formats() {
    let mut types = Formats::default();
    types.add("image/png".into());
    assert!(types.text.is_none());
    for mime in ["text/plain;charset=UTF-8", "text/plain", MARKER] {
        types.add(mime.into());
    }
    assert!(types.own);
    assert_eq!(types.text.unwrap().1, "text/plain;charset=UTF-8");
}

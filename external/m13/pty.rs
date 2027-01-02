//! The PTY worker owns the child, performs nonblocking I/O and feeds the VT parser.
use crate::terminal::Size;
use alacritty_terminal::{
    Term,
    event::{Event, EventListener},
    event_loop::{EventLoop, EventLoopSender, Msg, State},
    sync::FairMutex,
    term::{Config, Osc52, TermMode},
    tty,
};
use anyhow::Result;
use std::{path::PathBuf, sync::Arc, thread::JoinHandle};
use winit::event_loop::EventLoopProxy;

#[derive(Clone)]
pub struct Proxy(EventLoopProxy<Event>);

impl EventListener for Proxy {
    fn send_event(&self, event: Event) {
        let _ = self.0.send_event(event);
    }
}

type Worker = JoinHandle<(EventLoop<tty::Pty, Proxy>, State)>;

pub struct Session {
    pub term: Arc<FairMutex<Term<Proxy>>>,
    tx: EventLoopSender,
    worker: Option<Worker>,
}

impl Session {
    pub fn open(
        proxy: EventLoopProxy<Event>,
        size: Size,
        dir: PathBuf,
        history: usize,
    ) -> Result<Self> {
        let shell = "/usr/bin/nu";
        let options = tty::Options {
            shell: Some(tty::Shell::new(shell.into(), vec![])),
            working_directory: Some(dir),
            env: [
                ("TERM".into(), "xterm-256color".into()),
                ("COLORTERM".into(), "truecolor".into()),
                ("SHELL".into(), shell.into()),
            ]
            .into(),
            ..Default::default()
        };
        let pty = tty::new(&options, size.0, 0)?;
        let proxy = Proxy(proxy);
        let config = Config {
            scrolling_history: history,
            osc52: Osc52::Disabled,
            ..Default::default()
        };
        let term = Arc::new(FairMutex::new(Term::new(config, &size, proxy.clone())));
        let io = EventLoop::new(term.clone(), proxy, pty, true, false)?;
        Ok(Self {
            term,
            tx: io.channel(),
            worker: Some(io.spawn()),
        })
    }

    pub fn write(&self, data: String) {
        if !data.is_empty() {
            let _ = self.tx.send(Msg::Input(data.into_bytes().into()));
        }
    }

    pub fn mode(&self) -> TermMode {
        *self.term.lock().mode()
    }

    pub fn resize(&self, size: Size) {
        self.term.lock().resize(size);
        let _ = self.tx.send(Msg::Resize(size.0));
    }
}

impl Drop for Session {
    fn drop(&mut self) {
        let _ = self.tx.send(Msg::Shutdown);
        // Dropping the joined worker drops Pty, which hangs up and reaps Nu.
        if let Some(worker) = self.worker.take() {
            let _ = worker.join();
        }
    }
}

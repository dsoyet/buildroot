//! QEMU ui/vdagent.c, spice-protocol vd_agent.h. Only a clipboard peer.
use std::io::{self, Read, Write};

pub const DATA: u32 = 4;
pub const CAPS: u32 = 6;
pub const GRAB: u32 = 7;
pub const REQUEST: u32 = 8;
pub const RELEASE: u32 = 9;
pub const FEATURES: u32 = (1 << 5) | (1 << 6); // BY_DEMAND, SELECTION
const CLIENT_PORT: u32 = 1;
const PROTOCOL: u32 = 1;
const HEADER: usize = 20;
const CHUNK: usize = 2048;
const TEXT: u32 = 1;
pub const LIMIT: usize = 1024 * 1024 - HEADER - 8;

pub fn word(b: &[u8]) -> u32 {
    u32::from_le_bytes(b[..4].try_into().unwrap())
}

pub fn send(mut port: impl Write, kind: u32, text: &[u8]) -> io::Result<()> {
    let mut msg = Vec::with_capacity(HEADER + 8 + text.len());
    let format = match kind {
        CAPS => Some(FEATURES),
        RELEASE => None,
        _ => Some(TEXT),
    };
    let size = 4 + 4 * usize::from(format.is_some()) + text.len();
    for value in [PROTOCOL, kind, 0, 0, size as u32, 0] {
        // opaque=0, selection/request=0
        msg.extend(value.to_le_bytes());
    }
    if let Some(format) = format {
        msg.extend(format.to_le_bytes());
    }
    msg.extend(text);
    for chunk in msg.chunks(CHUNK) {
        port.write_all(&CLIENT_PORT.to_le_bytes())?;
        port.write_all(&(chunk.len() as u32).to_le_bytes())?;
        port.write_all(chunk)?;
    }
    Ok(())
}

pub fn receive(mut port: impl Read) -> io::Result<(u32, Vec<u8>)> {
    let mut chunk = [0; 8];
    let mut message = Vec::new();
    let mut total = HEADER;
    loop {
        port.read_exact(&mut chunk)?;
        let size = word(&chunk[4..]) as usize;
        if word(&chunk) != CLIENT_PORT || !(1..=CHUNK).contains(&size) {
            return Err(io::ErrorKind::InvalidData.into());
        }
        let start = message.len();
        message.resize(start + size, 0);
        port.read_exact(&mut message[start..])?;
        if start < HEADER {
            if message.len() < HEADER || word(&message) != PROTOCOL {
                return Err(io::ErrorKind::InvalidData.into());
            }
            total = HEADER + word(&message[16..]) as usize;
        }
        if message.len() > total || total > HEADER + 8 + LIMIT {
            return Err(io::ErrorKind::InvalidData.into());
        }
        if message.len() == total {
            let kind = word(&message[4..]);
            message.drain(..HEADER);
            return Ok((kind, message));
        }
    }
}

pub fn utf8(bytes: &[u8]) -> bool {
    bytes.len() <= LIMIT && !bytes.contains(&0) && str::from_utf8(bytes).is_ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn messages() {
        let mut buf = Vec::new();
        send(&mut buf, CAPS, &[]).unwrap();
        send(&mut buf, GRAB, &[]).unwrap();
        let text = "Hello 你好\n🦀\n".repeat(300);
        send(&mut buf, DATA, text.as_bytes()).unwrap();
        send(&mut buf, RELEASE, &[]).unwrap();
        let mut input = buf.as_slice();
        assert_eq!(
            receive(&mut input).unwrap(),
            (CAPS, vec![0, 0, 0, 0, 96, 0, 0, 0])
        );
        assert_eq!(
            receive(&mut input).unwrap(),
            (GRAB, vec![0, 0, 0, 0, 1, 0, 0, 0])
        );
        let (ty, data) = receive(&mut input).unwrap();
        assert_eq!(ty, DATA);
        assert_eq!(&data[8..], text.as_bytes());
        assert_eq!(receive(&mut input).unwrap(), (RELEASE, vec![0; 4]));
        assert!(input.is_empty());
        buf[24..28].copy_from_slice(&u32::MAX.to_le_bytes());
        assert!(receive(buf.as_slice()).is_err());
        assert!(!utf8(b"bad\0"));
        assert!(!utf8(&[0xff]));
    }
}

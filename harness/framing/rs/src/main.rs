// Framing-layer harness for Rust: flate2 (read::*Decoder / write::*Encoder, default
// miniz_oxide backend) and async-compression (tokio::bufread::*, current_thread runtime).
// Usage: framing_harness <flate2|async-compression>
// Protocol: see ../../PROTOCOL.md
// Both libraries parse zlib/gzip headers and trailers with their own code; the
// harness only calls their public APIs and reports what they return.
use std::io::{self, Read, Write};

const LIMIT: usize = 64 << 20;

enum Resp {
    Ok(Vec<u8>),
    Err(String),
    Unsupported,
}

fn read_exact_or_eof(r: &mut impl Read, buf: &mut [u8]) -> bool {
    let mut off = 0;
    while off < buf.len() {
        match r.read(&mut buf[off..]) {
            Ok(0) => return false,
            Ok(n) => off += n,
            Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
            Err(_) => return false,
        }
    }
    true
}

// ---------------- flate2 ----------------
mod f2 {
    use super::*;
    use flate2::{read, write, Compression};

    fn read_capped<R: Read>(r: R) -> Resp {
        let mut out = Vec::new();
        // Read at most LIMIT+1 bytes so we can detect overflow without unbounded growth.
        match r.take(LIMIT as u64 + 1).read_to_end(&mut out) {
            Ok(_) if out.len() > LIMIT => Resp::Err("limit".into()),
            Ok(_) => Resp::Ok(out),
            Err(e) => Resp::Err(format!("error: {:?}: {}", e.kind(), e)),
        }
    }

    pub fn decompress(fmt: u8, d: &[u8]) -> Resp {
        match fmt {
            0 => read_capped(read::DeflateDecoder::new(d)),
            1 => read_capped(read::ZlibDecoder::new(d)),
            // GzDecoder decodes a single gzip member (MultiGzDecoder would do all).
            _ => read_capped(read::GzDecoder::new(d)),
        }
    }

    fn fin<W: Write>(mut w: W, d: &[u8], finish: impl FnOnce(W) -> io::Result<Vec<u8>>) -> Resp {
        if let Err(e) = w.write_all(d) {
            return Resp::Err(format!("write: {}", e));
        }
        match finish(w) {
            Ok(v) => Resp::Ok(v),
            Err(e) => Resp::Err(format!("finish: {}", e)),
        }
    }

    pub fn compress(fmt: u8, level: u8, d: &[u8]) -> Resp {
        let c = Compression::new(level as u32);
        match fmt {
            0 => fin(write::DeflateEncoder::new(Vec::new(), c), d, |w| w.finish()),
            1 => fin(write::ZlibEncoder::new(Vec::new(), c), d, |w| w.finish()),
            _ => fin(write::GzEncoder::new(Vec::new(), c), d, |w| w.finish()),
        }
    }
}

// ---------------- async-compression (tokio) ----------------
mod ac {
    use super::*;
    use async_compression::tokio::bufread::{
        DeflateDecoder, DeflateEncoder, GzipDecoder, GzipEncoder, ZlibDecoder, ZlibEncoder,
    };
    use async_compression::Level;
    use tokio::io::{AsyncRead, AsyncReadExt};

    fn rt() -> tokio::runtime::Runtime {
        tokio::runtime::Builder::new_current_thread().build().expect("tokio runtime")
    }

    async fn read_capped<R: AsyncRead + Unpin>(r: R) -> Resp {
        let mut out = Vec::new();
        match r.take(LIMIT as u64 + 1).read_to_end(&mut out).await {
            Ok(_) if out.len() > LIMIT => Resp::Err("limit".into()),
            Ok(_) => Resp::Ok(out),
            Err(e) => Resp::Err(format!("error: {:?}: {}", e.kind(), e)),
        }
    }

    pub fn decompress(fmt: u8, d: &[u8]) -> Resp {
        // &[u8] implements tokio::io::AsyncBufRead. Decoders default to a single
        // stream/member (multiple_members(false)).
        rt().block_on(async move {
            match fmt {
                0 => read_capped(DeflateDecoder::new(d)).await,
                1 => read_capped(ZlibDecoder::new(d)).await,
                _ => read_capped(GzipDecoder::new(d)).await,
            }
        })
    }

    async fn read_all<R: AsyncRead + Unpin>(mut r: R) -> Resp {
        let mut out = Vec::new();
        match r.read_to_end(&mut out).await {
            Ok(_) => Resp::Ok(out),
            Err(e) => Resp::Err(format!("encode: {}", e)),
        }
    }

    pub fn compress(fmt: u8, level: u8, d: &[u8]) -> Resp {
        let q = Level::Precise(level as i32);
        rt().block_on(async move {
            match fmt {
                0 => read_all(DeflateEncoder::with_quality(d, q)).await,
                1 => read_all(ZlibEncoder::with_quality(d, q)).await,
                _ => read_all(GzipEncoder::with_quality(d, q)).await,
            }
        })
    }
}

fn main() {
    let which = std::env::args().nth(1).unwrap_or_default();
    let (comp, decomp): (fn(u8, u8, &[u8]) -> Resp, fn(u8, &[u8]) -> Resp) = match which.as_str() {
        "flate2" => (f2::compress, f2::decompress),
        "async-compression" => (ac::compress, ac::decompress),
        _ => {
            eprintln!("usage: framing_harness <flate2|async-compression>");
            std::process::exit(2);
        }
    };
    let stdin = io::stdin();
    let mut inp = stdin.lock();
    let stdout = io::stdout();
    let mut out = stdout.lock();
    loop {
        let mut hdr = [0u8; 7];
        if !read_exact_or_eof(&mut inp, &mut hdr) {
            break;
        }
        let (op, fmt, level) = (hdr[0], hdr[1], hdr[2]);
        let n = u32::from_le_bytes([hdr[3], hdr[4], hdr[5], hdr[6]]) as usize;
        let mut data = vec![0u8; n];
        if !read_exact_or_eof(&mut inp, &mut data) {
            break;
        }
        let r = if fmt > 2 {
            Resp::Unsupported
        } else if op == 0 {
            comp(fmt, level, &data)
        } else if op == 1 {
            decomp(fmt, &data)
        } else {
            Resp::Unsupported
        };
        let (st, payload): (u8, Vec<u8>) = match r {
            Resp::Ok(v) => (0, v),
            Resp::Err(m) => (1, m.into_bytes()),
            Resp::Unsupported => (2, b"unsupported".to_vec()),
        };
        let mut h = vec![st];
        h.extend_from_slice(&(payload.len() as u32).to_le_bytes());
        if out.write_all(&h).and_then(|_| out.write_all(&payload)).and_then(|_| out.flush()).is_err() {
            break;
        }
    }
}

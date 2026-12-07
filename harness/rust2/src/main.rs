// Rust harness #2: `inflate` (decompress, raw + zlib) and `deflate` (compress, raw/zlib/gzip).
// Usage: rust2_harness <inflate|deflate>
// Protocol: see ../../PROTOCOL.md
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

/// Same loop as `inflate::inflate_bytes{,_zlib}` (the crate's documented convenience API),
/// plus the protocol's output cap.
fn inflate_capped(mut s: inflate::InflateStream, data: &[u8]) -> Resp {
    let mut decoded = Vec::new();
    let mut n = 0;
    loop {
        match s.update(&data[n..]) {
            Ok((read, bytes)) => {
                if bytes.is_empty() {
                    break;
                }
                n += read;
                decoded.extend_from_slice(bytes);
                if decoded.len() > LIMIT {
                    return Resp::Err("limit".into());
                }
            }
            Err(e) => return Resp::Err(format!("error: {e}")),
        }
    }
    Resp::Ok(decoded)
}

fn opts(level: u8) -> deflate::CompressionOptions {
    use deflate::CompressionOptions as C;
    match level {
        0 => C::huffman_only(),
        1 => C::fast(),
        2 => C::rle(),
        3..=6 => C::default(),
        _ => C::high(),
    }
}

fn handle(imp: &str, op: u8, fmt: u8, level: u8, d: &[u8]) -> Resp {
    match (imp, op, fmt) {
        ("inflate", 1, 0) => inflate_capped(inflate::InflateStream::new(), d),
        ("inflate", 1, 1) => inflate_capped(inflate::InflateStream::from_zlib(), d),
        ("deflate", 0, 0) => Resp::Ok(deflate::deflate_bytes_conf(d, opts(level))),
        ("deflate", 0, 1) => Resp::Ok(deflate::deflate_bytes_zlib_conf(d, opts(level))),
        ("deflate", 0, 2) => Resp::Ok(deflate::deflate_bytes_gzip_conf(d, opts(level), gzip_header::GzBuilder::new())),
        _ => Resp::Unsupported,
    }
}

fn main() {
    let imp = std::env::args().nth(1).expect("usage: rust2_harness <inflate|deflate>");
    std::panic::set_hook(Box::new(|info| eprintln!("panic: {info}")));
    let stdin = io::stdin();
    let mut inp = stdin.lock();
    let stdout = io::stdout();
    let mut out = stdout.lock();
    let mut hdr = [0u8; 7];
    while read_exact_or_eof(&mut inp, &mut hdr) {
        let n = u32::from_le_bytes([hdr[3], hdr[4], hdr[5], hdr[6]]) as usize;
        let mut data = vec![0u8; n];
        if !read_exact_or_eof(&mut inp, &mut data) && n > 0 {
            break;
        }
        let r = std::panic::catch_unwind(|| handle(&imp, hdr[0], hdr[1], hdr[2], &data))
            .unwrap_or_else(|_| Resp::Err("panic".into()));
        let (st, payload): (u8, Vec<u8>) = match r {
            Resp::Ok(v) => (0, v),
            Resp::Err(m) => (1, m.into_bytes()),
            Resp::Unsupported => (2, b"unsupported".to_vec()),
        };
        out.write_all(&[st]).unwrap();
        out.write_all(&(payload.len() as u32).to_le_bytes()).unwrap();
        out.write_all(&payload).unwrap();
        out.flush().unwrap();
    }
}

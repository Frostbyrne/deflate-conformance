// Rust harness. Usage: rust_harness <impl>
// impls: miniz_oxide, zlib_rs, zune_inflate, libflate, fdeflate, yazi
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

fn limited(v: Vec<u8>) -> Resp {
    if v.len() > LIMIT {
        Resp::Err("limit".into())
    } else {
        Resp::Ok(v)
    }
}

// ---------------- miniz_oxide ----------------
mod mo {
    use super::*;
    use miniz_oxide::{deflate, inflate};
    pub fn compress(fmt: u8, level: u8, d: &[u8]) -> Resp {
        match fmt {
            0 => Resp::Ok(deflate::compress_to_vec(d, level)),
            1 => Resp::Ok(deflate::compress_to_vec_zlib(d, level)),
            _ => Resp::Unsupported,
        }
    }
    pub fn decompress(fmt: u8, d: &[u8]) -> Resp {
        let r = match fmt {
            0 => inflate::decompress_to_vec_with_limit(d, LIMIT),
            1 => inflate::decompress_to_vec_zlib_with_limit(d, LIMIT),
            _ => return Resp::Unsupported,
        };
        match r {
            Ok(v) => Resp::Ok(v),
            Err(e) => match e.status {
                inflate::TINFLStatus::HasMoreOutput => Resp::Err("limit".into()),
                inflate::TINFLStatus::FailedCannotMakeProgress => Resp::Err(format!("truncated: {:?}", e.status)),
                s => Resp::Err(format!("error: {:?}", s)),
            },
        }
    }
}

// ---------------- zlib-rs (via its C-compatible API) ----------------
mod zrs {
    use super::*;
    use libz_rs_sys as z;
    use std::mem::{size_of, MaybeUninit};
    fn wb(fmt: u8) -> i32 {
        match fmt {
            0 => -15,
            1 => 15,
            _ => 31,
        }
    }
    fn msg(s: &z::z_stream) -> String {
        if s.msg.is_null() {
            "(no msg)".into()
        } else {
            unsafe { std::ffi::CStr::from_ptr(s.msg) }.to_string_lossy().into_owned()
        }
    }
    pub fn compress(fmt: u8, level: u8, d: &[u8]) -> Resp {
        unsafe {
            let mut s: z::z_stream = MaybeUninit::zeroed().assume_init();
            let r = z::deflateInit2_(&mut s, level as i32, 8, wb(fmt), 8, 0, z::zlibVersion(), size_of::<z::z_stream>() as i32);
            if r != 0 {
                return Resp::Err("deflateInit2".into());
            }
            let cap = z::deflateBound(&mut s, d.len() as _) as usize + 64;
            let mut out = vec![0u8; cap];
            s.next_in = d.as_ptr() as *mut u8;
            s.avail_in = d.len() as u32;
            s.next_out = out.as_mut_ptr();
            s.avail_out = cap as u32;
            let r = z::deflate(&mut s, 4);
            let n = s.total_out as usize;
            z::deflateEnd(&mut s);
            if r != 1 {
                return Resp::Err("deflate did not finish".into());
            }
            out.truncate(n);
            Resp::Ok(out)
        }
    }
    pub fn decompress(fmt: u8, d: &[u8]) -> Resp {
        unsafe {
            let mut s: z::z_stream = MaybeUninit::zeroed().assume_init();
            if z::inflateInit2_(&mut s, wb(fmt), z::zlibVersion(), size_of::<z::z_stream>() as i32) != 0 {
                return Resp::Err("inflateInit2".into());
            }
            let mut out = vec![0u8; 1 << 16];
            let mut len = 0usize;
            s.next_in = d.as_ptr() as *mut u8;
            s.avail_in = d.len() as u32;
            loop {
                if len == out.len() {
                    if out.len() >= LIMIT {
                        z::inflateEnd(&mut s);
                        return Resp::Err("limit".into());
                    }
                    let n = out.len() * 2;
                    out.resize(n, 0);
                }
                s.next_out = out.as_mut_ptr().add(len);
                s.avail_out = (out.len() - len) as u32;
                let (in_before, len_before) = (s.avail_in, len);
                let r = z::inflate(&mut s, 0);
                len = out.len() - s.avail_out as usize;
                if r == 1 {
                    break;
                }
                if (r == 0 || r == -5) && (s.avail_out == 0 || s.avail_in != in_before || len != len_before) {
                    continue;
                }
                let m = format!("{}: {}", if r == 0 || r == -5 { "truncated" } else { "error" }, msg(&s));
                z::inflateEnd(&mut s);
                return Resp::Err(m);
            }
            z::inflateEnd(&mut s);
            out.truncate(len);
            Resp::Ok(out)
        }
    }
}

// ---------------- zune-inflate (decode only) ----------------
mod zune {
    use super::*;
    use zune_inflate::{DeflateDecoder, DeflateOptions};
    pub fn decompress(fmt: u8, d: &[u8]) -> Resp {
        let opts = DeflateOptions::default().set_limit(LIMIT).set_confirm_checksum(true);
        let mut dec = DeflateDecoder::new_with_options(d, opts);
        let r = match fmt {
            0 => dec.decode_deflate(),
            1 => dec.decode_zlib(),
            _ => dec.decode_gzip(),
        };
        match r {
            Ok(v) => limited(v),
            Err(e) => Resp::Err(format!("error: {:?}", e.error)),
        }
    }
}

// ---------------- libflate ----------------
mod lf {
    use super::*;
    use libflate::{deflate, gzip, zlib};
    fn enc_opts(level: u8) -> deflate::EncodeOptions<libflate::lz77::DefaultLz77Encoder> {
        match level {
            0 => deflate::EncodeOptions::new().no_compression(),
            1 => deflate::EncodeOptions::new().fixed_huffman_codes(),
            _ => deflate::EncodeOptions::new(),
        }
    }
    pub fn compress(fmt: u8, level: u8, d: &[u8]) -> io::Result<Vec<u8>> {
        match fmt {
            0 => {
                let mut e = deflate::Encoder::with_options(Vec::new(), enc_opts(level));
                e.write_all(d)?;
                e.finish().into_result()
            }
            1 => {
                let mut e = match level {
                    0 => zlib::Encoder::with_options(Vec::new(), zlib::EncodeOptions::new().no_compression())?,
                    1 => zlib::Encoder::with_options(Vec::new(), zlib::EncodeOptions::new().fixed_huffman_codes())?,
                    _ => zlib::Encoder::new(Vec::new())?,
                };
                e.write_all(d)?;
                e.finish().into_result()
            }
            _ => {
                let mut e = match level {
                    0 => gzip::Encoder::with_options(Vec::new(), gzip::EncodeOptions::new().no_compression())?,
                    1 => gzip::Encoder::with_options(Vec::new(), gzip::EncodeOptions::new().fixed_huffman_codes())?,
                    _ => gzip::Encoder::new(Vec::new())?,
                };
                e.write_all(d)?;
                e.finish().into_result()
            }
        }
    }
    fn read_limited(r: impl Read) -> io::Result<Vec<u8>> {
        let mut v = Vec::new();
        r.take(LIMIT as u64 + 1).read_to_end(&mut v)?;
        Ok(v)
    }
    pub fn decompress(fmt: u8, d: &[u8]) -> io::Result<Vec<u8>> {
        match fmt {
            0 => read_limited(deflate::Decoder::new(d)),
            1 => read_limited(zlib::Decoder::new(d)?),
            _ => read_limited(gzip::Decoder::new(d)?),
        }
    }
}

// ---------------- fdeflate (zlib format only) ----------------
mod fd {
    use super::*;
    pub fn compress(fmt: u8, _level: u8, d: &[u8]) -> Resp {
        if fmt != 1 {
            return Resp::Unsupported;
        }
        Resp::Ok(fdeflate::compress_to_vec(d))
    }
    pub fn decompress(fmt: u8, d: &[u8]) -> Resp {
        if fmt != 1 {
            return Resp::Unsupported;
        }
        match fdeflate::decompress_to_vec_bounded(d, LIMIT) {
            Ok(v) => Resp::Ok(v),
            Err(fdeflate::BoundedDecompressionError::OutputTooLarge { .. }) => Resp::Err("limit".into()),
            Err(fdeflate::BoundedDecompressionError::DecompressionError { inner }) => Resp::Err(format!("error: {:?}", inner)),
        }
    }
}

// ---------------- yazi (raw + zlib) ----------------
mod yz {
    use super::*;
    use yazi::{CompressionLevel, Format};
    fn f(fmt: u8) -> Option<Format> {
        match fmt {
            0 => Some(Format::Raw),
            1 => Some(Format::Zlib),
            _ => None,
        }
    }
    pub fn compress(fmt: u8, level: u8, d: &[u8]) -> Resp {
        let Some(fm) = f(fmt) else { return Resp::Unsupported };
        match yazi::compress(d, fm, CompressionLevel::Specific(level)) {
            Ok(v) => Resp::Ok(v),
            Err(e) => Resp::Err(format!("error: {:?}", e)),
        }
    }
    pub fn decompress(fmt: u8, d: &[u8]) -> Resp {
        let Some(fm) = f(fmt) else { return Resp::Unsupported };
        match yazi::decompress(d, fm) {
            // yazi returns the stored Adler-32 for the caller to verify; do so, as a caller should.
            Ok((v, Some(sum))) if sum != yazi::Adler32::from_buf(&v).finish() => Resp::Err("error: adler32 mismatch".into()),
            Ok((v, _)) => limited(v),
            Err(e) => Resp::Err(format!("error: {:?}", e)),
        }
    }
}

fn io_resp(r: io::Result<Vec<u8>>) -> Resp {
    match r {
        Ok(v) => limited(v),
        Err(e) => Resp::Err(format!("error: {}", e)),
    }
}

fn handle(imp: &str, op: u8, fmt: u8, level: u8, d: &[u8]) -> Resp {
    match (imp, op) {
        ("miniz_oxide", 0) => mo::compress(fmt, level, d),
        ("miniz_oxide", 1) => mo::decompress(fmt, d),
        ("zlib_rs", 0) => zrs::compress(fmt, level, d),
        ("zlib_rs", 1) => zrs::decompress(fmt, d),
        ("zune_inflate", 0) => Resp::Unsupported,
        ("zune_inflate", 1) => zune::decompress(fmt, d),
        ("libflate", 0) => io_resp(lf::compress(fmt, level, d)),
        ("libflate", 1) => io_resp(lf::decompress(fmt, d)),
        ("fdeflate", 0) => fd::compress(fmt, level, d),
        ("fdeflate", 1) => fd::decompress(fmt, d),
        ("yazi", 0) => yz::compress(fmt, level, d),
        ("yazi", 1) => yz::decompress(fmt, d),
        _ => Resp::Unsupported,
    }
}

fn main() {
    let imp = std::env::args().nth(1).expect("usage: rust_harness <impl>");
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
        // Panics are reported as errors so one bad input does not kill the batch.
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

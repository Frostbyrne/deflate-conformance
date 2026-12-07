# Zig std.compress.flate (0.15.1 and master) does not verify gzip or zlib integrity checks

**Status:** confirmed with a standalone program ([repro/zig/repro.zig](repro/zig/repro.zig)) on Zig 0.15.1. Current master (`lib/std/compress/flate/Decompress.zig`, codeberg.org/ziglang/zig, fetched 2026-12-07) has the same logic. Not filed upstream: Zig's contribution policy does not accept LLM-generated issues.

`Decompress` reads the gzip trailer (CRC-32, ISIZE) and the zlib trailer (Adler-32) into `container_metadata` and then reaches `.end` without comparing either one with the decompressed data. It also never computes a checksum of the output, so a caller cannot check later without hashing the data again. The header parsing also skips:

* the zlib FCHECK mod-31 header check and the FDICT flag (a stream that needs a preset dictionary decodes as if it had none);
* gzip reserved FLG bits (RFC 1952: "a compliant decompressor must give an error indication if any reserved bit is non-zero") and the FHCRC header CRC (it is skipped, not checked).

In 0.15.1 the zlib Adler-32 is also read little-endian (`takeInt(u32, .little)`), but RFC 1950 stores it big-endian. Master reads it big-endian; neither version checks it.

| file (in repro/zig/) | GNU gzip / zlib | Zig 0.15.1 std |
|---|---|---|
| gzip_bad_crc.gz (CRC-32 byte flipped) | `crc error`, exit 1 | OK, 900 bytes |
| gzip_bad_isize.gz (ISIZE bit flipped) | `length error`, exit 1 | OK, 900 bytes |
| zlib_bad_adler.zz (Adler-32 byte flipped) | `incorrect data check` | OK, 900 bytes |
| zlib_bad_fcheck.zz (FCHECK bit flipped) | `incorrect header check` | OK, 900 bytes |

Earlier `std.compress.flate` code (pre-0.15) had a `Container.Hasher` with CRC-32/Adler-32 state, so this appears to be a regression from the 0.15 Reader/Writer rewrite (not bisected). Impact: corruption in any zlib/gzip data that a Zig program decodes with the standard library goes undetected at the compression layer.

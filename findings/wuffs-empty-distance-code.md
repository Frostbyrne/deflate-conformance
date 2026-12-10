# Wuffs std/deflate rejects literal-only blocks with an empty distance code ("no Huffman codes")

**Status:** FIXED upstream in google/wuffs 62d7262 (2026-10-27, after alpha.9) and still fixed on main 2d3f9c7 (2026-12-08); verified 2026-12-09, see [repro/wuffs-62d7262/RESULTS.md](repro/wuffs-62d7262/RESULTS.md). Main (c69758c) accepts the all-zero distance code only when HDIST=1. Originally confirmed on Wuffs v0.4.0-alpha.9 (`release/c/wuffs-v0.4.c`). No existing issue found; the closest is google/wuffs#66, a related single-code-distance case fixed in 2022. Ready-to-file text is in [OUTREACH.md](../OUTREACH.md).

RFC 1951 §3.2.7: *"One distance code of zero bits means that there are no distance codes used at all (the data is all literals)."* Wuffs returns `#deflate: no Huffman codes` for a dynamic block with HDIST=1 and that single distance code length set to 0, even when the block contains no matches.

Minimal reproducer: 43 bytes, a raw stream that decodes to `abba` ([repro](repro/dist_empty.raw)):

```
05c0010400000080200000000000000000000000000d00000000000000000000000000000000000000a60c
```

| decoder | result |
|---|---|
| zlib, puff (Adler's reference), libdeflate, Go, fdeflate, and every other decoder in the lab | `abba` |
| Wuffs | `deflate: no Huffman codes` |

**Real-world producers:**
* The Rust `deflate` crate in `CompressionOptions::huffman_only()` mode emits an empty distance code in every block. In one CI round-trip shard this produced 285 Wuffs failures across raw, zlib and gzip (only very small inputs decoded). Older `png` crate releases built their Huffman-only compression option on this mode.
* zlib.js (imaya/zlib.js) emits empty distance codes for all-literal blocks.
* sdefl (vurtun/lib, also vendored by raylib for `CompressData`) emits them for short literal-only inputs at its fastest level: 13 Wuffs failures in the round-trip suite, on 15-17 byte inputs at level 0.

In that round-trip shard, Wuffs failed on 433 compressor outputs, 405 of them with "no Huffman codes". In the structural fuzzer this accounts for 61 of Wuffs' 104 rejections of valid streams (1,500 streams). The other 43 are the one-symbol literal/length case in [single-code-litlen-interop.md](single-code-litlen-interop.md).

The check is in `init_huff`: when all code lengths are zero, it returns `no_huffman_codes` for both trees. For the distance tree (`a_which == 1`), an empty code should be accepted; using a distance symbol would then be a decode error, which is what zlib does.

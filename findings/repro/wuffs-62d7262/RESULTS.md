# Wuffs #306 recheck (2026-12-09)

Builds: the same harness (`harness/wuffs/wuffs_harness.c`) compiled against `release/c/wuffs-unsupported-snapshot.c`
at google/wuffs 62d7262 ("std/deflate: accept an empty H-D table", 2026-10-27) and at main 2d3f9c7f62 (2026-12-08),
compared with the original v0.4.0-alpha.9 build.

| check | alpha.9 | 62d7262 | main 2d3f9c7 |
|---|---|---|---|
| `findings/repro/dist_empty.raw` (HDIST=1, one zero-length distance code) | `no Huffman codes` | `abba` (OK) | `abba` (OK) |
| structural fuzz, seeds 0-1499, rejects of zlib-valid streams: `no Huffman codes` | 57 | 0 | 9 |
| same, `bad Huffman code (under-subscribed)` (one-symbol litlen, #305) | 38 | 39 | 39 |
| round-trip, zlib.js producer (boundary corpus, raw, L0/1/6) failures | 208 | 1 (#305 case) | 1 (#305 case) |
| round-trip, sdefl producer failures | 11 | 0 | 0 |

The 9 main-only rejects come from c69758c ("tweak degenerate H-Distance checks"), which accepts an all-zero
distance code only when HDIST=1. They are synthetic streams with HDIST>1 and all distance code lengths zero
(e.g. seed 341: HDIST=28; seed 592: HDIST=25), which zlib accepts. No real producer in the lab was seen emitting them.
#305 (one-symbol literal/length code) is unchanged at both commits.
Scripts: `run.py` (decoderdiff with extra impls), `rt.py` (roundtrip), `q.py` (single request).

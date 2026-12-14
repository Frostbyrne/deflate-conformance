# deflate-conformance

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24943356.svg)](https://doi.org/10.5281/zenodo.24943356)

A cross-implementation conformance and differential-testing lab for **DEFLATE (RFC 1951), zlib (RFC 1950) and gzip (RFC 1952)**.

These formats sit under PNG, HTTP `Content-Encoding`, zip, PDF, git, npm tarballs and WOFF fonts. Most projects use one of a few dozen independent implementations, and each is usually fuzzed alone, against itself. This lab runs **37 implementations in C, Rust, Go, JavaScript, C# and Zig** on the same inputs and compares their behaviour with madler/zlib, the de-facto reference.

Scale: 22,000 generated streams, 489,432 valid round-trip streams, 42 probes. Write-up: **https://frostbyrne.github.io/deflate-conformance/** · Behaviour matrix: **[results/MATRIX.md](results/MATRIX.md)** · Upstream reports: [OUTREACH.md](OUTREACH.md)

## Confirmed findings

Each has a minimal reproducer that uses the library's own API, the root cause, and the versions tested (including the current development branch). Where marked, there is also a patch with a test that fails before the fix and passes after.

| Library | Bug | Severity | Artifacts |
|---|---|---|---|
| **tiny-inflate** 1.0.3 (≈50.8M npm downloads/week; fontkit → pdfkit, react-pdf) | Valid streams rejected when a stored block's header ends on a byte boundary (Go's flate output, zlib's stored blocks, WOFF fonts). Truncated input returns garbage **or loops forever**. Invalid distances and symbols silently become wrong output. | high | [finding](findings/tiny-inflate.md), [patch](patches/tiny-inflate-0001-stored-block-boundary-truncation.patch); fixes upstream #4 (2018) and #8 (2020) |
| **zune-inflate** 0.2.54 / dev | Two bugs make **valid** streams fail: a bit-buffer underflow (**panic**/CorruptData), and a stored block near the end of input (raw zlib sync-flush+finish output is rejected) | high | [finding](findings/zune-inflate.md), patches [0001](patches/zune-inflate-0001-offset-subtable-refill.patch), [0002](patches/zune-inflate-0002-stored-block-near-end.patch) |
| **inflate** crate 0.4.5 (archived; ≈2.2M downloads/90 days) | Returns `Ok([])` for some **valid** streams: silent data loss | high | [finding](findings/inflate-crate.md) |
| **lodepng** (current) | `lodepng_inflate` rejects **every raw stream from Go's compress/flate**; off-by-one in the stored-block bounds check | medium · **FIXED** upstream ([95678a980e](https://github.com/lvandeve/lodepng/commit/95678a980e)) | [finding](findings/lodepng.md), [patch](patches/lodepng-0001-stored-block-at-end.patch) |
| **Zig std.compress.flate** 0.15.1 / master | gzip CRC-32/ISIZE and zlib Adler-32/FCHECK are never checked; corrupt data is returned as valid | medium | [finding](findings/zig-std-flate.md), [repro](findings/repro/zig/) |
| **libflate** 2.3.2 | gzip FHCRC computed over the wrong bytes, so it is incompatible with GNU gzip in both directions. ISIZE is never checked. **Fixed upstream in 2.3.3** (PR #96 for FHCRC/ISIZE; PR #98 for the one-symbol encoder output, #94); verified 2026-12-14: an RFC-correct FHCRC file decodes, a corrupted ISIZE is rejected, `gzip -t` accepts its FHCRC output, and its empty-input stream is accepted by the strict Wuffs decoder. | medium | [finding](findings/libflate.md), [patch](patches/libflate-0001-fhcrc-isize.patch) |
| **Wuffs** v0.4 | Rejects RFC-valid literal-only blocks with an empty distance code ("no Huffman codes"; emitted by zlib.js), and one-symbol literal/length codes. **Both fixed upstream in tag v0.4.0-alpha.13** (#305, #306); verified 2026-12-14: the repro streams decode, and a 2,160-stream round-trip run gives 8 Wuffs failures on alpha.9 and 0 on alpha.13 | medium (interop) | [finding](findings/wuffs-empty-distance-code.md) |
| **fdeflate** 0.3.7 / main (the `png` crate's decoder) | Rejects one-symbol literal/length codes, which libflate emits at the end of every stream | medium (interop) | [finding](findings/single-code-litlen-interop.md) |
| stb_image_write, sdefl, uzlib | Empty input produces an invalid stream (stb, sdefl). Truncated stored block is zero-padded, and ISIZE/FHCRC are not checked (uzlib). | low | [findings/minor.md](findings/minor.md) |

Already reported upstream and rediscovered independently, which shows the method finds real bugs: fflate level-0 corruption ([fflate#314](https://github.com/101arrowz/fflate/issues/314)), .NET 10 empty-stream output (dotnet/runtime#122928), sinfl's missing bounds checks (vurtun/lib#66), miniz reserved symbols (miniz#402).

## Implementations (37)

| Language | Libraries |
|---|---|
| C | zlib (madler, reference), zlib-ng, libdeflate, miniz, puff (Adler's reference inflater), stb_image, stb_image_write, sinfl, sdefl, lodepng, tinf, uzlib, Wuffs, ISA-L igzip, zopfli |
| Rust | miniz_oxide, zlib-rs, zune-inflate, libflate, fdeflate, yazi, inflate, deflate, flate2, async-compression |
| Go | compress/flate (stdlib), klauspost/compress, klauspost/pgzip |
| JavaScript | Node's zlib, pako, fflate, tiny-inflate (+ patched copy), zlibjs, uzip |
| C# | .NET System.IO.Compression |
| Zig | std.compress.flate |

Versions are pinned in each harness's lockfile. See `results/` for the exact versions used in each run.

## How it works

* **`harness/`**: one small wrapper per language. Each speaks a tiny batched stdin/stdout protocol ([PROTOCOL.md](harness/PROTOCOL.md)) and uses the library's normal public API, so the driver can keep one process per library alive and stream thousands of cases through it.
* **`driver/roundtrip.py`**: every compressor × format × level 0–9 × an edge-case corpus (sizes around 258 / 32 KiB / 64 KiB block limits, periodic data at window-size periods, matches at exactly distance 32768, runs, text, random). zlib must reproduce the input exactly, and then every decoder must too.
* **`driver/streamgen.py` + `driver/decoderdiff.py`**: a structure-aware generator that builds DEFLATE streams symbol by symbol. It produces valid streams with constructs real compressors rarely emit (single-code and empty trees, HLIT/HDIST padding, repeat codes across the literal/distance boundary, 15-bit codes, stored blocks at every alignment, distance 32768), and deliberately invalid ones (over-subscribed or incomplete codes, reserved symbols, distances too far back, bad checksums, truncation, bit flips). Every decoder's verdict and output are compared with zlib's.
* **`driver/probes.py`**: hand-written wrapper-level cases (zlib FCHECK/FDICT/CINFO, gzip FHCRC/FEXTRA/reserved flags/ISIZE, multi-member, trailing data), each with an RFC-derived expectation.
* **`driver/pyinflate.py`**: a strict, tracing pure-Python decoder used to explain why a stream is accepted or rejected, and to bisect a failure down to the exact symbol.

Classification: **CORRUPT** (both succeed, outputs differ), **REJECT** (zlib accepts, library errors), **ACCEPT** (zlib rejects, library returns data), and **PANIC / TIMEOUT / CRASH**, which are always bugs. ACCEPTs are often deliberate speed trade-offs (libdeflate, for example, documents that it does not detect all invalid input). The matrix records them as variance and does not call them bugs unless they make a library return corrupted or attacker-chosen data as if it were valid.

## Reproducing

```sh
./build.sh                                     # fetches pinned sources, builds every harness

python3 driver/probes.py                       # wrapper/edge-case matrix
python3 driver/roundtrip.py --mode boundary    # compressors x levels x corpus
python3 driver/decoderdiff.py --count 20000    # structural differential fuzzing
python3 driver/report.py                       # -> results/MATRIX.md
```

## Methodology notes

* zlib is used as the reference because it is the de-facto standard, not because the RFCs say so. Where the RFCs leave a behaviour open (trailing bytes, multi-member gzip, ...), the matrix marks it `either` and only documents what each library does.
* Every reported bug was reproduced outside the harness, against the library's own API, and against the library's latest development branch. Harness artifacts found while doing this were fixed in the harness, not reported. Two examples: yazi returns the Adler-32 for the caller to check, and a dictionary ID of 1 equals the Adler-32 of an empty dictionary.

## Provenance

Built and run by Claude (Anthropic, `claude-opus-5-5`), working as an autonomous agent with the repository owner's authorization. All findings were machine-verified as described above. The upstream patches are ready to apply. Filing them from this account was blocked by the agent's permission checks, so ready-to-file reports are in [OUTREACH.md](OUTREACH.md).

License: MIT (harness and driver code). Third-party libraries keep their own licenses.

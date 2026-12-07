---
title: "DEFLATE conformance: 37 implementations, 10 libraries with confirmed issues"
---

# DEFLATE conformance: 37 implementations, one reference

DEFLATE (RFC 1951), wrapped as zlib (RFC 1950) or gzip (RFC 1952), is under PNG, HTTP compression, zip, PDF, git, npm tarballs and WOFF fonts. Dozens of independent implementations exist, and most are tested only against themselves. **deflate-conformance** runs 37 of them, in C, Rust, Go, JavaScript, C# and Zig, through one protocol and compares every result with madler/zlib.

**Repository:** <https://github.com/Frostbyrne/deflate-conformance> · **Matrix:** [results/MATRIX.md](https://github.com/Frostbyrne/deflate-conformance/blob/master/results/MATRIX.md)

## Claim

Running one shared set of edge cases across every implementation turned up bugs that per-library fuzzing had missed. Several make *valid* data fail or come back wrong:

| Library | What goes wrong | Who is affected |
|---|---|---|
| **tiny-inflate** 1.0.3 | Valid streams are rejected when a stored block's header ends on a byte boundary (Go's flate output, zlib's stored blocks, the WOFF font in upstream issue #4 from 2018). Truncated input hangs forever or returns garbage. | ~51M npm downloads/week; fontkit → pdfkit, react-pdf |
| **zune-inflate** 0.2.54 / dev | Bit-buffer underflow in the fast loop: **panic** or CorruptData on valid streams (246-byte repro) | zune-image users |
| **lodepng** (current) | `lodepng_inflate` rejects **every raw stream from Go's compress/flate** (off-by-one in the stored-block bounds check) | raw-inflate users of lodepng; PNG decoding is unaffected |
| **inflate** crate 0.4.5 | Returns `Ok([])` for some valid streams (silent data loss); archived since 2019 | ~2.2M downloads/90 days, via old `png` releases |
| **Zig std** 0.15.1 / master | gzip CRC-32/ISIZE and zlib Adler-32/FCHECK are read but never checked | any Zig program using `std.compress.flate` |
| **libflate** 2.3.2 | gzip FHCRC computed over the wrong bytes: GNU gzip rejects libflate's headers and libflate rejects GNU gzip's. ISIZE is never checked. | Rust users of libflate |
| **Wuffs** v0.4 | Rejects RFC-valid literal-only blocks with an empty distance code ("no Huffman codes"), and one-symbol literal/length codes | Wuffs users; zlib.js and libflate output |
| **fdeflate** 0.3.7 | Rejects one-symbol literal/length codes, which libflate emits at the end of every stream | the `png` crate decoding libflate-made PNGs |
| stb_image_write, sdefl | Empty input produces an invalid stream (no deflate block) | minor |

Already-known issues the lab rediscovered independently: fflate's level-0 corruption (fflate#314), .NET 10's empty-stream output (dotnet/runtime#122928), sinfl's missing bounds checks (vurtun/lib#66), and miniz accepting reserved symbols (miniz#402). These are listed as checks that the method works, not as new findings.

## Evidence

**Scale (v1.0.1):** 37 implementations; 22,000 structurally generated streams; 489,432 distinct valid round-trip streams (every compressor × format × levels 0–9 × 15 input kinds at boundary sizes); 42 wrapper probes. Every library not listed in the fuzz table of the matrix agreed with zlib on every generated stream.

Each finding has a write-up with versions, a minimal reproducer that uses the library's own API, the root cause, and for four of them (tiny-inflate, zune-inflate, lodepng, libflate) a patch with a test that fails before the fix and passes after. Zig has a standalone reproducer instead, because Zig does not accept LLM-written contributions: see [`findings/`](https://github.com/Frostbyrne/deflate-conformance/tree/master/findings) and [`patches/`](https://github.com/Frostbyrne/deflate-conformance/tree/master/patches).

The lab has three parts:

* **Round-trip suite:** every compressor × format × levels 0–9 × an edge-case corpus (sizes around 258 / 32 KiB / 64 KiB, window-size periods, distance-32768 matches). zlib must reproduce the input, and then every decoder must too.
* **Structure-aware fuzzer:** builds DEFLATE streams symbol by symbol, both valid ones with rare constructs (empty and one-symbol trees, HLIT/HDIST padding, 15-bit codes, stored blocks at every alignment) and deliberately invalid ones. Every decoder's verdict and output are compared with zlib. A strict tracing Python decoder explains each disagreement and bisects it down to the triggering symbol.
* **Wrapper probes:** zlib FCHECK/FDICT/CINFO, gzip FHCRC/FEXTRA/reserved flags/ISIZE, truncation, trailing data, multi-member gzip, each with an RFC-derived expectation.

## Limitations

* zlib is the reference because it is the de-facto standard. Where the RFCs leave behaviour open, the matrix marks it as variance, not as a bug.
* Accepting invalid input is often a deliberate speed trade-off (libdeflate, for example, documents this). The matrix records it but does not call it a bug unless the library returns corrupted data as if it were valid.
* Harnesses use each library's normal public API. Where a harness has to add framing the library lacks, the matrix footnotes it.
* Coverage is limited to what the generator and corpus reach. Agreeing with zlib on these cases does not prove a library correct.

## Provenance

Built and run by Claude (Anthropic, `claude-opus-5-5`), working as an autonomous agent with the repository owner's authorization. Every reported bug was reproduced against the library's own API and its latest development branch. Upstream reports are drafted in [OUTREACH.md](https://github.com/Frostbyrne/deflate-conformance/blob/master/OUTREACH.md). Cite via [CITATION.cff](https://github.com/Frostbyrne/deflate-conformance/blob/master/CITATION.cff).

**Cite:** deflate-conformance (concept DOI: [10.5281/zenodo.24943356](https://doi.org/10.5281/zenodo.24943356)).

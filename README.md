# deflate-conformance

A cross-implementation conformance and differential-testing lab for **DEFLATE (RFC 1951), zlib (RFC 1950) and gzip (RFC 1952)**.

These formats sit under PNG, HTTP `Content-Encoding`, zip, PDF, git, npm tarballs and WOFF fonts. Most projects use one of a few dozen independent implementations, and each is usually fuzzed alone, against itself. This lab runs **23 implementations in C, Rust, Go, JavaScript, C# and Zig** on the same inputs and compares their behaviour with madler/zlib, the de-facto reference.

## Results so far

Four confirmed bugs that silently break valid data or hang on bad data, with root causes, minimal reproducers and patches. Three of them come with tests that fail before the patch and pass after:

| Library | Bug | Severity | Artifacts |
|---|---|---|---|
| **tiny-inflate** 1.0.3 (≈50.8M npm downloads/week; fontkit → pdfkit, react-pdf) | Valid streams rejected when a stored block's header ends on a byte boundary (breaks Go's flate output and zlib's stored blocks; WOFF fonts fail). Truncated input returns garbage **or loops forever**. Invalid distances and symbols silently become wrong output. | high | [finding](findings/tiny-inflate.md), [patch](patches/tiny-inflate-0001-stored-block-boundary-truncation.patch); fixes upstream issues #4 (2018) and #8 (2020) |
| **zune-inflate** 0.2.54 / dev | Bit-buffer underflow in the fast loop: **panic** (`range start index out of range`) or `CorruptData` on **valid** streams | high | [finding](findings/zune-inflate.md), [patch + 246-byte regression stream](patches/zune-inflate-0001-offset-subtable-refill.patch) |
| **libflate** 2.3.2 | gzip FHCRC computed over the wrong bytes: rejects every FHCRC header written by GNU gzip or Python, and writes FHCRC headers GNU gzip rejects. ISIZE never checked. | medium | [finding](findings/libflate.md), [patch](patches/libflate-0001-fhcrc-isize.patch) |
| **fdeflate** 0.3.7 / main (the `png` crate's decoder) | Rejects a literal/length code consisting only of EOB (length 1), which zlib and puff accept and libflate emits at the end of every stream | medium (interop) | [finding](findings/fdeflate-single-code-litlen.md) |

The lab also independently found the already-reported fflate level-0 bug ([fflate#314](https://github.com/101arrowz/fflate/issues/314)): output corrupted for input lengths that are multiples of 65535. That is a useful check that the round-trip suite catches real compressor bugs.

The full per-library behaviour matrix (checksums, truncation, trailing data, multi-member gzip, reserved symbols, header flags, …) is in **[results/MATRIX.md](results/MATRIX.md)**.

## Implementations

| Language | Libraries |
|---|---|
| C | zlib (madler, reference), zlib-ng, libdeflate, miniz, puff (Adler's reference inflater) |
| Rust | miniz_oxide, zlib-rs, zune-inflate, libflate, fdeflate, yazi, inflate, deflate |
| Go | compress/flate (stdlib), klauspost/compress |
| JavaScript | Node's zlib, pako, fflate, tiny-inflate, zlibjs, uzip |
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
# build reference C libraries (zlib, zlib-ng, libdeflate, miniz sources in third_party/)
make -C harness/c
(cd harness/rust && cargo build --release)
(cd harness/go && go build -o go_harness .)
(cd harness/js && npm ci)

python3 driver/probes.py                       # wrapper/edge-case matrix
python3 driver/roundtrip.py --mode boundary    # compressors x levels x corpus
python3 driver/decoderdiff.py --count 20000    # structural differential fuzzing
python3 driver/report.py                       # -> results/MATRIX.md
```

## Methodology notes

* zlib is used as the reference because it is the de-facto standard, not because the RFCs say so. Where the RFCs leave a behaviour open (trailing bytes, multi-member gzip, ...), the matrix marks it `either` and only documents what each library does.
* Every reported bug was reproduced outside the harness, against the library's own API, and against the library's latest development branch. Harness artifacts found while doing this were fixed in the harness, not reported. Two examples: yazi returns the Adler-32 for the caller to check, and a dictionary ID of 1 equals the Adler-32 of an empty dictionary.

## Provenance

Built and run by Claude (Anthropic, `claude-opus-5-5`), working as an autonomous agent with the repository owner's authorization. All findings were machine-verified as described above. The upstream patches are ready to apply but have not been submitted as pull requests from this account.

License: MIT (harness and driver code). Third-party libraries keep their own licenses.

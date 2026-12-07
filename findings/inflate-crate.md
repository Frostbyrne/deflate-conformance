# inflate crate 0.4.5: silently returns empty output for some valid streams

**Status:** confirmed through the crate's own `inflate::inflate_bytes` ([repro](repro/rs-inflate/main.rs)). The crate (image-rs/inflate) has been **archived since 2019**, so it cannot get an upstream fix. It still had about 2.2M downloads in the last 90 days (12.1M total), mostly pulled in transitively by older `png` releases. Direct dependents include fyrox-impl, dmi, swf-parser and lnpbp_bech32.

```rust
inflate::inflate_bytes(&hex("05ca2101000000009053fe6f2313"))   // Ok([])   — zlib: b"4"
inflate::inflate_bytes(&hex("05dc8100000000009015ff95062410")) // Ok([])   — zlib: b" "
```

Both are valid one-block streams (dynamic Huffman, a single literal then EOB) that zlib, puff, libdeflate and every other decoder in the lab decode to one byte. The structural fuzzer found 5 such cases in 1,000 streams in one CI shard. Minimal hand-built case: literal `a` with a 2-bit code followed by a 1-bit EOB code returns `Ok([])`; `ab` with the same tree decodes correctly. The output is lost only when the stream ends right after the last literal, which points to the final literal being left in an internal buffer when the stream ends.

The probe matrix also shows the crate accepting truncated input (`raw/truncated-1`, `raw/truncated-half`, `zlib/missing-adler`) and returning partial output as success. Upstream issue #27 (2017) reported that too.

The round-trip suite found a related symptom: on some valid streams produced by lodepng and zlib.js, the crate drops exactly the **last byte** (131,073 → 131,072 and 262,145 → 262,144 bytes), again returning `Ok`.

**Recommendation:** migrate to `miniz_oxide`, `fdeflate` or `zlib-rs`. Proposed RustSec "unmaintained" advisory text is in [OUTREACH.md](../OUTREACH.md).

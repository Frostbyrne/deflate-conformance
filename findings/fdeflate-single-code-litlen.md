# fdeflate rejects a dynamic block whose only literal/length code is end-of-block

**Status:** confirmed on fdeflate 0.3.7 and on `main` at a13ea98 (2026-12-02). Not filed upstream.

## Reproducer

zlib stream, 18 bytes. This is what libflate 2.3.2 writes for empty input:

```
789c05c081000000000090ff6b0000000001
```

```rust
fdeflate::decompress_to_vec(&hex("789c05c081000000000090ff6b0000000001"))
// Err(BadCodeLengthHuffmanTree)
```

All 15 other decoders in the lab accept it and return 0 bytes. Every libflate stream ends with such a block, so fdeflate fails on all libflate zlib output: 21 of 3,000 fuzz cases and 6 round-trip inputs.

## What the stream contains

A single final dynamic block with HLIT=257 and HDIST=1. The only non-zero literal/length code length is symbol 256 (end-of-block) with length 1. The one distance code also has length 1.

## Why it is valid in practice

RFC 1951 does not say whether a one-symbol literal/length code is allowed. The reference implementations allow it:

* zlib `inftrees.c`: `if (left > 0 && (type == CODES || max != 1)) return -1; /* incomplete set */`. An incomplete set is allowed for `LENS` and `DISTS` when the only code length is 1.
* puff.c (Mark Adler's reference decoder): `/* incomplete code ok only for single length 1 code */`, applied to both the literal/length and the distance code.
* libdeflate, miniz, miniz_oxide, zlib-rs, zlib-ng, Go, .NET, Node, pako and fflate accept it.

fdeflate's `huffman::build_table` handles zero- and one-symbol codes only when `is_distance_table` is true (its comment says "which are only allowed for distance codes"). `build_tables` then returns `BadCodeLengthHuffmanTree`, which is also a misleading error name, because the code-length code is fine.

## Impact

PNG files written with libflate-based encoders cannot be decoded by the `png` crate, which uses fdeflate. Any encoder that ends a stream with an empty dynamic block containing only EOB is affected the same way.

## Suggested fix

Allow the one-code case for the literal/length table when the single symbol is 256 with length 1. That symbol has to be 256, because `build_tables` already rejects tables where `code_lengths[256] == 0`. Any other bit pattern is an invalid code and should return an error.

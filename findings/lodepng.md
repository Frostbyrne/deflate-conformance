# lodepng (2026-12-03, 079d5f9): `lodepng_inflate` rejects every raw DEFLATE stream from Go's compress/flate

**Status:** confirmed. One-character fix plus a unit test in [patches/lodepng-0001-stored-block-at-end.patch](../patches/lodepng-0001-stored-block-at-end.patch). Not reported upstream before (searched 2026-12-07).

`inflateNoCompression` checks `if(bytepos + 4 >= size) return 52;` before reading LEN/NLEN. That rejects any stored block whose four length bytes are the last four bytes of the input, which is exactly the shape of an empty final stored block (`01 00 00 ff ff`).

* Go's `compress/flate` ends every stream with that block, so `lodepng_inflate` fails on all Go raw DEFLATE output, at every level, with error 52 "jumped past memory while inflating".
* zlib's raw output for empty input at level 0 is exactly those 5 bytes, and it fails too.
* PNG decoding and `lodepng_zlib_decompress` are not affected, because the Adler-32 trailer follows the deflate data.

With the fix, the full lodepng unit test suite passes. The new test fails without the fix (`Expected 0 got 52`).

## Status (2026-12-07): FIXED upstream
The maintainer fixed this in [95678a980e](https://github.com/lvandeve/lodepng/commit/95678a980e) (lvandeve/lodepng#238), with a test. Re-verified with this lab's harness built against master: the 5-byte empty stored block decodes, all 50 Go raw outputs (levels 0–9) decode correctly, and all 369 rejections from the 18,000-stream CI fuzz now match zlib.

Note (2026-12-10): upstream rewrote the fix commit; it is now [95678a980e](https://github.com/lvandeve/lodepng/commit/95678a980e) on master (was 18105343a8, same message and content).

# libflate 2.3.2: gzip FHCRC computed over the wrong bytes; ISIZE never checked

**Status:** confirmed on 2.3.2 and on master at fd6cfb6. Fix and tests in `patches/libflate-0001-fhcrc-isize.patch`.

1. **FHCRC.** `Header::crc16()` re-serializes the header with `is_verified: false`, so the CRC covers an FLG byte *without* the FHCRC bit. RFC 1952 requires the CRC-32 of all header bytes before the CRC16, with FLG exactly as written. As a result:
   - libflate rejects every FHCRC gzip written by GNU gzip or Python (`CRC16 of GZIP header mismatched`);
   - gzip files that libflate writes with `HeaderBuilder::verify()` are rejected by GNU gzip (`header checksum 0x3de9 != computed checksum 0x2cc0`).
2. **ISIZE.** The trailer's ISIZE is read but never compared with the decoded length, so a corrupted ISIZE goes undetected. GNU gzip reports `length error` for the same file.

The patch hashes the exact header bytes read (decoder) and written (encoder), and checks ISIZE, skipped under `cfg(fuzzing)` like the existing CRC-32 check. All 119 existing tests pass. The 3 new tests fail on master. End-to-end: the encoder's FHCRC output now passes `gzip -t`.

Not in the patch: libflate also accepts reserved FLG bits (RFC 1952 says a decoder must give an error), and some incomplete Huffman codes that zlib rejects. See the matrix.

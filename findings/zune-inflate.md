# zune-inflate 0.2.54: panic / CorruptData on valid streams (bit-buffer underflow in the fast loop)

**Status:** confirmed on 0.2.54 (crates.io) and on `dev` at f690efe (2026-12-06). Fix and a 246-byte regression stream in `patches/zune-inflate-0001-offset-subtable-refill.patch`.

In `decode_deflate`'s fast loop, a fast literal (≤11 bits), a length code that needs a subtable (11 + up to 4 + 5 extra) and the offset-table pointer (8) can consume 38 of the ≥56 buffered bits. That leaves 18, but the rest of a 15-bit offset codeword plus 13 extra bits needs up to 20. `bits_left` (a `u8`) underflows: `debug_assert` in debug builds, silent wraparound in release. The next refill then moves the input position too far. Result on **valid** input: `range start index N out of range` panic in `BitStreamReader::refill_slow`, or a `CorruptData` error.

Found by the structural fuzzer (2 of 3,000 cases, both valid streams that zlib, libdeflate, miniz_oxide and Go decode). Minimized by bisecting to the triggering symbol, then rebuilt as a hand-made 246-byte stream that fails at 56 of 64 bit alignments.

libdeflate, which this loop is modeled on, refills at exactly this point. zune still has the comment "refill to handle some weird edge case…" but not the refill. The patch restores it (`if bits_left < 32 { refill() }`). The dev branch's test results are unchanged (32 passed / 30 failed before and after; the failures are in the in-progress streaming decoder). The new test fails without the fix.

## Second bug: stored block near the end of the input (patch 0002)

After a stored block, the input position is recomputed as `position - bits_left/8`. Near the end of the input, `bits_left` also counts zero bytes padded in by `refill_slow` (`over_read`) that were never read from the input. The position is rewound into the stored block's LEN/NLEN, and the next block header is read from there, giving `Reserved block type 0b11 encountered` on **valid** streams.

* Minimal case: `02 00 00 00 ff ff 03 00` (empty fixed block, empty stored block, empty final fixed block).
* **Real zlib output triggers it:** raw `compress(data) + Z_SYNC_FLUSH + Z_FINISH` ends with exactly this tail. 9 of 45 such zlib streams failed, all of them short ones in raw format.
* Fix: [patches/zune-inflate-0002-stored-block-near-end.patch](../patches/zune-inflate-0002-stored-block-near-end.patch). Two new tests fail without it; dev's lib test results are unchanged.

With both patches, all 8 zune-inflate failures on valid streams from the 18,000-stream CI fuzz (7 panics, 1 rejection) decode byte-identically to zlib.

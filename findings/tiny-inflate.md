# tiny-inflate 1.0.3: valid streams rejected, truncated input hangs or returns garbage

**Status:** confirmed; fix and tests in `patches/tiny-inflate-0001-stored-block-boundary-truncation.patch`. Upstream: foliojs/tiny-inflate. Last commit 2019. About 50.8M weekly npm downloads; used by fontkit 2.x for WOFF decoding, and through fontkit by pdfkit and react-pdf. Matches upstream issues #4 (2018) and #8 (2020), both still open.

| # | Bug | Effect | Lab evidence |
|---|-----|--------|--------------|
| 1 | `while (d.bitcount > 8)` should be `>= 8` before a stored block | Valid stream → `Data error` when the block header ends on a byte boundary. Breaks Go `compress/flate` output (ends with an empty stored block) and zlib output that switches to stored blocks. The WOFF in #4 fails on its `loca` table. | 17 REJECTs of fully valid streams (21 total) per 3,000 fuzz cases; many round-trip REJECTs on go-stdlib and miniz_oxide output |
| 2 | No end-of-input check: reading past the end yields zero bits | Truncated input returns garbage with no error, or loops forever (synchronous; the event loop is blocked). | 178 TIMEOUTs + 8 truncation ACCEPTs per 3,000 fuzz cases; issue #8's file hangs |
| 3 | No validation of distance > output, or of symbols 286/287 and 30/31 | Wrong output instead of an error | probe matrix rows `raw/dist-too-far`, `raw/fixed-dist-30`, `raw/fixed-lit-286` |

Verification:
- With the patch: 9/9 mocha tests pass. 4 new tests fail on master (one hangs).
- The fuzzer runs the patched copy as `tiny-inflate-fixed`; see README.
- All 14 compressed tables of the #4 font decode identically to Node's zlib.

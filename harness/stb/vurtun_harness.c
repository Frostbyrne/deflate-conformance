/* vurtun/lib harness: sinfl.h (decoder) and sdefl.h (encoder).
 *   sinfl : raw  -> sinflate(out, cap, in, size)
 *           zlib -> zsinflate(out, cap, in, size)
 *           gzip -> unsupported; compress -> unsupported
 *   sdefl : raw  -> sdeflate(&s, out, in, n, lvl)
 *           zlib -> zsdeflate(&s, out, in, n, lvl)
 *           gzip -> unsupported; decompress -> unsupported
 *           output buffer: sdefl_bound(n) (+6 for zlib header/trailer, as zsdeflate adds them)
 *           level mapping: sdefl levels are 0..8 (SDEFL_LVL_MAX); protocol level 9 -> 8,
 *           0..8 passed through unchanged (sdefl level 0 is its fastest mode, not stored).
 * Usage: vurtun_harness <sinfl|sdefl>
 *
 * Output sizing for sinfl: sinflate/zsinflate need a fixed capacity and return -2 when
 * it is too small. The harness starts at 64 KiB and doubles on -2, up to 64 MiB, then
 * reports "limit".
 *
 * Faithfulness notes (library behaviour, reported as-is):
 *  - sinflate signals ONLY "output buffer too small" (-2) as an error. On corrupt input
 *    (block type 3, bad stored LEN/NLEN, stored block past end, length code 286/287) it
 *    returns the number of bytes produced so far, which is indistinguishable from
 *    success; the harness therefore reports status ok with that output.
 *  - zsinflate does not parse the 2-byte zlib header at all (skips it), returns -1 for
 *    size < 6 or Adler-32 mismatch, and reads the Adler-32 from the LAST 4 BYTES of the
 *    input buffer (not from after the end of the deflate stream).
 *  - sinfl has no input bounds checking in its bit reader: sinfl_refill always loads 8
 *    bytes at the read pointer and Huffman decoding never checks for the end of input.
 *    To make results deterministic, the harness copies the input into an mmap'd region
 *    where it is followed by PAD zero bytes and then a PROT_NONE guard page. Valid
 *    streams only ever need the 8-byte lookahead; any read further past the end hits
 *    the guard page and crashes (reported by the driver as a crash = over-read).
 *    Without this the library would read whatever heap memory follows the buffer.
 */
#define _DEFAULT_SOURCE
#include "common.h"
#include <sys/mman.h>
#include <unistd.h>

#define SINFL_IMPLEMENTATION
#include "sinfl.h"
#define SDEFL_IMPLEMENTATION
#include "sdefl.h"

#define PAD 64
#define OUT_GUARD (64u << 10) /* > max DEFLATE distance 32768 + 16-byte SIMD load */

static int which;

static void sinfl_decompress_(int fmt, const uint8_t *in, uint32_t n) {
  if (fmt == 2) { respond_unsup(); return; }
  size_t pg = (size_t)sysconf(_SC_PAGESIZE);
  size_t body = ((size_t)n + PAD + pg - 1) / pg * pg;
  uint8_t *region = mmap(NULL, body + pg, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (region == MAP_FAILED) { respond_err("harness: mmap failed"); return; }
  mprotect(region + body, pg, PROT_NONE);
  uint8_t *src = region + body - PAD - n; /* zero padding (fresh anonymous map) follows */
  memcpy(src, in, n);
  size_t cap = 1 << 16;
  for (;;) {
    /* Output buffer: fresh zeroed anonymous map, preceded by an OUT_GUARD PROT_NONE region.
     * sinfl does not reject distances that reach before the start of the output (nor
     * distance codes 30/31, which it decodes as offset 0 = a copy of not-yet-written
     * bytes). With malloc those reads hit arbitrary heap and results vary run to run;
     * here the former deterministically fault (driver: crash) and the latter read zeros. */
    size_t ocap = (cap + pg - 1) / pg * pg;
    uint8_t *oreg = mmap(NULL, OUT_GUARD + ocap, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (oreg == MAP_FAILED) { respond_err("harness: mmap failed"); break; }
    mprotect(oreg, OUT_GUARD, PROT_NONE);
    uint8_t *out = oreg + OUT_GUARD;
    int r = fmt == 0 ? sinflate(out, (int)cap, src, (int)n) : zsinflate(out, (int)cap, src, (int)n);
    if (r >= 0) { respond(0, out, (uint32_t)r); munmap(oreg, OUT_GUARD + ocap); break; }
    munmap(oreg, OUT_GUARD + ocap);
    if (r == -2) {
      if (cap >= LIMIT) { respond_err("limit"); break; }
      cap *= 2; continue;
    }
    char msg[64];
    snprintf(msg, sizeof msg, "error: %d%s", r, (fmt == 1 && r == -1) ? " (short input or adler32 mismatch)" : "");
    respond_err(msg);
    break;
  }
  munmap(region, body + pg);
}

static struct sdefl sdefl_state; /* large (~1.3 MB); static, as typical sdefl usage */

static void sdefl_compress_(int fmt, int level, const uint8_t *in, uint32_t n) {
  if (fmt == 2) { respond_unsup(); return; }
  int lvl = level > SDEFL_LVL_MAX ? SDEFL_LVL_MAX : level;
  size_t cap = (size_t)sdefl_bound((int)n) + (fmt == 1 ? 6 : 0);
  uint8_t *out = malloc(cap);
  if (!out) { respond_err("harness: malloc failed"); return; }
  int r = fmt == 0 ? sdeflate(&sdefl_state, out, in, (int)n, lvl)
                   : zsdeflate(&sdefl_state, out, in, (int)n, lvl);
  if (r < 0) respond_err("sdeflate returned negative");
  else respond(0, out, (uint32_t)r);
  free(out);
}

static void handle(int op, int fmt, int level, const uint8_t *in, uint32_t n) {
  if (which == 0) { if (op == 1) sinfl_decompress_(fmt, in, n); else respond_unsup(); }
  else { if (op == 0) sdefl_compress_(fmt, level, in, n); else respond_unsup(); }
}

int main(int argc, char **argv) {
  if (argc != 2) { fprintf(stderr, "usage: %s <sinfl|sdefl>\n", argv[0]); return 2; }
  if (!strcmp(argv[1], "sinfl")) which = 0;
  else if (!strcmp(argv[1], "sdefl")) which = 1;
  else { fprintf(stderr, "unknown impl %s\n", argv[1]); return 2; }
  return serve(handle);
}

// puff harness: Mark Adler's reference inflater (zlib/contrib/puff). Decompress only.
// zlib/gzip wrappers are parsed here (header checks + Adler-32 / CRC-32 + ISIZE verification).
// Protocol: see ../PROTOCOL.md
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "puff.h"
#include "zlib.h" /* only for crc32() / adler32() */

#define LIMIT (64ul << 20)

static int read_full(void *b, size_t n) { return fread(b, 1, n, stdin) == n; }
static void respond(uint8_t st, const void *d, uint32_t n) {
  uint8_t h[5] = {st, n & 255, (n >> 8) & 255, (n >> 16) & 255, n >> 24};
  fwrite(h, 1, 5, stdout);
  if (n) fwrite(d, 1, n, stdout);
  fflush(stdout);
}
static void err(const char *m) { respond(1, m, (uint32_t)strlen(m)); }

/* Inflate raw deflate at in[0..n). On success sets *out,*outlen,*used. Returns NULL or error msg. */
static const char *do_puff(const uint8_t *in, unsigned long n, uint8_t **out, unsigned long *outlen,
                           unsigned long *used) {
  static char msg[64];
  unsigned long dlen = 0, slen = n;
  int r = puff(NULL, &dlen, in, &slen); /* size pass */
  if (r != 0) {
    snprintf(msg, sizeof msg, "%s: puff %d", r == 2 ? "truncated" : "error", r);
    return msg;
  }
  if (dlen > LIMIT) return "limit";
  uint8_t *o = malloc(dlen ? dlen : 1);
  unsigned long dlen2 = dlen;
  slen = n;
  r = puff(o, &dlen2, in, &slen);
  if (r != 0) { free(o); snprintf(msg, sizeof msg, "error: puff pass2 %d", r); return msg; }
  *out = o; *outlen = dlen2; *used = slen;
  return NULL;
}

static void decompress(int fmt, const uint8_t *in, uint32_t n) {
  uint8_t *out = NULL; unsigned long olen = 0, used = 0;
  const char *e;
  if (fmt == 0) {
    if ((e = do_puff(in, n, &out, &olen, &used))) { err(e); return; }
    respond(0, out, (uint32_t)olen); free(out); return;
  }
  if (fmt == 1) {
    if (n < 2) { err("truncated: zlib header"); return; }
    if ((in[0] & 15) != 8 || (in[0] >> 4) > 7 || ((in[0] << 8) | in[1]) % 31) { err("error: bad zlib header"); return; }
    if (in[1] & 0x20) { err("error: preset dictionary"); return; }
    if ((e = do_puff(in + 2, n - 2, &out, &olen, &used))) { err(e); return; }
    if (2 + used + 4 > n) { free(out); err("truncated: adler32"); return; }
    const uint8_t *t = in + 2 + used;
    uint32_t want = (uint32_t)t[0] << 24 | t[1] << 16 | t[2] << 8 | t[3];
    if ((uint32_t)adler32(1, out, (uInt)olen) != want) { free(out); err("error: adler32 mismatch"); return; }
    respond(0, out, (uint32_t)olen); free(out); return;
  }
  /* gzip, one member */
  if (n < 10) { err("truncated: gzip header"); return; }
  if (in[0] != 0x1f || in[1] != 0x8b || in[2] != 8) { err("error: bad gzip header"); return; }
  int flg = in[3];
  if (flg & 0xe0) { err("error: reserved gzip flags"); return; }
  size_t p = 10;
  if (flg & 4) { if (p + 2 > n) { err("truncated: extra"); return; } p += 2 + (in[p] | in[p + 1] << 8); }
  if (flg & 8) { while (p < n && in[p]) p++; p++; }
  if (flg & 16) { while (p < n && in[p]) p++; p++; }
  if (flg & 2) p += 2;
  if (p > n) { err("truncated: gzip header"); return; }
  if ((e = do_puff(in + p, n - p, &out, &olen, &used))) { err(e); return; }
  if (p + used + 8 > n) { free(out); err("truncated: gzip trailer"); return; }
  const uint8_t *t = in + p + used;
  uint32_t crc = t[0] | t[1] << 8 | t[2] << 16 | (uint32_t)t[3] << 24;
  uint32_t isz = t[4] | t[5] << 8 | t[6] << 16 | (uint32_t)t[7] << 24;
  if ((uint32_t)crc32(0, out, (uInt)olen) != crc) { free(out); err("error: crc32 mismatch"); return; }
  if ((uint32_t)olen != isz) { free(out); err("error: isize mismatch"); return; }
  respond(0, out, (uint32_t)olen); free(out);
}

int main(void) {
  uint8_t h[7];
  while (read_full(h, 7)) {
    uint32_t n = h[3] | h[4] << 8 | h[5] << 16 | (uint32_t)h[6] << 24;
    uint8_t *b = malloc(n ? n : 1);
    if (n && !read_full(b, n)) return 1;
    if (h[0] != 1 || h[1] > 2) respond(2, "unsupported", 11);
    else decompress(h[1], b, n);
    free(b);
  }
  return 0;
}

// C harness: zlib (madler), zlib-ng (native API), libdeflate, miniz.
// Usage: c_harness <zlib|zlibng|libdeflate|miniz>
// Protocol: see ../PROTOCOL.md
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LIMIT (64u << 20)

static int read_full(void *buf, size_t n) {
  return fread(buf, 1, n, stdin) == n;
}
static void respond(uint8_t status, const void *data, uint32_t len) {
  uint8_t hdr[5] = {status, len & 255, (len >> 8) & 255, (len >> 16) & 255, len >> 24};
  fwrite(hdr, 1, 5, stdout);
  if (len) fwrite(data, 1, len, stdout);
  fflush(stdout);
}
static void respond_err(const char *msg) { respond(1, msg, (uint32_t)strlen(msg)); }
static void respond_unsup(void) { respond(2, "unsupported", 11); }

/* ---------- zlib-family (shared code via macros) ---------- */
#define ZLIB_FAMILY(PFX, STREAM, DEFLATEINIT2, DEFLATE, DEFLATEEND, DEFLATEBOUND, INFLATEINIT2, INFLATE, INFLATEEND) \
static void PFX##_compress(int fmt, int level, const uint8_t *in, uint32_t n) {                             \
  STREAM s; memset(&s, 0, sizeof s);                                                                        \
  int wb = fmt == 0 ? -15 : fmt == 1 ? 15 : 31;                                                             \
  if (DEFLATEINIT2(&s, level, 8 /*Z_DEFLATED*/, wb, 8, 0) != 0) { respond_err("deflateInit2"); return; }    \
  size_t cap = DEFLATEBOUND(&s, n) + 64;                                                                    \
  uint8_t *out = malloc(cap);                                                                               \
  s.next_in = (void *)in; s.avail_in = n; s.next_out = out; s.avail_out = (uint32_t)cap;                     \
  int r = DEFLATE(&s, 4 /*Z_FINISH*/);                                                                      \
  if (r != 1 /*Z_STREAM_END*/) { DEFLATEEND(&s); free(out); respond_err("deflate did not finish"); return; } \
  respond(0, out, (uint32_t)s.total_out);                                                                   \
  DEFLATEEND(&s); free(out);                                                                                \
}                                                                                                           \
static void PFX##_decompress(int fmt, const uint8_t *in, uint32_t n) {                                      \
  STREAM s; memset(&s, 0, sizeof s);                                                                        \
  int wb = fmt == 0 ? -15 : fmt == 1 ? 15 : 31;                                                             \
  if (INFLATEINIT2(&s, wb) != 0) { respond_err("inflateInit2"); return; }                                   \
  size_t cap = 1 << 16, len = 0; uint8_t *out = malloc(cap);                                                \
  s.next_in = (void *)in; s.avail_in = n;                                                                   \
  int r;                                                                                                    \
  for (;;) {                                                                                                \
    if (len == cap) {                                                                                       \
      if (cap >= LIMIT) { INFLATEEND(&s); free(out); respond_err("limit"); return; }                        \
      cap *= 2; out = realloc(out, cap);                                                                    \
    }                                                                                                       \
    s.next_out = out + len; s.avail_out = (uint32_t)(cap - len);                                            \
    uint32_t in_before = s.avail_in; size_t len_before = len;                                               \
    r = INFLATE(&s, 0 /*Z_NO_FLUSH*/);                                                                      \
    len = cap - s.avail_out;                                                                                \
    if (r == 1 /*Z_STREAM_END*/) break;                                                                     \
    if ((r == 0 || r == -5) && (s.avail_out == 0 || s.avail_in != in_before || len != len_before)) continue; \
    char msg[160];                                                                                          \
    snprintf(msg, sizeof msg, "%s: %s", r == 0 || r == -5 ? "truncated" : "error",                          \
             s.msg ? s.msg : "(no msg)");                                                                   \
    INFLATEEND(&s); free(out); respond_err(msg); return;                                                    \
  }                                                                                                         \
  respond(0, out, (uint32_t)len);                                                                           \
  INFLATEEND(&s); free(out);                                                                                \
}

#include "zlib.h"
ZLIB_FAMILY(zl, z_stream, deflateInit2, deflate, deflateEnd, deflateBound, inflateInit2, inflate, inflateEnd)

#include "zlib-ng.h"
ZLIB_FAMILY(ngh, zng_stream, zng_deflateInit2, zng_deflate, zng_deflateEnd, zng_deflateBound, zng_inflateInit2, zng_inflate, zng_inflateEnd)

/* ---------- libdeflate (one-shot API) ---------- */
#include "libdeflate.h"
static void ld_compress(int fmt, int level, const uint8_t *in, uint32_t n) {
  struct libdeflate_compressor *c = libdeflate_alloc_compressor(level);
  if (!c) { respond_err("alloc_compressor"); return; }
  size_t cap = fmt == 0 ? libdeflate_deflate_compress_bound(c, n)
             : fmt == 1 ? libdeflate_zlib_compress_bound(c, n) : libdeflate_gzip_compress_bound(c, n);
  uint8_t *out = malloc(cap + 1);
  size_t r = fmt == 0 ? libdeflate_deflate_compress(c, in, n, out, cap)
           : fmt == 1 ? libdeflate_zlib_compress(c, in, n, out, cap) : libdeflate_gzip_compress(c, in, n, out, cap);
  if (r == 0) respond_err("compress returned 0"); else respond(0, out, (uint32_t)r);
  free(out); libdeflate_free_compressor(c);
}
static void ld_decompress(int fmt, const uint8_t *in, uint32_t n) {
  struct libdeflate_decompressor *d = libdeflate_alloc_decompressor();
  size_t cap = 1 << 16;
  for (;;) {
    uint8_t *out = malloc(cap);
    size_t actual_in = 0, actual_out = 0;
    enum libdeflate_result r =
        fmt == 0 ? libdeflate_deflate_decompress_ex(d, in, n, out, cap, &actual_in, &actual_out)
      : fmt == 1 ? libdeflate_zlib_decompress_ex(d, in, n, out, cap, &actual_in, &actual_out)
                 : libdeflate_gzip_decompress_ex(d, in, n, out, cap, &actual_in, &actual_out);
    if (r == LIBDEFLATE_SUCCESS) { respond(0, out, (uint32_t)actual_out); free(out); break; }
    free(out);
    if (r == LIBDEFLATE_INSUFFICIENT_SPACE) {
      if (cap >= LIMIT) { respond_err("limit"); break; }
      cap *= 2; continue;
    }
    respond_err(r == LIBDEFLATE_BAD_DATA ? "error: bad data" : "error: other");
    break;
  }
  libdeflate_free_decompressor(d);
}

/* ---------- miniz (zlib-compatible mz_ API; no gzip) ---------- */
#define MINIZ_NO_ZLIB_COMPATIBLE_NAMES
#include "miniz.h"
static void mz_compress_(int fmt, int level, const uint8_t *in, uint32_t n) {
  if (fmt == 2) { respond_unsup(); return; }
  mz_stream s; memset(&s, 0, sizeof s);
  if (mz_deflateInit2(&s, level, MZ_DEFLATED, fmt == 0 ? -MZ_DEFAULT_WINDOW_BITS : MZ_DEFAULT_WINDOW_BITS, 9,
                      MZ_DEFAULT_STRATEGY) != MZ_OK) { respond_err("deflateInit2"); return; }
  size_t cap = mz_deflateBound(&s, n) + 64;
  uint8_t *out = malloc(cap);
  s.next_in = in; s.avail_in = n; s.next_out = out; s.avail_out = (unsigned)cap;
  int r = mz_deflate(&s, MZ_FINISH);
  if (r != MZ_STREAM_END) respond_err("deflate did not finish"); else respond(0, out, (uint32_t)s.total_out);
  mz_deflateEnd(&s); free(out);
}
static void mz_decompress_(int fmt, const uint8_t *in, uint32_t n) {
  if (fmt == 2) { respond_unsup(); return; }
  mz_stream s; memset(&s, 0, sizeof s);
  if (mz_inflateInit2(&s, fmt == 0 ? -MZ_DEFAULT_WINDOW_BITS : MZ_DEFAULT_WINDOW_BITS) != MZ_OK) {
    respond_err("inflateInit2"); return;
  }
  size_t cap = 1 << 16, len = 0; uint8_t *out = malloc(cap);
  s.next_in = in; s.avail_in = n;
  for (;;) {
    if (len == cap) {
      if (cap >= LIMIT) { mz_inflateEnd(&s); free(out); respond_err("limit"); return; }
      cap *= 2; out = realloc(out, cap);
    }
    s.next_out = out + len; s.avail_out = (unsigned)(cap - len);
    unsigned in_before = s.avail_in; size_t len_before = len;
    int r = mz_inflate(&s, MZ_NO_FLUSH);
    len = cap - s.avail_out;
    if (r == MZ_STREAM_END) break;
    if ((r == MZ_OK || r == MZ_BUF_ERROR) && (s.avail_out == 0 || s.avail_in != in_before || len != len_before)) continue;
    char msg[64];
    snprintf(msg, sizeof msg, "%s: %d", r == MZ_OK || r == MZ_BUF_ERROR ? "truncated" : "error", r);
    mz_inflateEnd(&s); free(out); respond_err(msg); return;
  }
  respond(0, out, (uint32_t)len);
  mz_inflateEnd(&s); free(out);
}

int main(int argc, char **argv) {
  if (argc != 2) { fprintf(stderr, "usage: %s <zlib|zlibng|libdeflate|miniz>\n", argv[0]); return 2; }
  const char *impl = argv[1];
  int which = !strcmp(impl, "zlib") ? 0 : !strcmp(impl, "zlibng") ? 1 : !strcmp(impl, "libdeflate") ? 2
            : !strcmp(impl, "miniz") ? 3 : -1;
  if (which < 0) { fprintf(stderr, "unknown impl %s\n", impl); return 2; }
  uint8_t hdr[7];
  while (read_full(hdr, 7)) {
    uint32_t n = hdr[3] | hdr[4] << 8 | hdr[5] << 16 | (uint32_t)hdr[6] << 24;
    uint8_t *buf = malloc(n ? n : 1);
    if (n && !read_full(buf, n)) return 1;
    int op = hdr[0], fmt = hdr[1], level = hdr[2];
    if (fmt > 2 || op > 1) respond_unsup();
    else if (op == 0) {
      switch (which) {
        case 0: zl_compress(fmt, level, buf, n); break;
        case 1: ngh_compress(fmt, level, buf, n); break;
        case 2: ld_compress(fmt, level, buf, n); break;
        case 3: mz_compress_(fmt, level, buf, n); break;
      }
    } else {
      switch (which) {
        case 0: zl_decompress(fmt, buf, n); break;
        case 1: ngh_decompress(fmt, buf, n); break;
        case 2: ld_decompress(fmt, buf, n); break;
        case 3: mz_decompress_(fmt, buf, n); break;
      }
    }
    free(buf);
  }
  return 0;
}

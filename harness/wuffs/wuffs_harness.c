// Wuffs harness (release/c/wuffs-v0.4.c): wuffs_deflate__decoder / wuffs_zlib__decoder /
// wuffs_gzip__decoder via transform_io and io_buffers. Decode only (Wuffs has no compressor).
// Checksums are verified by Wuffs itself (default; no quirks set).
#define WUFFS_IMPLEMENTATION
#define WUFFS_CONFIG__MODULES
#define WUFFS_CONFIG__MODULE__BASE
#define WUFFS_CONFIG__MODULE__CRC32
#define WUFFS_CONFIG__MODULE__ADLER32
#define WUFFS_CONFIG__MODULE__DEFLATE
#define WUFFS_CONFIG__MODULE__ZLIB
#define WUFFS_CONFIG__MODULE__GZIP
#include "wuffs-v0.4.c"
#include "common.h"

static void do_compress(int fmt, int level, const uint8_t *in, uint32_t n) {
  (void)fmt; (void)level; (void)in; (void)n;
  respond_unsup();
}

#define DECODE(PFX)                                                                         \
  do {                                                                                      \
    PFX##__decoder *dec = PFX##__decoder__alloc();                                          \
    if (!dec) { respond_err("alloc"); return; }                                             \
    wuffs_base__range_ii_u64 wl = PFX##__decoder__workbuf_len(dec);                         \
    size_t wlen = (size_t)wl.max_incl;                                                      \
    uint8_t *work = malloc(wlen ? wlen : 1);                                                \
    for (;;) {                                                                              \
      status = PFX##__decoder__transform_io(dec, &dst, &src,                                \
                                            wuffs_base__make_slice_u8(work, wlen));         \
      if (status.repr == wuffs_base__suspension__short_write) {                             \
        if (cap >= LIMIT) { limit = 1; break; }                                             \
        cap *= 2;                                                                           \
        out = realloc(out, cap);                                                            \
        dst.data.ptr = out; dst.data.len = cap;                                             \
        continue;                                                                           \
      }                                                                                     \
      break;                                                                                \
    }                                                                                       \
    free(work); free(dec);                                                                  \
  } while (0)

static void do_decompress(int fmt, const uint8_t *in, uint32_t n) {
  size_t cap = 1 << 16;
  uint8_t *out = malloc(cap);
  wuffs_base__io_buffer dst = wuffs_base__make_io_buffer(
      wuffs_base__make_slice_u8(out, cap), wuffs_base__empty_io_buffer_meta());
  // Whole input is available and the source is closed (no more bytes will come).
  wuffs_base__io_buffer src = wuffs_base__ptr_u8__reader((uint8_t *)in, n, true);
  wuffs_base__status status = wuffs_base__make_status(NULL);
  int limit = 0;
  if (fmt == 0) DECODE(wuffs_deflate);
  else if (fmt == 1) DECODE(wuffs_zlib);
  else DECODE(wuffs_gzip);

  if (limit) { respond_err("limit"); free(out); return; }
  if (wuffs_base__status__is_ok(&status)) {
    respond(0, out, (uint32_t)dst.meta.wi);
  } else {
    // Errors, suspensions (e.g. short_read on a closed source) and notes (e.g. zlib
    // "dictionary required") all mean the stream was not fully decoded.
    const char *m = wuffs_base__status__message(&status);
    char msg[200];
    snprintf(msg, sizeof msg, "%s: %s",
             wuffs_base__status__is_error(&status) ? "error"
             : wuffs_base__status__is_suspension(&status) ? "suspension" : "note",
             m ? m : "(null)");
    respond_err(msg);
  }
  free(out);
}

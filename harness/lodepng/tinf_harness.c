/* jibsen/tinf harness (decompress only; tinf has no compressor).
 * raw -> tinf_uncompress, zlib -> tinf_zlib_uncompress, gzip -> tinf_gzip_uncompress.
 * tinf is one-shot and needs the output buffer size up front. We hand it a buffer of exactly
 * the 64 MiB cap (malloc'd, so untouched pages cost nothing). For raw, TINF_BUF_ERROR then
 * means "output exceeds the cap" -> "limit". For gzip, tinf itself reads ISIZE from the last
 * 4 input bytes (the documented tgunzip approach) and returns TINF_BUF_ERROR if ISIZE > buffer
 * -> "limit". tinf_zlib_uncompress folds an inner TINF_BUF_ERROR into TINF_DATA_ERROR, so an
 * oversized zlib stream is reported as plain "error: TINF_DATA_ERROR" (status is error either way).
 * Note: the zlib/gzip wrappers in tinf take the trailer from the END of the input buffer, so
 * trailing bytes after the stream are not ignored by the library; we report what it returns. */
#include "common.h"
#include "tinf.h"

static void do_compress(int fmt, int level, const uint8_t *in, uint32_t n) {
  (void)fmt; (void)level; (void)in; (void)n;
  respond_unsup();
}

static void do_decompress(int fmt, const uint8_t *in, uint32_t n) {
  unsigned char *out = malloc(LIMIT);
  if (!out) { respond_err("malloc"); return; }
  unsigned int outlen = LIMIT;
  int r = fmt == 0 ? tinf_uncompress(out, &outlen, in, n)
        : fmt == 1 ? tinf_zlib_uncompress(out, &outlen, in, n)
                   : tinf_gzip_uncompress(out, &outlen, in, n);
  if (r == TINF_OK) respond(0, out, outlen);
  else if (r == TINF_BUF_ERROR) {
    char m[128];
    if (fmt == 2 && n >= 4)
      snprintf(m, sizeof m, "limit: TINF_BUF_ERROR (gzip ISIZE read by tinf from last 4 input bytes = %u > 64 MiB)",
               (unsigned)(in[n - 4] | in[n - 3] << 8 | in[n - 2] << 16 | (uint32_t)in[n - 1] << 24));
    else snprintf(m, sizeof m, "limit: TINF_BUF_ERROR");
    respond_err(m);
  }
  else if (r == TINF_DATA_ERROR) respond_err("error: TINF_DATA_ERROR");
  else { char m[64]; snprintf(m, sizeof m, "error: %d", r); respond_err(m); }
  free(out);
}

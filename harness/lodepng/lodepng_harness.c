/* lodepng zlib/deflate API harness.
 * decompress: raw -> lodepng_inflate, zlib -> lodepng_zlib_decompress, gzip -> unsupported
 *             (lodepng has no gzip support). Default LodePNGDecompressSettings, except
 *             max_output_size = 64 MiB (the documented knob; exceeding it is error 109 -> "limit").
 * compress:   raw -> lodepng_deflate, zlib -> lodepng_zlib_compress, default
 *             LodePNGCompressSettings (level is ignored: lodepng has no level parameter). */
#include "common.h"
#include "lodepng.h"

static void do_compress(int fmt, int level, const uint8_t *in, uint32_t n) {
  (void)level;
  if (fmt == 2) { respond_unsup(); return; }
  unsigned char *out = NULL; size_t outsize = 0;
  unsigned e = fmt == 0 ? lodepng_deflate(&out, &outsize, in, n, &lodepng_default_compress_settings)
                        : lodepng_zlib_compress(&out, &outsize, in, n, &lodepng_default_compress_settings);
  if (e) {
    char msg[200]; snprintf(msg, sizeof msg, "error %u: %s", e, lodepng_error_text(e));
    respond_err(msg);
  } else respond(0, out, (uint32_t)outsize);
  free(out);
}

static void do_decompress(int fmt, const uint8_t *in, uint32_t n) {
  if (fmt == 2) { respond_unsup(); return; }
  LodePNGDecompressSettings s;
  lodepng_decompress_settings_init(&s);
  s.max_output_size = LIMIT;
  unsigned char *out = NULL; size_t outsize = 0;
  unsigned e = fmt == 0 ? lodepng_inflate(&out, &outsize, in, n, &s)
                        : lodepng_zlib_decompress(&out, &outsize, in, n, &s);
  if (e) {
    char msg[200];
    snprintf(msg, sizeof msg, "%s %u: %s", e == 109 ? "limit: error" : "error", e, lodepng_error_text(e));
    respond_err(msg);
  } else if (outsize > LIMIT) respond_err("limit");
  else respond(0, out, (uint32_t)outsize);
  free(out);
}

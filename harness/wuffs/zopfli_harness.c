// zopfli harness: ZopfliCompress with ZopfliInitOptions defaults, except numiterations = 5
// (default is 15) for speed. Compress only; zopfli has no decompressor. The requested
// level is ignored (zopfli has no levels).
#include "zopfli.h"
#include "common.h"

static void do_compress(int fmt, int level, const uint8_t *in, uint32_t n) {
  (void)level;
  ZopfliOptions opt;
  ZopfliInitOptions(&opt);
  opt.numiterations = 5;
  ZopfliFormat f = fmt == 0 ? ZOPFLI_FORMAT_DEFLATE : fmt == 1 ? ZOPFLI_FORMAT_ZLIB : ZOPFLI_FORMAT_GZIP;
  unsigned char *out = NULL;
  size_t outsize = 0;
  ZopfliCompress(&opt, f, in, n, &out, &outsize);  // void API: no error reporting
  respond(0, out, (uint32_t)outsize);
  free(out);
}

static void do_decompress(int fmt, const uint8_t *in, uint32_t n) {
  (void)fmt; (void)in; (void)n;
  respond_unsup();
}

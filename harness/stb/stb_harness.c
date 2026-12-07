/* stb harness: nothings/stb
 *   stb-image       : stb_image.h zlib decoder
 *                     zlib -> stbi_zlib_decode_malloc_guesssize_headerflag(.., 16384, .., 1)
 *                     raw  -> stbi_zlib_decode_noheader_malloc
 *                     gzip -> unsupported (stb_image has no gzip support)
 *                     compress -> unsupported
 *   stb-image-write : stb_image_write.h stbi_zlib_compress (emits zlib format only)
 *                     raw/gzip -> unsupported; decompress -> unsupported
 *                     quality mapping: level 0..9 -> quality = 5 + (max(level,1)-1)*3/8,
 *                     i.e. 0,1,2->5  3,4,5->6  6,7,8->7  9->8. (stb clamps quality<5 to 5,
 *                     stb's own PNG writer default is 8; there is no stored/level-0 mode.)
 * Usage: stb_harness <stb_image|stb_image_write>
 *
 * 64 MiB output cap: stb_image's malloc-based decoders grow their output buffer with
 * STBI_REALLOC (a documented stb_image customization macro). We route it through
 * capped_realloc, which refuses allocations above 64 MiB; stb then fails with
 * "outofmem" and the harness reports "limit". Starting at 16384 bytes and doubling,
 * stb only requests >64 MiB when the output really exceeds 64 MiB.
 *
 * Note: stb_image does not verify the zlib Adler-32 trailer and does not require it to
 * be present; that is library behaviour and is reported as-is. stbi_failure_reason()
 * is a global that some error paths (e.g. block type 3) do not set, so the message may
 * be stale/"(none)"; the error status itself is what matters.
 */
#include "common.h"

static int hit_limit;
static void *capped_realloc(void *p, size_t newsz) {
  if (newsz > LIMIT) { hit_limit = 1; return NULL; }
  return realloc(p, newsz);
}
#define STBI_MALLOC(sz) malloc(sz)
#define STBI_REALLOC(p, newsz) capped_realloc(p, newsz)
#define STBI_FREE(p) free(p)
#define STBI_NO_STDIO
#define STBI_ONLY_PNG /* keeps the zlib decoder; drops unrelated image codecs */
#define STB_IMAGE_IMPLEMENTATION
#include "stb_image.h"

#define STBI_WRITE_NO_STDIO
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "stb_image_write.h"

static int which;

static void stb_decompress(int fmt, const uint8_t *in, uint32_t n) {
  if (fmt == 2) { respond_unsup(); return; }
  int outlen = 0;
  hit_limit = 0;
  char *out = fmt == 1
      ? stbi_zlib_decode_malloc_guesssize_headerflag((const char *)in, (int)n, 16384, &outlen, 1)
      : stbi_zlib_decode_noheader_malloc((const char *)in, (int)n, &outlen);
  if (!out) {
    if (hit_limit) { respond_err("limit"); return; }
    const char *why = stbi_failure_reason();
    char msg[128];
    snprintf(msg, sizeof msg, "error: %s", why ? why : "(none)");
    respond_err(msg);
    return;
  }
  respond(0, out, (uint32_t)outlen);
  free(out);
}

static void stbw_compress(int fmt, int level, const uint8_t *in, uint32_t n) {
  if (fmt != 1) { respond_unsup(); return; }
  if (level > 9) level = 9;
  int quality = 5 + ((level < 1 ? 1 : level) - 1) * 3 / 8;
  int outlen = 0;
  unsigned char *out = stbi_zlib_compress((unsigned char *)in, (int)n, &outlen, quality);
  if (!out) { respond_err("stbi_zlib_compress returned NULL"); return; }
  respond(0, out, (uint32_t)outlen);
  free(out);
}

static void handle(int op, int fmt, int level, const uint8_t *in, uint32_t n) {
  if (which == 0) { if (op == 1) stb_decompress(fmt, in, n); else respond_unsup(); }
  else { if (op == 0) stbw_compress(fmt, level, in, n); else respond_unsup(); }
}

int main(int argc, char **argv) {
  if (argc != 2) { fprintf(stderr, "usage: %s <stb_image|stb_image_write>\n", argv[0]); return 2; }
  if (!strcmp(argv[1], "stb_image")) which = 0;
  else if (!strcmp(argv[1], "stb_image_write")) which = 1;
  else { fprintf(stderr, "unknown impl %s\n", argv[1]); return 2; }
  return serve(handle);
}

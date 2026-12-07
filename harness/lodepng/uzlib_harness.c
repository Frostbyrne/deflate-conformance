/* pfalcon/uzlib harness.
 * decompress: in-memory source (source/source_limit = whole input, no read callback), whole
 *   output in memory (no dictionary ring, uzlib_uncompress_init(&d, NULL, 0)), as in
 *   examples/tgunzip. zlib -> uzlib_zlib_parse_header, gzip -> uzlib_gzip_parse_header, then
 *   uzlib_uncompress_chksum() repeatedly until TINF_DONE (raw: no header parse, checksum type
 *   NONE). The output buffer is the 64 MiB cap + 1 byte; we request output in 64 KiB chunks via
 *   dest_limit and report "limit" once more than 64 MiB has been produced without TINF_DONE.
 *   We report the library's verdict: TINF_DONE -> ok, negative -> error. We do NOT add an
 *   input-EOF check of our own (uzlib's getter returns 0 bytes past end of input and sets
 *   d.eof, which the library itself only consults in Huffman blocks).
 * compress: uzlib_compress is a raw-deflate compressor (static Huffman, one block) driven as in
 *   examples/tgzip: zlib_start_block / uzlib_compress / zlib_finish_block, dict_size 32768,
 *   hash_bits 12. Level is ignored (no level parameter).
 *   raw -> comp.outbuf. gzip -> the gzip framing exactly as upstream examples/tgzip/tgzip.c writes
 *   it (10-byte header, CRC from uzlib_crc32, ISIZE). NOTE: that framing is example/harness code
 *   (it is upstream's example, but not a library function). zlib -> unsupported (no library or
 *   example support for zlib framing on the compress side). */
#include "common.h"
#include "uzlib.h"

static void do_compress(int fmt, int level, const uint8_t *in, uint32_t n) {
  (void)level;
  if (fmt == 1) { respond_unsup(); return; }
  struct uzlib_comp comp = {0};
  comp.dict_size = 32768;
  comp.hash_bits = 12;
  size_t hash_size = sizeof(uzlib_hash_entry_t) * (1 << comp.hash_bits);
  comp.hash_table = malloc(hash_size);
  memset(comp.hash_table, 0, hash_size);
  zlib_start_block(&comp);
  uzlib_compress(&comp, in, n);
  zlib_finish_block(&comp);
  if (fmt == 0) {
    respond(0, comp.outbuf, (uint32_t)comp.outlen);
  } else {
    size_t tot = 10 + (size_t)comp.outlen + 8;
    uint8_t *g = malloc(tot);
    static const uint8_t gh[10] = {0x1f, 0x8b, 0x08, 0x00, 0, 0, 0, 0, 0x04, 0x03};
    memcpy(g, gh, 10);
    if (comp.outlen) memcpy(g + 10, comp.outbuf, comp.outlen);
    uint32_t crc = ~uzlib_crc32(in, n, ~0u);
    uint8_t *t = g + 10 + comp.outlen;
    for (int i = 0; i < 4; i++) { t[i] = (crc >> (8 * i)) & 255; t[4 + i] = (n >> (8 * i)) & 255; }
    respond(0, g, (uint32_t)tot);
    free(g);
  }
  free(comp.outbuf);
  free(comp.hash_table);
}

static void do_decompress(int fmt, const uint8_t *in, uint32_t n) {
  uzlib_init(); /* documented first call (examples/tgunzip); a no-op unless RUNTIME_BITS_TABLES */
  struct uzlib_uncomp d;
  memset(&d, 0, sizeof d);
  uzlib_uncompress_init(&d, NULL, 0);
  d.source = in;
  d.source_limit = in + n;
  d.source_read_cb = NULL;
  int res;
  if (fmt == 1) {
    res = uzlib_zlib_parse_header(&d);
    if (res < 0) { char m[64]; snprintf(m, sizeof m, "error: header %d", res); respond_err(m); return; }
  } else if (fmt == 2) {
    res = uzlib_gzip_parse_header(&d);
    if (res != TINF_OK) { char m[64]; snprintf(m, sizeof m, "error: header %d", res); respond_err(m); return; }
  }
  /* One byte of headroom past the cap: an output of exactly LIMIT bytes needs one more call
     (with room left) for uzlib to see the end-of-block and return TINF_DONE; "limit" is only
     reported once more than LIMIT bytes have actually been produced. */
  unsigned char *out = malloc((size_t)LIMIT + 1);
  if (!out) { respond_err("malloc"); return; }
  d.dest_start = d.dest = out;
  res = TINF_OK;
  while (res == TINF_OK) {
    size_t room = (size_t)(out + LIMIT + 1 - d.dest);
    if (room == 0) { free(out); respond_err("limit"); return; }
    d.dest_limit = d.dest + (room < 65536 ? room : 65536);
    res = uzlib_uncompress_chksum(&d);
  }
  if (res == TINF_DONE) respond(0, out, (uint32_t)(d.dest - out));
  else {
    char m[64];
    snprintf(m, sizeof m, "error: %s (%d)", res == TINF_DATA_ERROR ? "TINF_DATA_ERROR"
             : res == TINF_CHKSUM_ERROR ? "TINF_CHKSUM_ERROR" : res == TINF_DICT_ERROR ? "TINF_DICT_ERROR" : "?", res);
    respond_err(m);
  }
  free(out);
}

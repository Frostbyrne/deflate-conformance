// Intel ISA-L igzip harness: streaming isal_inflate (crc_flag = ISAL_DEFLATE / ISAL_ZLIB /
// ISAL_GZIP; wrapper parsing + checksum verification done by ISA-L) and isal_deflate
// (levels 0..3; requested level mapped to min(level,3); wrapper via gzip_flag).
#include "igzip_lib.h"
#include "common.h"

static const uint32_t lvl_buf_size[4] = {ISAL_DEF_LVL0_DEFAULT, ISAL_DEF_LVL1_DEFAULT,
                                         ISAL_DEF_LVL2_DEFAULT, ISAL_DEF_LVL3_DEFAULT};

static void do_compress(int fmt, int level, const uint8_t *in, uint32_t n) {
  struct isal_zstream s;
  isal_deflate_init(&s);
  int lvl = level > 3 ? 3 : level;
  s.level = lvl;
  uint8_t *lbuf = NULL;
  if (lvl_buf_size[lvl]) {
    lbuf = malloc(lvl_buf_size[lvl]);
    s.level_buf = lbuf;
    s.level_buf_size = lvl_buf_size[lvl];
  }
  s.gzip_flag = fmt == 0 ? 0 : fmt == 1 ? IGZIP_ZLIB : IGZIP_GZIP;
  s.flush = NO_FLUSH;
  s.end_of_stream = 1;
  s.next_in = (uint8_t *)in;
  s.avail_in = n;
  size_t cap = (size_t)n + n / 8 + 1024, len = 0;
  uint8_t *out = malloc(cap);
  int idle = 0;
  for (;;) {
    uint32_t in_before = s.avail_in; size_t len_before = len;
    s.next_out = out + len;
    s.avail_out = (uint32_t)(cap - len);
    int r = isal_deflate(&s);
    len = cap - s.avail_out;
    if (r != COMP_OK) {
      char msg[64]; snprintf(msg, sizeof msg, "error: isal_deflate %d", r);
      respond_err(msg); free(out); free(lbuf); return;
    }
    if (s.internal_state.state == ZSTATE_END) break;
    if (s.avail_out == 0) { cap *= 2; out = realloc(out, cap); idle = 0; continue; }
    // Output space left but stream not ended: call again (state transitions), but never
    // loop forever if ISA-L stops making progress.
    if (s.avail_in != in_before || len != len_before) idle = 0;
    else if (++idle > 16) {
      respond_err("error: isal_deflate made no progress"); free(out); free(lbuf); return;
    }
  }
  respond(0, out, (uint32_t)len);
  free(out); free(lbuf);
}

static const char *inflate_name(int r) {
  switch (r) {
    case ISAL_END_INPUT: return "ISAL_END_INPUT";
    case ISAL_OUT_OVERFLOW: return "ISAL_OUT_OVERFLOW";
    case ISAL_NEED_DICT: return "ISAL_NEED_DICT";
    case ISAL_INVALID_BLOCK: return "ISAL_INVALID_BLOCK";
    case ISAL_INVALID_SYMBOL: return "ISAL_INVALID_SYMBOL";
    case ISAL_INVALID_LOOKBACK: return "ISAL_INVALID_LOOKBACK";
    case ISAL_INVALID_WRAPPER: return "ISAL_INVALID_WRAPPER";
    case ISAL_UNSUPPORTED_METHOD: return "ISAL_UNSUPPORTED_METHOD";
    case ISAL_INCORRECT_CHECKSUM: return "ISAL_INCORRECT_CHECKSUM";
    default: return "?";
  }
}

static void do_decompress(int fmt, const uint8_t *in, uint32_t n) {
  struct inflate_state st;
  isal_inflate_init(&st);
  st.crc_flag = fmt == 0 ? ISAL_DEFLATE : fmt == 1 ? ISAL_ZLIB : ISAL_GZIP;
  st.next_in = (uint8_t *)in;
  st.avail_in = n;
  size_t cap = 1 << 16, len = 0;
  uint8_t *out = malloc(cap);
  for (;;) {
    if (len == cap) {
      if (cap >= LIMIT) { respond_err("limit"); free(out); return; }
      cap *= 2; out = realloc(out, cap);
    }
    st.next_out = out + len;
    st.avail_out = (uint32_t)(cap - len);
    uint32_t in_before = st.avail_in; size_t len_before = len;
    int r = isal_inflate(&st);
    len = cap - st.avail_out;
    if (r != ISAL_DECOMP_OK) {
      char msg[80]; snprintf(msg, sizeof msg, "error: isal_inflate %d %s", r, inflate_name(r));
      respond_err(msg); free(out); return;
    }
    if (st.block_state == ISAL_BLOCK_FINISH) break;
    if (st.avail_out == 0 || st.avail_in != in_before || len != len_before) continue;
    respond_err("truncated: isal_inflate made no progress before end of stream");
    free(out); return;
  }
  respond(0, out, (uint32_t)len);
  free(out);
}

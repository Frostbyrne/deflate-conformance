/* Shared protocol plumbing for the lodepng/tinf/uzlib harnesses. See ../PROTOCOL.md */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LIMIT (64u << 20)

static int read_full(void *buf, size_t n) { return fread(buf, 1, n, stdin) == n; }
static void respond(uint8_t status, const void *data, uint32_t len) {
  uint8_t hdr[5] = {status, len & 255, (len >> 8) & 255, (len >> 16) & 255, len >> 24};
  fwrite(hdr, 1, 5, stdout);
  if (len) fwrite(data, 1, len, stdout);
  fflush(stdout);
}
static void respond_err(const char *msg) { respond(1, msg, (uint32_t)strlen(msg)); }
static void respond_unsup(void) { respond(2, "unsupported", 11); }

static void do_compress(int fmt, int level, const uint8_t *in, uint32_t n);
static void do_decompress(int fmt, const uint8_t *in, uint32_t n);

int main(void) {
  uint8_t hdr[7];
  while (read_full(hdr, 7)) {
    uint32_t n = hdr[3] | hdr[4] << 8 | hdr[5] << 16 | (uint32_t)hdr[6] << 24;
    uint8_t *buf = malloc(n ? n : 1);
    if (n && !read_full(buf, n)) return 1;
    int op = hdr[0], fmt = hdr[1], level = hdr[2];
    if (fmt > 2 || op > 1) respond_unsup();
    else if (op == 0) do_compress(fmt, level, buf, n);
    else do_decompress(fmt, buf, n);
    free(buf);
  }
  return 0;
}

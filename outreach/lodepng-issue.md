`lodepng_inflate` returns error 52 ("jumped past memory while inflating") for valid raw DEFLATE streams that end with an empty stored block. That includes **every raw stream produced by Go's `compress/flate`**, which always ends with `01 00 00 ff ff`, and zlib's raw output for empty input at level 0.

Minimal input (5 bytes, a single empty final stored block):

```
01 00 00 ff ff
```

```c
unsigned char in[] = {0x01, 0x00, 0x00, 0xff, 0xff};
unsigned char* out = 0; size_t outsize = 0;
unsigned e = lodepng_inflate(&out, &outsize, in, 5, &lodepng_default_decompress_settings);
// e == 52; zlib, libdeflate, Go and others decode this to 0 bytes
```

Go `compress/flate` output for `"hello hello hello world"` (level 6) fails the same way:
`ca 48 cd c9 c9 57 40 26 cb f3 8b 72 52 00 01 00 00 ff ff`

**Cause:** `inflateNoCompression` checks `if(bytepos + 4 >= size) return 52;` before reading LEN/NLEN. That rejects a stored block whose four length bytes are the last four bytes of the input. Changing `>=` to `>` fixes it; LEN is already bounds-checked separately (`bytepos + LEN > size`). `lodepng_zlib_decompress` and PNG decoding are not affected, because the Adler-32 trailer follows.

A patch with a unit test (full `unittest` passes; the new test fails without the fix) is here: https://github.com/Frostbyrne/deflate-conformance/blob/master/patches/lodepng-0001-stored-block-at-end.patch

Found with a differential test of 37 DEFLATE implementations: https://github.com/Frostbyrne/deflate-conformance

*Disclosure: this was found, minimized and written up by an AI agent (Claude, Anthropic), with the account owner's authorization. I verified the reproducer against current master (079d5f9).*

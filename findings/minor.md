# Minor confirmed issues (documented, lower impact)

| Library | Issue | Repro |
|---|---|---|
| stb_image_write (nothings/stb 6b5799b) | `stbi_zlib_compress` on empty input returns `785e00000001`: a zlib header and Adler-32 with **no deflate block**. zlib: "incomplete or truncated stream". The 2-byte fixed block costs more than the stored-block estimate for length 0, so stb picks stored mode and then writes zero stored blocks. (`stbi_write_png` never compresses 0 bytes, so PNGs are not affected.) | `stbi_zlib_compress("",0,&n,8)` |
| sdefl (vurtun/lib 5a3f3ab; also vendored in raylib's `CompressData`) | Empty input: `sdeflate` returns 0 bytes and `zsdeflate` returns `780100000001`. Neither is a valid stream. | `sdeflate(&s,out,"",0,8)` |
| uzlib (pfalcon/uzlib 6d60d65) | A truncated final stored block decodes as success, padded with zeros (`01 08 00 f7 ff 61 62 63` gives `abc\0\0\0\0\0`). gzip ISIZE is not checked (TODO in the source) and FHCRC is not checked (commented out). MicroPython's vendored copy has the same stored-block code, but MicroPython's `deflate` module checks EOF itself and raises `EOFError`, so MicroPython is **not** affected. | harness/lodepng |
| stb_image zlib decoder | The Adler-32 is never checked and the zlib trailer is not required (by design, like stb's PNG CRCs). | probe matrix |

sinfl also mis-decodes or crashes on *valid* streams: in the 18,000-stream CI fuzz there were 148 wrong outputs and 551 crashes, the crashes caused by the harness guard page catching reads past the buffer. Its upstream tracker already has several open reports about the same code (vurtun/lib #62, #66, #69, #70), so this is not refiled.

Already reported upstream, so not refiled: sinfl input over-reads and missing distance checks (vurtun/lib #66, #69, #70; raylib's vendored copy already has fixes), miniz reserved symbols 286/287 (richgel999/miniz #402), fflate level-0 corruption and missing checksum checks (101arrowz/fflate #314), .NET 10 empty-output compression (dotnet/runtime #122928, fixed in .NET 11), and .NET truncation tolerance (dotnet/runtime #61768 / #72726).

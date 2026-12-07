TP=../../third_party
CFLAGS=-O2 -g -I$(TP)/zlib -I$(TP)/zlib-ng/build -I$(TP)/zlib-ng -I$(TP)/libdeflate -I$(TP)/miniz -I.
MINIZ_SRC=$(TP)/miniz/miniz.c $(TP)/miniz/miniz_tdef.c $(TP)/miniz/miniz_tinfl.c
c_harness: c_harness.c
	$(CC) $(CFLAGS) -o $@ c_harness.c $(MINIZ_SRC) $(TP)/zlib/libz.a $(TP)/zlib-ng/build/libz-ng.a $(TP)/libdeflate/build/libdeflate.a

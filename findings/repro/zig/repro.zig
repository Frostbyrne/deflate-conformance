// Zig std.compress.flate does not verify gzip CRC-32/ISIZE or zlib Adler-32/FCHECK.
// zig run repro.zig -- <file> <gzip|zlib>
const std = @import("std");
const flate = std.compress.flate;

pub fn main() !void {
    var gpa: std.heap.DebugAllocator(.{}) = .init;
    const alloc = gpa.allocator();
    const args = try std.process.argsAlloc(alloc);
    const data = try std.fs.cwd().readFileAlloc(alloc, args[1], 1 << 20);
    const container: flate.Container = if (std.mem.eql(u8, args[2], "gzip")) .gzip else .zlib;
    var src: std.Io.Reader = .fixed(data);
    var dec: flate.Decompress = .init(&src, container, &.{});
    var out: std.Io.Writer.Allocating = .init(alloc);
    const n = dec.reader.streamRemaining(&out.writer) catch |e| {
        std.debug.print("{s}: error {s}\n", .{ args[1], @errorName(e) });
        return;
    };
    std.debug.print("{s}: OK, {d} bytes returned (corrupt input accepted)\n", .{ args[1], n });
}

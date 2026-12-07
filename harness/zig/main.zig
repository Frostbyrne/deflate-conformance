// Zig harness: std.compress.flate.Decompress (Zig 0.15.1). Decompress only:
// the 0.15.1 compressor is unfinished (Compress.drain panics "TODO").
// Protocol: see ../PROTOCOL.md
const std = @import("std");
const flate = std.compress.flate;

const LIMIT: usize = 64 << 20;

fn respond(out: *std.Io.Writer, st: u8, payload: []const u8) !void {
    var h: [5]u8 = undefined;
    h[0] = st;
    std.mem.writeInt(u32, h[1..5], @intCast(payload.len), .little);
    try out.writeAll(&h);
    try out.writeAll(payload);
    try out.flush();
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;
    var inbuf: [1 << 16]u8 = undefined;
    var outbuf: [1 << 16]u8 = undefined;
    var stdin_r = std.fs.File.stdin().reader(&inbuf);
    var stdout_w = std.fs.File.stdout().writer(&outbuf);
    const in = &stdin_r.interface;
    const out = &stdout_w.interface;
    const dest = try gpa.alloc(u8, LIMIT + 1);
    var msgbuf: [256]u8 = undefined;

    while (true) {
        var hdr: [7]u8 = undefined;
        in.readSliceAll(&hdr) catch return;
        const n = std.mem.readInt(u32, hdr[3..7], .little);
        const data = try gpa.alloc(u8, n);
        defer gpa.free(data);
        in.readSliceAll(data) catch return;
        if (hdr[0] != 1 or hdr[1] > 2) {
            try respond(out, 2, "unsupported");
            continue;
        }
        const container: flate.Container = switch (hdr[1]) {
            0 => .raw,
            1 => .zlib,
            else => .gzip,
        };
        var src: std.Io.Reader = .fixed(data);
        var dw: std.Io.Writer = .fixed(dest);
        var dec: flate.Decompress = .init(&src, container, &.{});
        if (dec.reader.streamRemaining(&dw)) |len| {
            try respond(out, 0, dest[0..len]);
        } else |e| switch (e) {
            error.WriteFailed => try respond(out, 1, "limit"),
            error.ReadFailed => {
                const inner = dec.err orelse error.Unknown;
                const prefix = if (inner == error.EndOfStream) "truncated" else "error";
                const m = std.fmt.bufPrint(&msgbuf, "{s}: {s}", .{ prefix, @errorName(inner) }) catch "error";
                try respond(out, 1, m);
            },
        }
    }
}

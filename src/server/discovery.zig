//! The BigQuery v2 discovery document, with the URLs that name the API's host pointing at the
//! emulator. bq and other clients built on googleapiclient generate their whole surface from
//! the resources, schemas and parameters in this document, then send every request to rootUrl
//! followed by servicePath.

const std = @import("std");
const http_server = @import("http/server.zig");

/// The document as BigQuery serves it. third_party/googleapis/README.md has the source.
const document = @embedFile("bigquery_v2_discovery.json");

const HostUrl = struct {
    /// The field's name and the opening quote of its value, as the document spells them.
    field: []const u8,
    google: []const u8,
    path: []const u8,
};

/// The top-level fields that carry a host.
const host_urls = [_]HostUrl{
    .{
        .field = "\"baseUrl\": \"",
        .google = "https://bigquery.googleapis.com/bigquery/v2/",
        .path = "/bigquery/v2/",
    },
    .{
        .field = "\"mtlsRootUrl\": \"",
        .google = "https://bigquery.mtls.googleapis.com/",
        .path = "/",
    },
    .{
        .field = "\"rootUrl\": \"",
        .google = "https://bigquery.googleapis.com/",
        .path = "/",
    },
};

const Splice = struct {
    /// Where the Google URL starts in the document.
    start: usize,
    url: *const HostUrl,

    fn precedes(_: void, a: Splice, b: Splice) bool {
        return a.start < b.start;
    }
};

/// Returns the discovery document for a client that reached the emulator at host, a host:port.
/// The bind address is no substitute: a client in another container cannot reach 0.0.0.0.
pub fn handle(arena: std.mem.Allocator, host: []const u8) !http_server.Response {
    var splices: [host_urls.len]Splice = undefined;
    inline for (&host_urls, &splices) |*url, *splice| {
        const field_start = std.mem.indexOf(u8, document, url.field ++ url.google).?;
        splice.* = .{ .start = field_start + url.field.len, .url = url };
    }
    std.mem.sort(Splice, &splices, {}, Splice.precedes);

    var body: std.ArrayList(u8) = .empty;
    try body.ensureTotalCapacity(arena, document.len);
    var copied: usize = 0;
    for (splices) |splice| {
        try body.appendSlice(arena, document[copied..splice.start]);
        try body.print(arena, "http://{s}{s}", .{ host, splice.url.path });
        copied = splice.start + splice.url.google.len;
    }
    try body.appendSlice(arena, document[copied..]);

    return .{ .body = body.items };
}

const testing = std.testing;

test "discovery points the host URLs at the address the client used" {
    var arena_state = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena_state.deinit();
    const arena = arena_state.allocator();

    const res = try handle(arena, "bigquery-emulator:9050");
    try testing.expectEqual(std.http.Status.ok, res.status);

    const doc = (try std.json.parseFromSliceLeaky(std.json.Value, arena, res.body, .{})).object;
    try testing.expectEqualStrings("http://bigquery-emulator:9050/", doc.get("rootUrl").?.string);
    try testing.expectEqualStrings(
        "http://bigquery-emulator:9050/bigquery/v2/",
        doc.get("baseUrl").?.string,
    );
    try testing.expectEqualStrings(
        "http://bigquery-emulator:9050/",
        doc.get("mtlsRootUrl").?.string,
    );
}

test "discovery serves every other field as BigQuery does" {
    var arena_state = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena_state.deinit();
    const arena = arena_state.allocator();

    const res = try handle(arena, "127.0.0.1:9050");
    const doc = (try std.json.parseFromSliceLeaky(std.json.Value, arena, res.body, .{})).object;

    try testing.expectEqualStrings("discovery#restDescription", doc.get("kind").?.string);
    try testing.expectEqualStrings("/bigquery/v2/", doc.get("basePath").?.string);
    try testing.expectEqualStrings("bigquery/v2/", doc.get("servicePath").?.string);
    try testing.expectEqualStrings("batch/bigquery/v2", doc.get("batchPath").?.string);

    // googleapiclient generates one accessor per resource.
    const resources = doc.get("resources").?.object;
    for ([_][]const u8{ "datasets", "jobs", "tables", "tabledata", "routines", "projects" }) |r| {
        try testing.expect(resources.contains(r));
    }
    const query = resources.get("jobs").?.object.get("methods").?.object.get("query").?.object;
    try testing.expectEqualStrings("projects/{+projectId}/queries", query.get("path").?.string);

    try testing.expect(doc.get("schemas").?.object.contains("QueryRequest"));
    try testing.expect(doc.get("parameters").?.object.contains("prettyPrint"));

    // Only the host URLs differ in length from the vendored document.
    const google_len = comptime blk: {
        var n: usize = 0;
        for (host_urls) |url| n += url.google.len;
        break :blk n;
    };
    const emulator_len = 3 * "http://127.0.0.1:9050".len + "/".len * 2 + "/bigquery/v2/".len;
    try testing.expectEqual(document.len - google_len + emulator_len, res.body.len);
}

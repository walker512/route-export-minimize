# Route Export Minimize

Check adjacent straight segments of an invented grid route against private regions. The default export reveals only a coarse bucket of eligible segments, not their order, positions, times, IDs, exclusions, or individual lengths. A distinct local report helps editors see which synthetic edges need review.

仅面向虚构坐标。默认导出只有一个数量区间，不导出轨迹或逐段的遮挡位置。离线复核模式包含受限编号，不可对外分享。

Python 3.9+, standard library only.

```sh
python minimize.py demo.json
python minimize.py demo.json --local-audit
python -m unittest -v
```

The demo begins with two endpoints outside a private rectangle. The straight line between them crosses it, so that edge is ineligible. Checking samples alone would miss it. Two more edges are ineligible because they touch a missing sample; the tool does not bridge that gap. The default export contains only the schema marker and `1-4`. The tests include an independent integer-oriented-edge oracle for 3,000 fixed-seed synthetic cases.

## Input

Provide one UTF-8 JSON object with exactly `points` and `private_rectangles`, a file or `-` for stdin:

- `points` has 2–20,000 rows, each exactly `{at,x,y}`. The local `at` values are strictly increasing integers from 0 to 2^53−1, used only to verify input order. Grid coordinates are signed integers within ±10^9; `null` in either coordinate makes the point unavailable. It is not an origin or a zero value.
- `private_rectangles` has 0–100 synthetic closed rectangles, each exactly `{xmin,ymin,xmax,ymax}` with the same integer coordinate bounds. Reversed bounds are invalid. A zero-width or zero-height rectangle still blocks contact with the resulting line or point.
- The CLI input limit is 2,000,000 bytes. Unknown fields, duplicate keys, nonfinite constants, invalid UTF-8 and numeric strings are rejected. Do not put any real coordinates, routes, media IDs or identifying material in the input.

A segment consists of two adjacent array entries; only their linear interpolation is checked. Exact rational arithmetic detects crossings, contact at one corner or boundary, and stationary samples inside a rectangle. Segments with any missing coordinate are excluded conservatively. An empty rectangle array means no private zones were provided, not that any outside source has been checked.

## Outputs

Default JSON always has this shape:

```json
{"schema":"route-export-minimize/v1","safe_segment_bucket":"1-4"}
```

Eligible edge buckets are `0`, `1-4`, `5-16`, and `17+`. “Safe” in the key name means only eligible under this synthetic test, not safe to travel or cleared for real-world disclosure. There is no per-gap information, input length, or ordered mask in this format.

`--local-audit` instead adds a `LOCAL_ONLY` marker and `blocked_edges`: zero-based indexes where edge `i` joins original points `i` and `i+1`, with a fixed reason `missing_endpoint` or `private_intersection`. Those indexes can reveal gaps and sequence information even without coordinates. Keep the audit in the local editor context; do **not** share it alongside the default export. The marker is a warning, not access control.

CLI exit 0 means a report was produced (even if all edges were excluded), 2 means input failed and no report was emitted. Python entry points are `export(payload)` and `local_audit(payload)` in `minimize.py`.

## Boundaries

This is not a route redactor for actual files, interpolation beyond straight lines, a map, a request to travel, or differential privacy. A coarse bucket still discloses some aggregate information; repeated or correlated disclosures may reveal more. No guarantee against external information or real tracking is made. There is no live connector, image/video modification, or navigation support.

MIT · walker512

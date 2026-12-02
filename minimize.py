"""Summarize eligible synthetic grid segments without exporting route geometry."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys

MAX_BYTES = 2_000_000
MAX_POINTS = 20_000
MAX_RECTANGLES = 100
MAX_COORD = 10**9
MAX_AT = 2**53 - 1
SCHEMA = "route-export-minimize/v1"


def exact(obj, fields, where):
    if not isinstance(obj, dict) or set(obj) != fields:
        raise ValueError(f"{where}: unexpected or missing fields")


def rows(value, lo, hi, where):
    if not isinstance(value, list) or not lo <= len(value) <= hi:
        raise ValueError(f"{where}: expected {lo}..{hi} entries")
    return value


def integer(value, lo, hi, where):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f"{where}: expected a bounded integer")
    return value


def read_grid(payload):
    exact(payload, {"points", "private_rectangles"}, "input")
    points, rectangles = [], []
    last = -1
    for i, row in enumerate(rows(payload["points"], 2, MAX_POINTS, "points")):
        where = f"points[{i}]"
        exact(row, {"at", "x", "y"}, where)
        stamp = integer(row["at"], 0, MAX_AT, where + ".at")
        if stamp <= last:
            raise ValueError(f"{where}.at: not strictly increasing")
        last = stamp
        pos = tuple(None if row[key] is None else integer(row[key], -MAX_COORD, MAX_COORD, where + "." + key)
                    for key in ("x", "y"))
        points.append(None if None in pos else pos)
    for i, rect in enumerate(rows(payload["private_rectangles"], 0, MAX_RECTANGLES, "private_rectangles")):
        where = f"private_rectangles[{i}]"
        exact(rect, {"xmin", "ymin", "xmax", "ymax"}, where)
        bounds = tuple(integer(rect[k], -MAX_COORD, MAX_COORD, where + "." + k)
                       for k in ("xmin", "ymin", "xmax", "ymax"))
        if bounds[0] > bounds[2] or bounds[1] > bounds[3]:
            raise ValueError(f"{where}: reversed rectangle bounds")
        rectangles.append(bounds)
    return points, rectangles


def intersects(a, b, rect):
    """Return intersection of a closed straight segment and a closed rectangle."""
    x1, y1 = a
    x2, y2 = b
    xmin, ymin, xmax, ymax = rect
    if max(x1, x2) < xmin or min(x1, x2) > xmax or max(y1, y2) < ymin or min(y1, y2) > ymax:
        return False
    enter, leave = Fraction(0), Fraction(1)
    for start, end, lo, hi in ((x1, x2, xmin, xmax), (y1, y2, ymin, ymax)):
        delta = end - start
        if delta == 0:
            if not lo <= start <= hi:
                return False
            continue
        left, right = Fraction(lo-start, delta), Fraction(hi-start, delta)
        enter, leave = max(enter, min(left, right)), min(leave, max(left, right))
        if enter > leave:
            return False
    return True


def edge_reasons(payload):
    points, rects = read_grid(payload)
    for first, second in zip(points, points[1:]):
        if first is None or second is None:
            yield "missing_endpoint"
        elif any(intersects(first, second, rectangle) for rectangle in rects):
            yield "private_intersection"
        else:
            yield None


def bucket(count):
    if count == 0:
        return "0"
    if count <= 4:
        return "1-4"
    if count <= 16:
        return "5-16"
    return "17+"


def export(payload):
    """Return only a coarse bucket; edge position and timing are excluded."""
    safe = sum(reason is None for reason in edge_reasons(payload))
    return {"schema": SCHEMA, "safe_segment_bucket": bucket(safe)}


def local_audit(payload):
    """Return private local edge positions as a distinct, never-public format."""
    safe, blocked = 0, []
    for edge, reason in enumerate(edge_reasons(payload)):
        if reason is None:
            safe += 1
        else:
            blocked.append({"edge": edge, "reason": reason})
    return {"visibility": "LOCAL_ONLY", "safe_segment_bucket": bucket(safe), "blocked_edges": blocked}


def unique(pairs):
    obj = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError("JSON: duplicate key")
        obj[key] = val
    return obj


def nonfinite(_value):
    raise ValueError("JSON: invalid constant")


def load(filename):
    if filename == "-":
        data = sys.stdin.buffer.read(MAX_BYTES+1)
    else:
        with Path(filename).open("rb") as stream:
            data = stream.read(MAX_BYTES+1)
    if len(data) > MAX_BYTES:
        raise ValueError("document exceeds byte limit")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique, parse_constant=nonfinite)
    except (ValueError, RecursionError):
        raise ValueError("malformed UTF-8 JSON") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="synthetic input JSON path or - for stdin")
    parser.add_argument("--local-audit", action="store_true", help="include private edge indexes; do not share")
    args = parser.parse_args(argv)
    try:
        data = load(args.input)
        report = local_audit(data) if args.local_audit else export(data)
    except OSError:
        print("route-export-minimize: unable to read input", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"route-export-minimize: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

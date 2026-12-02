from copy import deepcopy
import json
from pathlib import Path
import random
import subprocess
import sys
import unittest

from minimize import MAX_AT, MAX_BYTES, MAX_COORD, SCHEMA, export, intersects, local_audit

HERE = Path(__file__).resolve().parent
DEMO = json.loads((HERE / "demo.json").read_text())
ARGS = [sys.executable,str(HERE/"minimize.py")]


def config(points, rectangles=()):
    return {"points":[{"at":i,"x":x,"y":y} for i,(x,y) in enumerate(points)],
            "private_rectangles":[dict(zip(("xmin","ymin","xmax","ymax"),r)) for r in rectangles]}


def orientation(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def on(a,b,p):
    return orientation(a,b,p) == 0 and all(min(x,y) <= z <= max(x,y) for x,y,z in zip(a,b,p))


def touches(a,b,c,d):
    """Independent oriented-edge intersection oracle for the rational-slab implementation."""
    if any((on(a,b,c),on(a,b,d),on(c,d,a),on(c,d,b))):
        return True
    return orientation(a,b,c)*orientation(a,b,d)<0 and orientation(c,d,a)*orientation(c,d,b)<0


def oracle(a,b,r):
    lo_x,lo_y,hi_x,hi_y = r
    if any(lo_x<=x<=hi_x and lo_y<=y<=hi_y for x,y in (a,b)):
        return True
    corners = [(lo_x,lo_y),(lo_x,hi_y),(hi_x,hi_y),(hi_x,lo_y)]
    return any(touches(a,b,c,d) for c,d in zip(corners,corners[1:]+corners[:1]))


class ExportTest(unittest.TestCase):
    def test_crossing_missed_by_sample_only_baseline(self):
        a,b,r = (-4,0),(4,0),(-1,-1,1,1)
        sample_only = any(r[0]<=x<=r[2] and r[1]<=y<=r[3] for x,y in (a,b))
        self.assertFalse(sample_only)
        self.assertTrue(intersects(a,b,r))
        self.assertEqual(local_audit(DEMO)["blocked_edges"],[
            {"edge":0,"reason":"private_intersection"},{"edge":2,"reason":"missing_endpoint"},
            {"edge":3,"reason":"missing_endpoint"}])

    def test_closed_boundaries_and_degenerate_shapes(self):
        cases = [((0,0),(0,0),(0,0,0,0),True), ((0,1),(4,1),(2,1,3,1),True),
                 ((0,0),(3,3),(3,3,4,4),True), ((0,0),(2,2),(0,2,1,3),False),
                 ((1,3),(1,-3),(1,0,1,0),True), ((-1,3),(-1,-3),(0,0,3,3),False),
                 ((0,1),(0,1),(1,1,2,3),False),
                 ((MAX_COORD,MAX_COORD),(-MAX_COORD,-MAX_COORD),(0,0,0,0),True)]
        for a,b,r,result in cases:
            with self.subTest(a=a,b=b,r=r):
                self.assertEqual(intersects(a,b,r),result)
                self.assertEqual(intersects(b,a,r),result)

    def test_rational_slab_matches_seeded_oriented_edge_oracle(self):
        rng = random.Random(7781)
        for _ in range(3000):
            a,b = [(rng.randint(-10,10),rng.randint(-10,10)) for j in range(2)]
            x1,x2 = sorted(rng.randint(-10,10) for j in range(2))
            y1,y2 = sorted(rng.randint(-10,10) for j in range(2))
            r = x1,y1,x2,y2
            self.assertEqual(intersects(a,b,r),oracle(a,b,r),(a,b,r))

    def test_no_bridging_missing_points_and_partial_coordinates(self):
        obj = config([(0,0),(None,10),(1,1)],[(0,0,0,0)])
        result = local_audit(obj)
        self.assertEqual(export(obj)["safe_segment_bucket"],"0")
        self.assertEqual(result["blocked_edges"],[{"edge":0,"reason":"missing_endpoint"},
                                                 {"edge":1,"reason":"missing_endpoint"}])

    def test_public_shape_and_observational_equivalence(self):
        default = export(DEMO)
        self.assertEqual(default,{"schema":SCHEMA,"safe_segment_bucket":"1-4"})
        # Different blocked position, input lengths, timestamps and coordinates, same release.
        cases = [config([(14,0),(17,0)]), config([(20,1),(30,1),(40,1),(50,1),(60,1)]),
                 config([(14,0),(17,0),(None,None),(18,0),(20,0)])]
        self.assertTrue(all(export(case) == default for case in cases))
        self.assertNotIn("blocked_edges",default)
        self.assertEqual(local_audit(DEMO)["visibility"],"LOCAL_ONLY")

    def test_bucket_boundaries_and_multiple_rectangles(self):
        for n,k in [(1,"1-4"),(4,"1-4"),(5,"5-16"),(16,"5-16"),(17,"17+")]:
            self.assertEqual(export(config([(i,1) for i in range(n+1)]))["safe_segment_bucket"],k)
        self.assertEqual(export(config([(0,0),(8,0)],[(3,-1,4,1),(0,0,0,0)]))["safe_segment_bucket"],"0")

    def test_reject_malformed_or_unsupported_input(self):
        valid = config([(1,1),(2,2)])
        for variant in ("stamp","order","coord","float","bool","reverse","extra","single","rect-float"):
            c = deepcopy(valid)
            if variant == "stamp":
                c["points"][1]["at"] = MAX_AT+1
            elif variant == "order":
                c["points"][1]["at"] = 0
            elif variant == "coord":
                c["points"][1]["x"] = -MAX_COORD-1
            elif variant == "float":
                c["points"][1]["x"] = 0.0
            elif variant == "bool":
                c["points"][1]["x"] = True
            elif variant == "reverse":
                c["private_rectangles"].append({"xmin":2,"xmax":1,"ymin":0,"ymax":0})
            elif variant == "extra":
                c["points"][1]["route_id"] = "SYN-1"
            elif variant == "rect-float":
                c["private_rectangles"].append({"xmin":1.0,"xmax":1,"ymin":0,"ymax":0})
            else:
                c["points"].pop()
            with self.subTest(variant=variant),self.assertRaises(ValueError):
                export(c)

    def test_cli_modes_and_malformed_data_no_report(self):
        result = subprocess.run(ARGS+[str(HERE/"demo.json")],capture_output=True,check=True)
        local = subprocess.run(ARGS+["-","--local-audit"],input=(HERE/"demo.json").read_bytes(),capture_output=True,check=True)
        self.assertEqual(json.loads(result.stdout),export(DEMO))
        self.assertEqual(json.loads(local.stdout),local_audit(DEMO))
        for raw in (b'{"points":[],"points":[]}',b'{"points":NaN}',b"\xff",b"["*20000,b" "*(MAX_BYTES+1),
                    b'{"SYN-DETAIL":]'):
            bad = subprocess.run(ARGS+["-"],input=raw,capture_output=True)
            self.assertEqual(bad.returncode,2)
            self.assertEqual(bad.stdout,b"")
            self.assertNotIn(b"SYN-DETAIL",bad.stderr)


if __name__ == "__main__":
    unittest.main()

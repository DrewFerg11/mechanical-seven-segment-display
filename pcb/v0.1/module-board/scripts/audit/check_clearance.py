"""Independent clearance / shorting audit (exact copper geometry).

Every copper object is modelled exactly (Minkowski core+disk for pads/tracks/
vias; polygon outlines for zone fills).  Checks:

  - cross-net copper spacing: track/track, track/pad, track/via, pad/pad,
    pad/via, via/via, zone vs everything  (limit: project min_clearance 0.15)
  - copper to board edge + mounting-hole circles (limit 0.30)
  - hole-to-hole drill spacing (limit 0.25)
  - track width (>= 0.15), via drill (>= 0.20), annular rings
    (PTH >= 0.18, via >= 0.125)
"""

from __future__ import annotations
import os, sys, math
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_parse as PP
import geomlib as G

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.normpath(os.path.join(HERE, "..", ".."))     # module-board/ (audit lives in scripts/audit)

MIN_CLEARANCE = 0.15
EDGE_CLEARANCE = 0.30
HOLE_TO_HOLE = 0.25
MIN_TRACK_W = 0.15
PTH_RING = 0.18
VIA_RING = 0.125
VIA_DRILL = 0.20
SLACK = 0.012


def build_shapes(b):
    """Exact copper shapes: (core, r, net, layers, bbox, desc, kind)."""
    shapes = []
    for f in b.footprints:
        for p in f.pads:
            core, r = p.core, p.r
            bb = G.rect_corners(p.x, p.y, p.w, p.h, p.rot)
            xs = [c[0] for c in bb]; ys = [c[1] for c in bb]
            shapes.append({"core": core, "r": r, "net": p.net,
                           "layers": set(p.copper_layers),
                           "bbox": (min(xs) - r, min(ys) - r, max(xs) + r, max(ys) + r),
                           "desc": f"{p.ref}.{p.num}", "kind": "pad"})
    for t in b.tracks:
        shapes.append({"core": ("seg", (t.x1, t.y1), (t.x2, t.y2)), "r": t.r,
                       "net": t.net, "layers": {t.layer},
                       "bbox": (min(t.x1, t.x2) - t.r, min(t.y1, t.y2) - t.r,
                                max(t.x1, t.x2) + t.r, max(t.y1, t.y2) + t.r),
                       "desc": f"trk({t.x1:.2f},{t.y1:.2f})-({t.x2:.2f},{t.y2:.2f})",
                       "kind": "track"})
    for v in b.vias:
        shapes.append({"core": ("point", (v.x, v.y)), "r": v.r, "net": v.net,
                       "layers": set(v.layers),
                       "bbox": (v.x - v.r, v.y - v.r, v.x + v.r, v.y + v.r),
                       "desc": f"via({v.x:.2f},{v.y:.2f})", "kind": "via"})
    for z in b.zones:
        for layer, pts in z.polys:
            x0, y0, x1, y1 = G.poly_bbox(pts)
            shapes.append({"core": ("poly", pts), "r": 0.0, "net": z.net,
                           "layers": {layer}, "bbox": (x0, y0, x1, y1),
                           "desc": f"zone {z.name}@{layer}", "kind": "zone"})
    return shapes


def dist_shapes(a, c):
    """Exact copper-copper distance between two shapes (inf if no shared layer)."""
    if not (a["layers"] & c["layers"]):
        return math.inf
    if a["kind"] == "zone" and c["kind"] == "zone":
        pts, pts2 = a["core"][1], c["core"][1]
        for p in pts:
            if G.point_in_poly(p, pts2):
                return 0.0
        for p in pts2:
            if G.point_in_poly(p, pts):
                return 0.0
        d = math.inf
        n, m = len(pts), len(pts2)
        for i in range(n):
            a1, a2 = pts[i], pts[(i + 1) % n]
            for j in range(m):
                d = min(d, G.seg_seg_dist(a1, a2, pts2[j], pts2[(j + 1) % m]))
        return d
    if a["kind"] == "zone" or c["kind"] == "zone":
        z, o = (a, c) if a["kind"] == "zone" else (c, a)
        return G.core_poly_dist(o["core"], z["core"][1]) - o["r"]
    return G.core_dist(a["core"], c["core"]) - a["r"] - c["r"]


def main():
    b = PP.load(os.path.join(MOD, "m7sd-module-v0.1.kicad_pcb"))
    shapes = build_shapes(b)
    problems, near_misses = [], []

    # coarse grid index
    class SGrid:
        def __init__(s, cell=2.0):
            s.cell, s.map = cell, defaultdict(list)

        def add(s, i, bb):
            c = s.cell
            for ix in range(int(bb[0] / c) - 1, int(bb[2] / c) + 2):
                for iy in range(int(bb[1] / c) - 1, int(bb[3] / c) + 2):
                    s.map[(ix, iy)].append(i)

        def near(s, bb):
            seen, out = set(), []
            c = s.cell
            for ix in range(int(bb[0] / c) - 1, int(bb[2] / c) + 2):
                for iy in range(int(bb[1] / c) - 1, int(bb[3] / c) + 2):
                    for i in s.map.get((ix, iy), ()):
                        if i not in seen:
                            seen.add(i)
                            out.append(i)
            return out

    sg = SGrid()
    for i, s in enumerate(shapes):
        sg.add(i, s["bbox"])

    checked = 0
    for i, s in enumerate(shapes):
        if s["net"] is None:
            continue
        for j in sg.near(s["bbox"]):
            if j <= i:
                continue
            o = shapes[j]
            if o["net"] is None or o["net"] == s["net"]:
                continue
            b0, b1 = s["bbox"], o["bbox"]
            if (b0[2] - b1[0] < MIN_CLEARANCE - SLACK or b1[2] - b0[0] < MIN_CLEARANCE - SLACK
                    or b0[3] - b1[1] < MIN_CLEARANCE - SLACK or b1[3] - b0[1] < MIN_CLEARANCE - SLACK):
                continue
            checked += 1
            d = dist_shapes(s, o)
            if d < MIN_CLEARANCE - SLACK:
                problems.append((d, s["desc"], s["net"], o["desc"], o["net"]))
            elif d < 0.5:
                near_misses.append((d, s["desc"], o["desc"]))

    problems.sort(key=lambda x: x[0])
    print(f"cross-net pairs in check window: {checked}")
    if problems:
        print(f"\n!! {len(problems)} CROSS-NET CLEARANCE VIOLATIONS (< {MIN_CLEARANCE}):")
        for d, da, na, db, nb in problems[:50]:
            print(f"   {d:+.4f} mm  {da} ({na})  <->  {db} ({nb})")
    else:
        print("cross-net clearance: PASS")
    near_misses.sort(key=lambda x: x[0])
    if near_misses:
        print(f"\nnearest cross-net pairs (info, <0.5 mm):")
        for d, da, db in near_misses[:15]:
            print(f"   {d:.3f} mm  {da} <-> {db}")

    # ---- track widths ---------------------------------------------------------
    widths = defaultdict(int)
    thin = [t for t in b.tracks if t.w < MIN_TRACK_W - 1e-6]
    for t in b.tracks:
        widths[round(t.w, 3)] += 1
    print(f"\ntrack widths (mm:count): {dict(sorted(widths.items()))}")
    if thin:
        for t in thin:
            problems.append((-1, f"thin track w={t.w}", t.net, "", ""))
        print(f"!! {len(thin)} tracks under {MIN_TRACK_W} mm")

    # ---- holes / rings ---------------------------------------------------------
    holes = []
    for v in b.vias:
        holes.append((v.x, v.y, v.drill, f"via({v.x:.2f},{v.y:.2f})"))
        ring = (v.size - v.drill) / 2
        if ring < VIA_RING - 1e-6:
            problems.append((-1, f"via ring {ring:.3f}", v.net, f"via({v.x:.2f},{v.y:.2f})", ""))
        if v.drill < VIA_DRILL - 1e-6:
            problems.append((-1, f"via drill {v.drill}", v.net, f"via({v.x:.2f},{v.y:.2f})", ""))
    min_pth_ring = math.inf
    for f in b.footprints:
        for p in f.pads:
            if p.drill:
                holes.append((p.x, p.y, p.drill, f"{p.ref}.{p.num}"))
                if p.type == "thru_hole":
                    ring = (max(p.w, p.h) - p.drill) / 2
                    min_pth_ring = min(min_pth_ring, ring)
                    if ring < PTH_RING - 1e-6:
                        problems.append((-1, f"PTH ring {ring:.3f}", p.net, f"{p.ref}.{p.num}", ""))
    hole_viol = []
    for i in range(len(holes)):
        x1, y1, d1, s1 = holes[i]
        for j in range(i + 1, len(holes)):
            x2, y2, d2, s2 = holes[j]
            dd = math.hypot(x1 - x2, y1 - y2) - (d1 + d2) / 2
            if dd < HOLE_TO_HOLE - 1e-6:
                hole_viol.append((dd, s1, s2))
    print(f"\nholes: {len(holes)}; min PTH ring {min_pth_ring:.3f} mm; "
          f"hole-to-hole violations: {len(hole_viol)}")
    for dd, s1, s2 in sorted(hole_viol)[:10]:
        print(f"   {dd:.3f} mm  {s1} <-> {s2}")

    # ---- copper to edge ---------------------------------------------------------
    edge_viol, edge_near = [], []

    def edge_dist(s):
        core, r = s["core"], s["r"]
        if core[0] == "poly":
            pts = core[1]
            best = math.inf
            for (a, c) in b.edge_segments:
                if G.seg_intersects_poly(a, c, pts):
                    return 0.0
                for p in pts:
                    best = min(best, G.seg_point_dist(p, a, c))
            for (ctr, rad) in b.edge_circles:
                best = min(best, max(min(G.dist(ctr, p) for p in pts) - rad, 0.0))
            return best
        # Minkowski core: distance to edge features, minus r
        feats = [("seg", a, c) for (a, c) in b.edge_segments] + \
                [("circle", ctr, rad) for (ctr, rad) in b.edge_circles]
        best = math.inf
        for f in feats:
            if f[0] == "seg":
                fcore = ("seg", f[1], f[2])
            else:
                fcore = ("point", f[1])
            d = G.core_dist(core, fcore) if core[0] != "poly" else math.inf
            if f[0] == "circle":
                d -= f[2]
            best = min(best, max(d, 0.0) if f[0] == "circle" else d)
        return best - r if best != math.inf else math.inf

    for s in shapes:
        bb = s["bbox"]
        near_edge = (bb[0] < 2.0 or bb[1] < 2.0 or bb[2] > 48.0 or bb[3] > 43.0
                     or (bb[0] < 6.0 and (bb[1] < 10.0 or bb[3] > 35.0))
                     or (bb[2] > 44.0 and (bb[1] < 10.0 or bb[3] > 35.0)))
        if not near_edge:
            continue
        d = edge_dist(s)
        if d < EDGE_CLEARANCE - SLACK:
            edge_viol.append((d, s["desc"]))
        elif d < EDGE_CLEARANCE + 0.05:
            edge_near.append((d, s["desc"]))
    print(f"copper-to-edge violations (< {EDGE_CLEARANCE}): {len(edge_viol)}")
    for d, s in sorted(edge_viol)[:10]:
        print(f"   {d:.3f} mm  {s}")
    if edge_near:
        print("closest copper to edge (info):")
        for d, s in sorted(edge_near)[:8]:
            print(f"   {d:.3f} mm  {s}")

    print(f"\n== clearance audit: {len(problems)} clearance/width/ring problems, "
          f"{len(hole_viol)} hole-to-hole, {len(edge_viol)} edge ==")
    return 0 if not (problems or hole_viol or edge_viol) else 1


if __name__ == "__main__":
    sys.exit(main())
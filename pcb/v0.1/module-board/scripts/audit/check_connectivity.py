"""Independent PCB connectivity audit (exact geometry).

Union-find over every copper object; per net, all pads must be one island
via tracks, vias, THT barrels and zone fills.  Shares the exact Minkowski
shape model with check_clearance (no rect approximations anywhere).
"""

from __future__ import annotations
import os, sys, math
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_parse as PP
import geomlib as G
from check_clearance import build_shapes, dist_shapes

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.normpath(os.path.join(HERE, "..", ".."))     # module-board/ (audit lives in scripts/audit)
EPS_TOUCH = 2e-3


def main():
    b = PP.load(os.path.join(MOD, "m7sd-module-v0.1.kicad_pcb"))
    shapes = build_shapes(b)

    parent = list(range(len(shapes)))

    def find(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    def union(a, c):
        ra, rc = find(a), find(c)
        if ra != rc:
            parent[ra] = rc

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

    for i, s in enumerate(shapes):
        if s["net"] is None:
            continue
        for j in sg.near(s["bbox"]):
            if j <= i or shapes[j]["net"] is None or shapes[j]["net"] != s["net"]:
                continue
            if dist_shapes(s, shapes[j]) <= EPS_TOUCH:
                union(i, j)

    net_pads = defaultdict(list)
    for i, s in enumerate(shapes):
        if s["kind"] == "pad":
            net_pads[s["net"]].append(i)

    problems = 0
    print("per-net connectivity (pads per island):")
    for net in sorted(net_pads, key=str):
        pad_ids = net_pads[net]
        if len(pad_ids) < 2:
            continue
        roots = {find(i) for i in pad_ids}
        status = "OK" if len(roots) == 1 else "OPEN"
        if len(roots) > 1:
            problems += 1
            islands = defaultdict(list)
            for i in pad_ids:
                islands[find(i)].append(shapes[i]["desc"])
            detail = "  << " + " | ".join("+".join(v) for v in islands.values())
            print(f"  {str(net):18s} {len(pad_ids):2d} pads, {len(roots)} islands {status}{detail}")
        else:
            print(f"  {str(net):18s} {len(pad_ids):2d} pads, 1 island OK")

    pad_roots = {find(i) for i in range(len(shapes)) if shapes[i]["kind"] == "pad"}
    floating = [s["desc"] for i, s in enumerate(shapes)
                if s["kind"] == "zone" and find(i) not in pad_roots]
    if floating:
        print(f"zone polygons on pad-free islands: {floating}")

    print(f"\n== connectivity: {problems} open nets ==")
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
"""Quick placement sanity check on the saved board (faster than a full DRC):
courtyard overlaps (polygon test), courtyards inside the rail keep-out or M2 hole keep-outs.

    "C:/Program Files/KiCad/10.0/bin/python.exe" check_place.py
"""
import math, os, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
b = pcbnew.LoadBoard(os.path.join(os.path.dirname(HERE), "m7sd-module-v0.1.kicad_pcb"))
sys.path.insert(0, HERE)
from geom import W, H, HOLES
RAIL = 3.0
RAIL_EXEMPT = {"J1", "J2"}          # connector courtyards may kiss the rail line


def mm(v):
    return pcbnew.ToMM(v)


fps = {f.GetReference(): f for f in b.GetFootprints()}
cy = {}
for r, f in fps.items():
    layer = pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd
    poly = f.GetCourtyard(layer)
    if poly.OutlineCount():
        cy[r] = (poly, "B" if f.IsFlipped() else "F")

bad = 0
refs = sorted(cy)
for i, a in enumerate(refs):
    pa, sa = cy[a]
    for bref in refs[i + 1:]:
        pb, sb = cy[bref]
        if sa != sb:
            continue
        inter = pcbnew.SHAPE_POLY_SET(pa)
        inter.BooleanIntersection(pb)
        if inter.OutlineCount() and inter.Area() > pcbnew.FromMM(0.01) * pcbnew.FromMM(0.01):
            print(f"OVERLAP {a} x {bref}  area {inter.Area() / 1e12:.3f} mm2")
            bad += 1
for r, (p, s) in cy.items():
    bb = p.BBox()
    x0, y0, x1, y1 = mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())
    if r not in RAIL_EXEMPT and (x0 < RAIL - 0.01 or x1 > W - RAIL + 0.01):
        print(f"RAIL     {r} x[{x0:.2f},{x1:.2f}]"); bad += 1
    if x0 < -0.01 or y0 < -0.01 or x1 > W + 0.01 or y1 > H + 0.01:
        print(f"EDGE     {r} courtyard beyond outline [{x0:.2f},{y0:.2f},{x1:.2f},{y1:.2f}]")
    for hx, hy in HOLES:
        # nearest point of bbox to hole centre
        nx, ny = min(max(hx, x0), x1), min(max(hy, y0), y1)
        d = math.hypot(nx - hx, ny - hy)
        if d < 2.2 - 0.01:
            print(f"HOLE     {r} {d:.2f} mm from hole ({hx},{hy})"); bad += 1
print(f"{bad} placement problems")

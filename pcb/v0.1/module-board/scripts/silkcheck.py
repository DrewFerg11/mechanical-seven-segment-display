"""Silkscreen legibility check, stricter than KiCad's DRC (which only flags silk over pad openings).

    "C:/Program Files/KiCad/10.0/bin/python.exe" silkcheck.py

For every silk text (board texts and visible footprint references) on either side, reports:
  pad      -- the text is within PAD_GAP of a pad on that side (THT pads count on both sides)
  body     -- the text overlaps the courtyard of a fitted part on that side (DNP parts and test pads excluded)
  outline  -- the text crosses a footprint's silk outline on that side
  text     -- the text overlaps another silk text on that side
  edge     -- the text is within EDGE_GAP of the board edge
  via      -- the text prints over a via (vias are tented, but the silk comes out rough)
Exit code 1 if anything is reported.
"""
import os, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "m7sd-module-v0.1.kicad_pcb")
PAD_GAP, TEXT_GAP, EDGE_GAP = 0.15, 0.1, 0.3
T = pcbnew.ToMM
b = pcbnew.LoadBoard(PCB)


def box(bb, grow=0.0):
    return (T(bb.GetLeft()) - grow, T(bb.GetTop()) - grow, T(bb.GetRight()) + grow, T(bb.GetBottom()) + grow)


def ink(t):
    """Box of the text's actual strokes (GetBoundingBox includes line spacing)."""
    bb = t.GetEffectiveTextShape().BBox()
    return (T(bb.GetLeft()), T(bb.GetTop()), T(bb.GetRight()), T(bb.GetBottom()))


def hit(a, c):
    return a[0] < c[2] and c[0] < a[2] and a[1] < c[3] and c[1] < a[3]


def seg_hits_box(p, q, r):
    # Liang-Barsky clip of segment p-q against rectangle r
    x0, y0, x1, y1 = r
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for pp, qq in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if pp == 0:
            if qq < 0:
                return False
        else:
            t = qq / pp
            if pp < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
    return t0 <= t1


SIDES = {"top": (pcbnew.F_SilkS, pcbnew.F_Cu, pcbnew.F_CrtYd), "bottom": (pcbnew.B_SilkS, pcbnew.B_Cu, pcbnew.B_CrtYd)}
edge = box(b.GetBoardEdgesBoundingBox())
problems = []
for side, (silk, cu, crt) in SIDES.items():
    texts = []                                           # (label, owner ref or None, box)
    for d in b.GetDrawings():
        if d.GetClass() == "PCB_TEXT" and d.GetLayer() == silk:
            texts.append((repr(d.GetText()), None, ink(d)))
    for fp in b.GetFootprints():
        ref = fp.Reference()
        if ref.IsVisible() and ref.GetLayer() == silk:
            texts.append(("ref " + fp.GetReference(), fp.GetReference(), ink(ref)))
    pads, bodies, lines = [], [], []
    for fp in b.GetFootprints():
        r = fp.GetReference()
        for p in fp.Pads():
            if p.IsOnLayer(cu):
                pads.append((f"{r}.{p.GetNumber()}", r, box(p.GetBoundingBox())))
        cy = fp.GetCourtyard(crt)
        # test pads are bare copper; DNP parts (J_PSU/J_ESP, fitted only on the head board) have no body
        if cy.OutlineCount() and not r.startswith("TP") and not fp.IsDNP():
            bb = cy.BBox()
            bodies.append((r, (T(bb.GetLeft()), T(bb.GetTop()), T(bb.GetRight()), T(bb.GetBottom()))))
        for g in fp.GraphicalItems():
            if g.GetLayer() != silk or g.GetClass() == "PCB_TEXT":
                continue
            if g.GetClass() in ("PCB_SHAPE",) and g.GetShape() == pcbnew.SHAPE_T_RECT:
                s, e = g.GetStart(), g.GetEnd()
                xs, ys, xe, ye = T(s.x), T(s.y), T(e.x), T(e.y)
                for pq in (((xs, ys), (xe, ys)), ((xe, ys), (xe, ye)), ((xe, ye), (xs, ye)), ((xs, ye), (xs, ys))):
                    lines.append((r, pq))
            elif g.GetClass() == "PCB_SHAPE" and g.GetShape() == pcbnew.SHAPE_T_SEGMENT:
                s, e = g.GetStart(), g.GetEnd()
                lines.append((r, ((T(s.x), T(s.y)), (T(e.x), T(e.y)))))
            else:                                        # polygons/arcs/circles: use their box
                bb = box(g.GetBoundingBox())
                for pq in (((bb[0], bb[1]), (bb[2], bb[1])), ((bb[2], bb[1]), (bb[2], bb[3])),
                           ((bb[2], bb[3]), (bb[0], bb[3])), ((bb[0], bb[3]), (bb[0], bb[1]))):
                    lines.append((r, pq))
    vias = [box(v.GetBoundingBox()) for v in b.GetTracks() if v.GetClass() == "PCB_VIA"]
    for i, (lab, owner, tb) in enumerate(texts):
        for vb in vias:                                  # tented, but silk prints rough over the bump
            if hit(tb, vb):
                problems.append(f"{side:6} via      {lab} over via at ({(vb[0]+vb[2])/2:.2f}, {(vb[1]+vb[3])/2:.2f})")
        for name, r, pb in pads:
            if hit(tb, (pb[0] - PAD_GAP, pb[1] - PAD_GAP, pb[2] + PAD_GAP, pb[3] + PAD_GAP)):
                problems.append(f"{side:6} pad      {lab} on {name}")
        for r, cb in bodies:
            if r != owner and hit(tb, cb):
                problems.append(f"{side:6} body     {lab} over {r}")
        for r, (p, q) in lines:
            if r != owner and seg_hits_box(p, q, tb):
                problems.append(f"{side:6} outline  {lab} crosses {r} outline")
        for lab2, _, tb2 in texts[i + 1:]:
            if hit((tb[0] - TEXT_GAP, tb[1] - TEXT_GAP, tb[2] + TEXT_GAP, tb[3] + TEXT_GAP), tb2):
                problems.append(f"{side:6} text     {lab} / {lab2}")
        if tb[0] < edge[0] + EDGE_GAP or tb[1] < edge[1] + EDGE_GAP or tb[2] > edge[2] - EDGE_GAP or tb[3] > edge[3] - EDGE_GAP:
            problems.append(f"{side:6} edge     {lab}")

for p in sorted(set(problems)):
    print(p)
print(f"{len(set(problems))} silk problems")
sys.exit(1 if problems else 0)

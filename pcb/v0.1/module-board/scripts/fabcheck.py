"""Check the fabrication outputs against JLCPCB's published 2-layer limits.

    "C:/Program Files/KiCad/10.0/bin/python.exe" fabcheck.py

Reads the actual drill file and silkscreen Gerbers in fab/gerbers (what JLC receives) plus the board
for pad/ring geometry.  Limits: https://jlcpcb.com/capabilities/pcb-capabilities (fetched 2026-09-30).
Prints FAIL for a hard limit, WARN for a recommendation, and exits 1 on any FAIL.
"""
import glob, math, os, re, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)          # module-board/: KiCad project + fab/ (scripts live in scripts/)
GERB = os.path.join(PROJ, "fab", "gerbers")
PCB = os.path.join(PROJ, "m7sd-module-v0.1.kicad_pcb")

JLC = {                                   # mm, JLC 1-2 layer, 1 oz
    "min_drill": 0.15, "min_npth": 0.50,
    "via_hole_to_hole": 0.20, "pad_hole_to_hole": 0.45,
    "pth_ring_min": 0.18, "pth_ring_rec": 0.25,
    "via_ring_min": 0.05,                 # 0.15 hole / 0.25 dia
    "min_track": 0.10, "min_space": 0.10,
    "copper_to_edge": 0.20,
    "smd_pad_gap": 0.15, "mask_bridge": 0.10,
    "silk_line": 0.15, "silk_text_h": 1.00, "silk_to_pad": 0.15,
}
T = pcbnew.ToMM
fails, warns = [], []


def fail(s): fails.append(s)
def warn(s): warns.append(s)


# ------------------------------------------------------------------ drill file
drl = glob.glob(os.path.join(GERB, "*.drl"))[0]
tools, holes, plated, cur, nxt = {}, [], {}, None, None
for line in open(drl, encoding="utf-8"):
    line = line.strip()
    if line.startswith("; #@! TA.AperFunction"):
        nxt = "NonPlated" not in line
    m = re.match(r"^T(\d+)C([\d.]+)", line)
    if m:
        tools[m.group(1)] = float(m.group(2)); plated[m.group(1)] = nxt
        continue
    m = re.match(r"^T(\d+)$", line)
    if m:
        cur = m.group(1); continue
    m = re.match(r"^X([-\d.]+)Y([-\d.]+)", line)
    if m and cur:
        holes.append((float(m.group(1)), -float(m.group(2)), tools[cur], plated[cur]))
    m = re.match(r"^G85", line)
print(f"drill: {len(holes)} holes, tools " + ", ".join(f"{d:.2f}{'' if plated[k] else ' NPTH'}" for k, d in sorted(tools.items(), key=lambda kv: kv[1])))
if min(d for _, _, d, _ in holes) < JLC["min_drill"]:
    fail("drill below 0.15 mm")
for _, _, d, p in holes:
    if not p and d < JLC["min_npth"]:
        fail(f"NPTH {d} mm below 0.50")

b = pcbnew.LoadBoard(PCB)
via_xy = {(round(T(v.GetPosition().x), 3), round(T(v.GetPosition().y), 3)) for v in b.GetTracks() if v.GetClass() == "PCB_VIA"}
worst = (9e9, None)
for i in range(len(holes)):
    x1, y1, d1, _ = holes[i]
    for j in range(i + 1, len(holes)):
        x2, y2, d2, _ = holes[j]
        gap = math.hypot(x1 - x2, y1 - y2) - d1 / 2 - d2 / 2
        both_vias = (round(x1, 3), round(y1, 3)) in via_xy and (round(x2, 3), round(y2, 3)) in via_xy
        need = JLC["via_hole_to_hole"] if both_vias else JLC["pad_hole_to_hole"]
        if gap < need:
            fail(f"hole-to-hole {gap:.3f} mm < {need} at ({x1:.2f},{y1:.2f})/({x2:.2f},{y2:.2f})")
        worst = min(worst, (gap, (x1, y1, x2, y2)))
print(f"closest holes: {worst[0]:.3f} mm edge-to-edge")

# ------------------------------------------------------------------ rings
min_pth, min_via = 9e9, 9e9
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            s, dr = p.GetSize(pcbnew.F_Cu), p.GetDrillSize()
            ring = (min(T(s.x), T(s.y)) - max(T(dr.x), T(dr.y))) / 2
            min_pth = min(min_pth, ring)
            if ring < JLC["pth_ring_min"]:
                fail(f"PTH ring {ring:.3f} on {fp.GetReference()}.{p.GetNumber()}")
            elif ring < JLC["pth_ring_rec"]:
                warn(f"PTH ring {ring:.3f} mm on {fp.GetReference()}.{p.GetNumber()} (JLC recommends 0.25)")
for v in b.GetTracks():
    if v.GetClass() == "PCB_VIA":
        ring = (T(v.GetWidth(pcbnew.F_Cu)) - T(v.GetDrillValue())) / 2
        min_via = min(min_via, ring)
        if ring < JLC["via_ring_min"]:
            fail(f"via ring {ring:.3f}")
print(f"min PTH annular ring {min_pth:.3f} mm, min via ring {min_via:.3f} mm")

# ------------------------------------------------------------------ copper
tw = min(T(t.GetWidth()) for t in b.GetTracks() if t.GetClass() == "PCB_TRACK")
print(f"min track width {tw:.3f} mm")
if tw < JLC["min_track"]:
    fail("track below 0.10 mm")
ds = b.GetDesignSettings()
print(f"board rules: min clearance {T(ds.m_MinClearance):.3f}, copper-to-edge {T(ds.m_CopperEdgeClearance):.3f}")
if T(ds.m_CopperEdgeClearance) < JLC["copper_to_edge"]:
    fail("copper-to-edge rule below 0.20")

# SMD pad-to-pad (different nets) on each side -- bounding boxes, so conservative for rotated pads
smd_min = (9e9, "")
for side in (pcbnew.F_Cu, pcbnew.B_Cu):
    pads = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.IsOnLayer(side) and p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD,):
                bb = p.GetBoundingBox()
                pads.append((f"{fp.GetReference()}.{p.GetNumber()}", p.GetNetCode(),
                             (T(bb.GetLeft()), T(bb.GetTop()), T(bb.GetRight()), T(bb.GetBottom()))))
    for i in range(len(pads)):
        for j in range(i + 1, len(pads)):
            (n1, c1, a), (n2, c2, c) = pads[i], pads[j]
            if c1 == c2 and c1 != 0:
                continue
            dx = max(c[0] - a[2], a[0] - c[2], 0); dy = max(c[1] - a[3], a[1] - c[3], 0)
            g = math.hypot(dx, dy)
            if g < smd_min[0]:
                smd_min = (g, f"{n1}/{n2}")
print(f"closest SMD pads (different nets): {smd_min[0]:.3f} mm ({smd_min[1]})  -- also the mask bridge (mask expansion 0)")
if smd_min[0] < JLC["smd_pad_gap"]:
    fail(f"SMD pad gap {smd_min[0]:.3f} < 0.15 ({smd_min[1]})")
if smd_min[0] < JLC["mask_bridge"]:
    fail("solder-mask bridge below 0.10")

# ------------------------------------------------------------------ silkscreen (Gerbers)
for g in glob.glob(os.path.join(GERB, "*Silkscreen*")):
    ap, used, cur = {}, {}, None
    for line in open(g, encoding="utf-8"):
        m = re.match(r"%ADD(\d+)C,([\d.]+)\*%", line)
        if m:
            ap[m.group(1)] = float(m.group(2)); continue
        m = re.match(r"^D(\d+)\*$", line.strip())
        if m:
            cur = m.group(1); continue
        if line.strip().endswith("D01*") and cur in ap:
            used[ap[cur]] = used.get(ap[cur], 0) + 1
    thin = {w: n for w, n in used.items() if w < JLC["silk_line"] - 1e-6}
    print(f"{os.path.basename(g)}: stroke widths " + ", ".join(f"{w:.2f} mm x{n}" for w, n in sorted(used.items())))
    if thin:
        warn(f"{os.path.basename(g)}: {sum(thin.values())} strokes thinner than 0.15 mm ({', '.join(f'{w:.2f}' for w in thin)}) -- KiCad library outlines")
heights = []
for d in b.GetDrawings():
    if d.GetClass() == "PCB_TEXT" and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
        heights.append((T(d.GetTextHeight()), T(d.GetTextThickness()), d.GetText()))
for fp in b.GetFootprints():
    r = fp.Reference()
    if r.IsVisible() and r.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
        heights.append((T(r.GetTextHeight()), T(r.GetTextThickness()), "ref " + fp.GetReference()))
small = [h for h in heights if h[0] < JLC["silk_text_h"] - 1e-6]
print(f"silk texts: {len(heights)}, heights {min(h[0] for h in heights):.2f}-{max(h[0] for h in heights):.2f} mm, "
      f"strokes {min(h[1] for h in heights):.2f}-{max(h[1] for h in heights):.2f} mm")
if small:
    warn(f"{len(small)} of {len(heights)} silk texts are below JLC's 1.0 mm recommended height (smallest {min(small)[0]:.2f} mm)")
for h, w, s in heights:
    if w < JLC["silk_line"] - 1e-6:
        warn(f"text {s!r} stroke {w:.2f} mm < 0.15")

# ------------------------------------------------------------------ design intent: U4 thermal pad
# DESIGN-4 s6.2: 6 x 0.3 mm GND vias in the SY8205's exposed pad (thermal + ground path).  A
# stale keep-window in stitch.py once deleted them silently; this catches that.
ep = [p for p in b.FindFootprintByReference("U4").Pads() if p.GetNumber() == "9"][0]
n_ep = sum(1 for v in b.GetTracks() if v.GetClass() == "PCB_VIA" and v.GetNetname() == "GND"
           and ep.HitTest(v.GetPosition()))
print(f"U4 exposed-pad vias: {n_ep}")
if n_ep < 6:
    fail(f"U4 exposed pad has {n_ep} GND vias, DESIGN-4 s6.2 requires 6")

print()
for s in warns:
    print("WARN ", s)
for s in fails:
    print("FAIL ", s)
print(f"{len(fails)} fail, {len(warns)} warn")
sys.exit(1 if fails else 0)

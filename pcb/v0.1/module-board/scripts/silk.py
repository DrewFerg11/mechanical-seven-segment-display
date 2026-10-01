"""Silkscreen pass on the routed board: reference tidy-up and connector/pin labels.

    "C:/Program Files/KiCad/10.0/bin/python.exe" silk.py

Top silk: IC references, IN/OUT, PSU polarity, TERM, SERVO and the board name.
Check the result with silkcheck.py (stricter than DRC).
Bottom silk (free of parts): every connector's pin names, test-point names, board name and
the two standing warnings from DESIGN-3 s2.  Small-passive references live on F.Fab (the
assembly drawing), so the top silk stays legible at this density.
"""
import os, sys
import pcbnew
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geom import Y

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(os.path.dirname(HERE), "m7sd-module-v0.1.kicad_pcb")
b = pcbnew.LoadBoard(PCB)


def mm(v):
    return pcbnew.FromMM(v)


KEEP_ON_SILK = {"U1", "U2"}   # the rest: F.Fab (assembly drawing) + the labels below
REF_AT = {"U2": (29.9, 23.75)}   # absolute; the footprint default sits on R9

# run once, on the routed + stitched board (removing texts in-process segfaults pcbnew)
if any(d.GetClass() == "PCB_TEXT" and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) for d in b.GetDrawings()):
    raise SystemExit("silk.py already applied -- re-run the pipeline from stitch.py")

MOVES = {}                              # TP5 now placed at 37.5 in placement.py
for fp in b.GetFootprints():
    if fp.GetReference() in MOVES:
        fp.SetPosition(pcbnew.VECTOR2I(mm(MOVES[fp.GetReference()][0]), mm(MOVES[fp.GetReference()][1])))

for fp in b.GetFootprints():
    ref = fp.Reference()
    ref.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
    ref.SetTextThickness(mm(0.15))       # JLC minimum legend stroke
    r = fp.GetReference()
    if r.startswith("TP"):
        ref.SetVisible(False)            # labelled by name below
    elif r not in KEEP_ON_SILK:
        ref.SetLayer(pcbnew.B_Fab if fp.IsFlipped() else pcbnew.F_Fab)
    if r in REF_AT:
        ref.SetPosition(pcbnew.VECTOR2I(mm(REF_AT[r][0]), mm(REF_AT[r][1])))


def text(s, x, y, bottom=False, size=0.8, just="c", angle=0, abs_=False):
    y = y if abs_ else Y(y)                  # 40 mm frame -> 45 mm board (geom.py)
    size = max(size, 0.8)                    # JLC-safe minimum; matches the DRC text rule
    t = pcbnew.PCB_TEXT(b)
    t.SetText(s)
    t.SetLayer(pcbnew.B_SilkS if bottom else pcbnew.F_SilkS)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(0.15))
    t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    t.SetTextAngleDegrees(angle)
    t.SetHorizJustify({"l": pcbnew.GR_TEXT_H_ALIGN_LEFT, "r": pcbnew.GR_TEXT_H_ALIGN_RIGHT,
                       "c": pcbnew.GR_TEXT_H_ALIGN_CENTER}[just])
    if bottom:
        t.SetMirrored(True)
    b.Add(t)


# ---------------------------------------------------------------- top
text("IN", 5.1, 28.9, size=0.9)
text("OUT", 45.65, 28.9, size=0.9)
text("+12V", 8.3, 28.9, size=0.8)
text("GND", 13.3, 28.9, size=0.8)
text("TERM", 35.5, 11.05, size=0.7)
text("SERVO", 42.4, 5.45, size=0.8)
# board name, in the empty strip under J_ENC (absolute coordinates)
text("7SegmentDisplay-v0.1", 11.0, 8.2, size=1.0, abs_=True)
text("by DrewFerg", 11.0, 10.4, size=0.8, abs_=True)

# ---------------------------------------------------------------- bottom (mirrored; reads from below)
PIN_Y = [25.42, 21.46, 17.5, 13.54, 9.58]
for y, s in zip(PIN_Y, ["12V", "GND", "A", "B", "ENUM"]):
    text(s, 9.3, y, True, 0.8, "r")           # beside J1 pads (mirrored: right-justified reads left)
    text(s, 43.25, y, True, 0.8, "r")         # outer side of J2 (toward the edge): leaves the inner side for the TPs
text("CHAIN IN", 7.35, 12.2, True, 0.8, abs_=True)      # clear of pin 5 (y 14.58)
text("CHAIN OUT", 41.56, 12.2, True, 0.8, abs_=True)

text("+12V", 8.3, 37.3, True, 0.8)
text("GND", 13.3, 37.3, True, 0.8)
text("PSU 12V IN (head board)", 10.8, 37.4, True, 0.7, abs_=True)   # J_PSU title, centred above its two pins

for y, s in zip([19.46, 16.92, 14.38, 11.84, 9.3], ["5V", "G", "A", "B", "EN"]):
    text(s, 16.8 if s == "B" else 16.0, y, True, 0.7, "r")   # right of J_ESP pads; B clears a via
text("ESP", 14.5, 12.2, True, 0.8, abs_=True)                      # J_ESP title, above its pins (like CHAIN IN/OUT)

for x, s in zip([30.1, 32.64, 35.18], ["G", "+", "S"]):
    text(s, x, 7.4, True, 0.7, abs_=True)              # below J_SERVO's pads
text("SERVO", 28.9, 5.6, True, 0.8, "l")
text("DEBUG", 28.9, 1.95, True, 0.8, "l", abs_=True)      # J_DBG title, beside pin 1 (SWDIO)

for x, s in zip([18.6, 16.1, 13.6, 11.1, 8.6], ["3V3", "G", "SDA", "SCL", "DIR"]):
    text(s, x, 6.1, True, 0.6)
text("ENCODER", 13.6, 2.35, True, 0.8)

for x, s in zip([30.1, 32.64, 35.18, 37.72, 40.26, 42.8], ["DIO", "CLK", "RST", "TX", "RX", "G"]):
    text(s, x, 3.75, True, 0.55, abs_=True)            # between J_DBG's and J_SERVO's pads

for fp in b.GetFootprints():
    r = fp.GetReference()
    if r.startswith("TP"):
        net = [p.GetNetname() for p in fp.Pads()][0].lstrip("/").replace("+12V_LOCAL", "12VL") \
            .replace("RS485_", "485").replace("SERVO_", "").replace("+", "")
        p = fp.GetPosition()
        dx, dy = {"TP4": (-4.03, 0.0), "TP5": (0.0, -1.75), "TP6": (-3.8, 0.0), "TP1": (1.25, 1.9),
                  "TP2": (0.0, 1.7)}.get(r, (0.0, 1.9))
        text("TP " + net, pcbnew.ToMM(p.x) + dx, pcbnew.ToMM(p.y) + dy, True, 0.8, abs_=True)

text("TERM JUMPER:", 34.1, 19.2, True, 0.8, "l", abs_=True)        # JP_TERM note: starts right beside JP1's pins
text("LAST MODULE ONLY", 34.1, 20.4, True, 0.8, "l", abs_=True)    # (mirrored "l" = text runs away from JP1)
text("7SegmentDisplay-v0.1", 36.0, 40.0, True, 1.0, abs_=True)   # clear of U4 EP vias (y 39)
text("by DrewFerg", 36.0, 41.6, True, 0.8, abs_=True)
text("2026-09", 36.0, 43.0, True, 0.7, abs_=True)            # centred under the name
text("R1/R2: fit if no I2C pull-ups", 13.6, 7.45, True, 0.8, abs_=True)   # centred under the ENCODER pin labels;
# R1/R2 are its I2C pull-ups (DNP; fit only if the breakout has none, T5)

# Stitching-grid GND vias (the unlocked ones; pad fan-out vias are locked) that sit under a
# label are dropped: tented vias still print rough silk.  The grid is redundant, so the pours
# stay stitched; the zones are refilled afterwards.
T = pcbnew.ToMM
inks = []
for d in b.GetDrawings():
    if d.GetClass() == "PCB_TEXT" and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
        bb = d.GetEffectiveTextShape().BBox()
        inks.append((T(bb.GetLeft()), T(bb.GetTop()), T(bb.GetRight()), T(bb.GetBottom())))
for fp in b.GetFootprints():
    ref = fp.Reference()
    if ref.IsVisible() and ref.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
        bb = ref.GetEffectiveTextShape().BBox()
        inks.append((T(bb.GetLeft()), T(bb.GetTop()), T(bb.GetRight()), T(bb.GetBottom())))
dropped = []
for v in list(b.GetTracks()):
    if v.GetClass() != "PCB_VIA" or v.IsLocked() or v.GetNetname() != "GND":
        continue
    bb = v.GetBoundingBox()
    vb = (T(bb.GetLeft()), T(bb.GetTop()), T(bb.GetRight()), T(bb.GetBottom()))
    if any(vb[0] < k[2] and k[0] < vb[2] and vb[1] < k[3] and k[1] < vb[3] for k in inks):
        dropped.append(v)
for v in dropped:
    b.Remove(v)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
print(f"dropped {len(dropped)} stitching vias under silk")

pcbnew.SaveBoard(PCB, b)
print("silk done")

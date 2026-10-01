"""Hand-routed completions applied on top of the autorouted board (after autoroute.py,
before stitch.py).  Freerouting varies run to run; these close whatever it left open on the
run that was kept (see DESIGN-4 s12.6).  Each fix is checked by DRC afterwards.

    "C:/Program Files/KiCad/10.0/bin/python.exe" fixups.py
"""
import os
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)          # module-board/: KiCad project + fab/ (scripts live in scripts/)
PCB = os.path.join(PROJ, "m7sd-module-v0.1.kicad_pcb")
b = pcbnew.LoadBoard(PCB)
F, B = pcbnew.F_Cu, pcbnew.B_Cu


def mm(v):
    return pcbnew.FromMM(v)


def trk(net, pts, w, layer=F):
    n = b.FindNet(net)
    assert n, net
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(mm(x0), mm(y0))); t.SetEnd(pcbnew.VECTOR2I(mm(x1), mm(y1)))
        t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(n); t.SetLocked(True)
        b.Add(t)


def via(net, x, y, d=0.6, drill=0.3):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y))); v.SetWidth(mm(d)); v.SetDrill(mm(drill))
    v.SetNet(b.FindNet(net)); v.SetLocked(True)
    b.Add(v)


# Chain GND pins carry the pass-through return (up to ~7 A on the first hop): connect them
# solid to both GND pours instead of through 0.5 mm thermal spokes.
for fp in b.GetFootprints():
    for p in fp.Pads():
        if (fp.GetReference(), p.GetNumber()) in (("J1", "2"), ("J2", "2"), ("J3", "2")):
            p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

# DNP parts: the DNP flag keeps them off the BOM/CPL; the "exclude from BOM" attribute must
# match the schematic symbol (in_bom yes), or DRC's schematic-parity check flags them.
for fp in b.GetFootprints():
    if fp.GetReference() in ("J3", "J4", "R1", "R2"):
        fp.SetExcludedFromBOM(False)

# Duplicate/dangling stubs are removed explicitly in fixups_data.py (DRC-identified).

FIXES = os.path.join(HERE, "fixups_data.py")
if os.path.exists(FIXES):
    exec(open(FIXES, encoding="utf-8").read())

pcbnew.SaveBoard(PCB, b)
print("fixups applied")

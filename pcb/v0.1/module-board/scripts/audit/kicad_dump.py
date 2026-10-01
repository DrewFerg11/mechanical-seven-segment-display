"""Run under KiCad's bundled python. Dumps every footprint/pad exactly as
KiCad interprets the file: reference, position, orientation, pad size/shape.
Used to cross-validate the audit parser's rotation model."""

import os, sys, pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
b = pcbnew.LoadBoard(os.path.normpath(os.path.join(HERE, "..", "..", "m7sd-module-v0.1.kicad_pcb")))
print("KiCad", pcbnew.GetBuildVersion())

def mm(v):
    return pcbnew.ToMM(v)

out = []
for f in b.GetFootprints():
    ref = f.GetReference()
    pos = f.GetPosition()
    orient = f.GetOrientation().AsTenthsOfADegree() / 10.0
    layer = "B" if f.IsFlipped() else "F"
    out.append(f"FP {ref} {layer} pos=({mm(pos.x):.4f},{mm(pos.y):.4f}) rot={orient}")
    for p in f.Pads():
        pp = p.GetPosition()
        sz = p.GetSize()
        orp = p.GetOrientation().AsTenthsOfADegree() / 10.0
        cu = []
        if p.IsOnLayer(pcbnew.F_Cu): cu.append("F.Cu")
        if p.IsOnLayer(pcbnew.B_Cu): cu.append("B.Cu")
        out.append(f"  PAD {p.GetNumber()} pos=({mm(pp.x):.4f},{mm(pp.y):.4f}) "
                    f"size=({mm(sz.x):.4f}x{mm(sz.y):.4f}) rot={orp} "
                    f"shape={p.GetShape()} drill={mm(p.GetDrillSize().x) if p.GetDrillSize().x else 0} "
                    f"cu={cu} net={p.GetNetname()}")

print("\n".join(out))
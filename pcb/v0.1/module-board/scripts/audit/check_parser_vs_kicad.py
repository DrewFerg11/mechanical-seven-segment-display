"""Compare the audit parser's pad geometry against KiCad's own interpretation
(kicad_dump.py output, produced by pcbnew itself).  Any mismatch here would
invalidate every other geometric check, so this is the parser's acceptance test."""

import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_parse as PP

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.normpath(os.path.join(HERE, "..", ".."))     # module-board/ (audit lives in scripts/audit)

b = PP.load(os.path.join(MOD, "m7sd-module-v0.1.kicad_pcb"))

mine = {}
for f in b.footprints:
    for p in f.pads:
        mine[(f.ref, p.num)] = p

bad = 0
n = 0
cur_ref = None
for line in open(os.path.join(HERE, "kicad-dump.txt"), encoding="utf-8"):
    line = line.rstrip()
    m = re.match(r"FP (\S+) (\S) pos=\(([\d.\-]+),([\d.\-]+)\) rot=([\d.\-]+)", line)
    if m:
        cur_ref = m.group(1)
        fp = b.by_ref.get(cur_ref)
        if not fp:
            print(f"[FAIL] footprint {cur_ref} missing in my parse")
            bad += 1
        else:
            if abs(fp.x - float(m.group(3))) > 1e-3 or abs(fp.y - float(m.group(4))) > 1e-3:
                print(f"[FAIL] {cur_ref} position {fp.x:.3f},{fp.y:.3f} != KiCad {m.group(3)},{m.group(4)}")
                bad += 1
            want_layer = m.group(2)
            got_layer = "B" if fp.flipped else "F"
            if want_layer != got_layer:
                print(f"[FAIL] {cur_ref} layer {got_layer} != KiCad {want_layer}")
                bad += 1
        continue
    m = re.match(r"  PAD (\S*) pos=\(([\d.\-]+),([\d.\-]+)\) size=\(([\d.]+)x([\d.]+)\) "
                 r"rot=([\d.\-]+).* drill=([\d.]+) cu=\[(.*?)\] net=(.*)", line)
    if m:
        num, px, py, sx_, sy_, rot, drill, cu, net = m.groups()
        num = num if num else ""
        # paste-only pads: KiCad lists cu=[] - my parser skips them
        if cu == "":
            key = (cur_ref, num)
            if key in mine:
                print(f"[INFO] {cur_ref}.{num}: KiCad says no copper but I kept it")
            continue
        key = (cur_ref, num)
        p = mine.get(key)
        n += 1
        if not p:
            print(f"[FAIL] pad {cur_ref}.{num} missing from my parse")
            bad += 1
            continue
        errs = []
        if abs(p.x - float(px)) > 1e-3: errs.append(f"x {p.x:.3f}!={px}")
        if abs(p.y - float(py)) > 1e-3: errs.append(f"y {p.y:.3f}!={py}")
        if abs(p.w - float(sx_)) > 1e-3 or abs(p.h - float(sy_)) > 1e-3:
            errs.append(f"size {p.w}x{p.h} != KiCad {sx_}x{sy_}")
        want_rot = float(rot) % 360
        if abs((p.rot % 360) - want_rot) > 1e-3:
            errs.append(f"rot {p.rot} != {want_rot}")
        if p.net != net:
            errs.append(f"net {p.net} != {net}")
        want_cu = set(c for c in cu.replace("'", "").split(", ") if c)
        if set(p.copper_layers) != want_cu:
            errs.append(f"layers {p.copper_layers} != {want_cu}")
        wd = float(drill) if float(drill) else None
        if (p.drill or 0) != (wd or 0):
            errs.append(f"drill {p.drill} != {wd}")
        if errs:
            print(f"[FAIL] {cur_ref}.{num}: " + "; ".join(errs))
            bad += 1

print(f"\ncompared {n} copper pads: {bad} mismatches")
sys.exit(1 if bad else 0)
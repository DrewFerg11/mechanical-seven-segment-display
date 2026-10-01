"""Physical orientation audit of polarized parts, per DESIGN-4 §19.4.

For each polarized part, computes where pad 1 (or the tab / cathode / + pin)
lands on the assembled board (viewed from the top, y-down), and compares with
the documented intent.  Netlist-correct is not enough: a footprint placed
mirrored or rotated 180 from the documented intent would assemble the part
backwards even with a perfect netlist (JLC places by CPL rotation).
"""

import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_parse as PP

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.normpath(os.path.join(HERE, "..", ".."))     # module-board/ (audit lives in scripts/audit)

# (ref, pad number, required direction of that pad relative to the pad-row
#  centroid, note).  Directions in board view (top), y-down.
INTENT = [
    ("U1", "1", "top-left",   "TSSOP-20 pin 1 (PB8) upper-left, dot side"),
    ("U2", "1", "top-left",   "SOIC-8 pin 1 (RO) upper-left"),
    ("U4", "1", "bottom-right", "SOIC-8-EP pin 1 (BS) lower-right"),
    ("U3", "2", "left",       "SOT-89 tab (pin 2 = VIN) to the left"),
    ("Q1", "1", "bottom-left", "SOT-23 pin 1 (gate) bottom-left"),
    ("C1", "1", "right",      "electrolytic + (pin 1) on the right"),
    ("D1", "1", "right",      "LED cathode (pin 1) on the right"),
    ("D2", "1", "bottom",     "SMAJ18A cathode (pin 1) at the bottom"),
    ("D3", "1", "top",        "B5819W cathode (pin 1) at the top"),
    ("DZ1", "1", "right",     "MM1Z10 cathode (pin 1) on the right"),
    ("J1", "1", "bottom",     "chain IN pin 1 (+12V) at the bottom of the row"),
    ("J2", "1", "bottom",     "chain OUT pin 1 (+12V) at the bottom of the row"),
    ("J3", "1", "left",       "screw terminal +12V (pin 1) on the left"),
    ("J6", "1", "right",      "encoder pin 1 (3.3V) at the right end of the row"),
]


def direction(dx, dy, tol=0.2):
    """Classify the offset (dx, dy) footprint-relative into compass words."""
    words = []
    n = math.hypot(dx, dy)
    if n < 1e-9:
        return "centre"
    if abs(dx) > tol * n:
        words.append("right" if dx > 0 else "left")
    if abs(dy) > tol * n:
        words.append("bottom" if dy > 0 else "top")
    return "-".join(words) if words else "centre"


def main():
    b = PP.load(os.path.join(MOD, "m7sd-module-v0.1.kicad_pcb"))
    bad = 0
    for ref, padnum, want, note in INTENT:
        fp = b.by_ref.get(ref)
        if not fp:
            print(f"[FAIL] {ref}: footprint missing")
            bad += 1
            continue
        pad = next((p for p in fp.pads if p.num == padnum), None)
        if pad is None:
            print(f"[FAIL] {ref}.{padnum}: pad missing")
            bad += 1
            continue
        # reference point: pad-row centroid for multi-pad parts (>=2 pads),
        # footprint origin for 2-3 pad SMD parts whose pin 1 sits off-origin
        pads = fp.pads
        if len(pads) >= 2 and pads[0].tht:
            cx = sum(p.x for p in pads) / len(pads)
            cy = sum(p.y for p in pads) / len(pads)
        else:
            cx, cy = fp.x, fp.y
        got = direction(pad.x - cx, pad.y - cy)
        ok = all(w in got.split("-") for w in want.split("-"))
        mark = "OK " if ok else "FAIL"
        if not ok:
            bad += 1
        print(f"[{mark}] {ref:3s} pad {padnum} -> {got:14s} (want {want:14s}) "
              f"fp_rot={fp.rot:+6.1f}  # {note}")
        if ref == "Q1" and padnum == "1":
            print(f"        Q1 gate net: {pad.net} (expect /Q1_GATE)")
    print(f"\n== orientation audit: {bad} mismatches ==")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
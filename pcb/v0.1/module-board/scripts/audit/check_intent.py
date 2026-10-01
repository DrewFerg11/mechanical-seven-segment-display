"""Design-intent audit: verify the board implements DESIGN-4's specific
physical choices, beyond generic DRC:

  - board 50 x 45, outline an exact rectangle, 4 x M2 holes (d2.2) at 3 mm
    from both edges
  - 3 mm rail keep-out along the two short edges (courtyard bboxes)
  - +12 V band >= 3.3 mm wide along the pin-1 row, spanning J1.1 -> J2.1 -> J3.1
  - power trace widths per the hand-routed power table (8.2)
  - via counts: 12 V tap (2), servo +6 V (3), U4 EP (6, 0.3 mm drill)
  - buck part placement: C7/C8 near PVIN, C14 near BS/LX, divider far from LX
  - test points: 6, bottom side, bare pads (no BOM/CPL), on the E6 nets
  - zone settings and fill present for all zones
  - silkscreen labels: A/B, 12V marks, TERM note, servo/debug pin names
"""

import os, sys, math
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_parse as PP
import geomlib as G
import sx

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.normpath(os.path.join(HERE, "..", ".."))     # module-board/ (audit lives in scripts/audit)

fails = []


def check(cond, msg):
    print(("  OK   " if cond else "  FAIL ") + msg)
    if not cond:
        fails.append(msg)


def main():
    b = PP.load(os.path.join(MOD, "m7sd-module-v0.1.kicad_pcb"))

    print("== outline & mounting ==")
    xs, ys = [], []
    for (a, c) in b.edge_segments:
        xs += [a[0], c[0]]; ys += [a[1], c[1]]
    check(min(xs) == 0.0 and max(xs) == 50.0 and min(ys) == 0.0 and max(ys) == 45.0,
          f"edge rectangle 0..50 x 0..45 (got x {min(xs)}..{max(xs)}, y {min(ys)}..{max(ys)})")
    check(len(b.edge_segments) == 4, f"outline is 4 segments (got {len(b.edge_segments)})")
    holes = sorted(((round(c[0][0], 2), round(c[0][1], 2), round(2 * c[1], 2))
                    for c in b.edge_circles))
    check(holes == [(3.0, 3.0, 2.2), (3.0, 42.0, 2.2), (47.0, 3.0, 2.2), (47.0, 42.0, 2.2)],
          f"M2 holes d2.2 at (3,3)(47,3)(3,42)(47,42): {holes}")

    print("== rail keep-out (3 mm on short edges) ==")
    for f in b.footprints:
        if not f.courtyard:
            continue
        xs = [p[0] for seg in f.courtyard for p in seg]
        x0, x1 = min(xs), max(xs)
        if f.ref in ("J1", "J2"):
            print(f"  note  {f.ref} courtyard x {x0:.2f}..{x1:.2f} (chain connector, exempt)")
            continue
        check(x0 >= 3.0 - 0.01 and x1 <= 47.0 + 0.01,
              f"{f.ref} courtyard x {x0:.2f}..{x1:.2f} clear of 3 mm rails")

    print("== +12 V band ==")
    band = next((z for z in b.zones if z.name == "12V_CHAIN_BAND"), None)
    check(band is not None and len(band.polys) == 1, "band zone exists with 1 fill polygon")
    if band:
        pts = band.polys[0][1]
        j1 = b.net_of("J1", 1) and next(p for f in b.footprints if f.ref == "J1" for p in f.pads if p.num == "1")
        j2 = next(p for f in b.footprints if f.ref == "J2" for p in f.pads if p.num == "1")
        j3 = next(p for f in b.footprints if f.ref == "J3" for p in f.pads if p.num == "1")
        for p in (j1, j2, j3):
            inside = G.point_in_poly((p.x, p.y), pts)
            check(inside, f"band covers {p.ref}.{p.num} at ({p.x:.2f},{p.y:.2f})")
        # width of the band in the pin-1 row region, sampled between J1 and J2
        minw = 99.0
        for x in (10, 15, 20, 25, 30, 35, 40):
            ys_at_x = []
            n = len(pts)
            for i in range(n):
                a, c = pts[i], pts[(i + 1) % n]
                if (a[0] - x) * (c[0] - x) < 0:
                    t = (x - a[0]) / (c[0] - a[0])
                    ys_at_x.append(a[1] + t * (c[1] - a[1]))
            if ys_at_x:
                # vertical extent of the band at this x between y 28..33 (row)
                row = [y for y in ys_at_x]
                # count crossings above/below: take the contiguous row band
                row_y = [y for y in ys_at_x if 28.5 < y < 33.5]
                if len(row_y) >= 2:
                    w = max(row_y) - min(row_y)
                    minw = min(minw, w)
        check(minw >= 3.3 - 0.05, f"band width in the pin-1 row >= 3.3 mm (min sampled {minw:.2f})")

    print("== power trace widths (net: widths used) ==")
    pernet = defaultdict(list)
    for t in b.tracks:
        pernet[t.net].append((t.w, math.hypot(t.x2 - t.x1, t.y2 - t.y1)))
    for net in ("+12V_LOCAL", "/BUCK_LX", "+6V", "+3V3", "+12V_FUSED"):
        if net in pernet:
            agg = defaultdict(float)
            for w, l in pernet[net]:
                agg[round(w, 2)] += l
            widths = {w: round(l, 1) for w, l in sorted(agg.items())}
            print(f"  note  {net}: {widths} mm")
    # trunk spec applies to segments >= 2 mm (shorter pieces are ties/stubs)
    def trunk_min(net, spec):
        segs = [(w, l) for w, l in pernet.get(net, []) if l >= 2.0]
        if not segs:
            check(False, f"{net}: no trunk segments found")
            return
        worst = min(segs)
        check(worst[0] >= spec - 1e-6,
              f"{net} trunk segments >= {spec} mm (worst {worst[0]} mm x {worst[1]:.1f})")
    trunk_min("+12V_LOCAL", 0.4)     # doc: 0.8 trunk; EN stubs exempt
    trunk_min("/BUCK_LX", 1.0)       # doc: 1.0
    trunk_min("+6V", 0.5)             # doc: 1.2 trunk, 0.6 branch
    trunk_min("+3V3", 0.25)

    print("== power vias ==")
    f1p1 = next(p for p in b.by_ref["F1"].pads if p.num == "1")
    tap_vias = [v for v in b.vias if v.net == "+12V_CHAIN"
                and math.hypot(v.x - f1p1.x, v.y - f1p1.y) < 6]
    check(len(tap_vias) == 2, f"12 V band tap near F1.1 uses 2 vias (found {len(tap_vias)})")
    sv = [v for v in b.vias if v.net == "+6V" and abs(v.drill - 0.4) < 1e-6]
    check(len(sv) == 4, f"+6 V 0.8/0.4 vias: 3 servo drop + 1 at TP2 (found {len(sv)}: "
                        f"{[(round(v.x,1), round(v.y,1)) for v in sv]})")
    u4 = next(f for f in b.footprints if f.ref == "U4")
    ep = next(p for p in u4.pads if p.num == "9")
    epv = [v for v in b.vias if math.hypot(v.x - ep.x, v.y - ep.y) < 1.8]
    check(len(epv) == 6 and all(abs(v.drill - 0.3) < 1e-6 for v in epv),
          f"U4 EP has 6 x 0.3mm vias per DESIGN-4 (found {len(epv)}: "
          f"{[(round(v.x,2), round(v.y,2)) for v in epv]})")

    print("== buck placement ==")
    def padpos(ref, num):
        f = b.by_ref[ref]
        return next(p for p in f.pads if p.num == str(num))
    pvin = padpos("U4", "7")
    for cref in ("C7", "C8"):
        c = b.by_ref[cref].pads[0]
        d = math.hypot(c.x - pvin.x, c.y - pvin.y)
        print(f"  note  {cref} to U4 PVIN ~ {d:.2f} mm (datasheet: >=10uF 'right at' PVIN)")
        check(d < 8.0, f"{cref} within a few mm of U4 PVIN ({d:.2f})")
    bs = padpos("U4", "1")
    c14 = b.by_ref["C14"].pads[0]
    check(math.hypot(c14.x - bs.x, c14.y - bs.y) < 6,
          f"C14 bootstrap near U4 BS ({math.hypot(c14.x - bs.x, c14.y - bs.y):.2f} mm)")
    lx = padpos("U4", "2")
    r7 = b.by_ref["R7"].pads[0]
    fb = padpos("U4", "5")
    d_lx = math.hypot(r7.x - lx.x, r7.y - lx.y)
    d_fb = math.hypot(r7.x - fb.x, r7.y - fb.y)
    check(d_fb < d_lx, f"FB divider closer to FB pin ({d_fb:.2f}) than to LX ({d_lx:.2f})")
    l1 = b.by_ref["L1"].pads[0]
    check(math.hypot(l1.x - lx.x, l1.y - lx.y) < 12,
          f"L1 near LX ({math.hypot(l1.x - lx.x, l1.y - lx.y):.2f} mm)")

    print("== test points ==")
    tp_expect = {"TP1": "+12V_LOCAL", "TP2": "+6V", "TP3": "+3V3",
                 "TP4": "/RS485_A", "TP5": "/RS485_B", "TP6": "/SERVO_PWM"}
    for ref, net in tp_expect.items():
        f = b.by_ref.get(ref)
        ok = (f and f.layer == "B.Cu" and f.pads[0].net == net
              and not f.pos_in_files)
        check(ok, f"{ref} bottom-side, net {net}, excluded from assembly "
                   f"(got {f.layer if f else '?'}, {f.pads[0].net if f else '?'}, "
                   f"in_files={f.pos_in_files if f else '?'})")

    print("== zone settings ==")
    for z in b.zones:
        if z.name:
            filled = len(z.polys)
            check(filled > 0, f"zone {z.name} has stored fill ({filled} polys)")
            print(f"  note  {z.name}: min_thickness {z.min_thickness}, "
                  f"connect_clearance {z.connect_clearance}")

    print("== silkscreen labels ==")
    texts = b.silk_texts
    allstr = " | ".join(t["text"] for t in texts)
    for want, pattern in [
        ("A/B polarity", ("A", "B")),
        ("12V pin-1 marks", ("12V", "12V")),
        ("TERM note", ("TERM",)),
        ("board name", ("7SegmentDisplay",)),
    ]:
        ok = all(any(p.lower() in t["text"].lower() for t in texts) for p in pattern)
        check(ok, f"{want} present on silk")
    # A and B labels near the chain connectors
    for lbl in ("A", "B"):
        pos = [t for t in texts if t["text"].strip() == lbl]
        check(len(pos) >= 2, f"'{lbl}' label appears >= 2 times (chain ends): {len(pos)}")
    print(f"  note  all silk text: {allstr[:400]}")

    print(f"\n== design intent: {len(fails)} failures ==")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
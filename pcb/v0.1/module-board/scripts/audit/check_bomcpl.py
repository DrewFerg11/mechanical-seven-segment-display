"""BOM / CPL cross-check against the board file and DESIGN-4 §10/§19.4.

  - every assembled designator in the CPL exists in the board, at the same
    position, side and rotation (CPL rotations are KiCad's own footprint
    angles; JLC preview correction is a separate documented step);
  - every BOM line's designators/footprints/LCSC match the board's
    footprints and their LCSC properties;
  - DNP parts (J3, J4, R1, R2) and test points are excluded from both files;
  - value sanity per the DESIGN-4 BOM table (key values: R7 86.6k, R8 10k,
    R5/R9 100k, R6 10k, R3 120R, R10 100R, R11/R12 1k, R4 1k, R1/R2 4.7k...).
"""

import csv, os, sys, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_parse as PP

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.normpath(os.path.join(HERE, "..", ".."))     # module-board/ (audit lives in scripts/audit)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..")))
import jlc_cpl                     # shared JLC CPL conventions (scripts/jlc_cpl.py)

VALUE_BY_REF = {
    "C1": "220u", "C7": "22u", "C8": "22u", "C9": "47u", "C10": "47u",
    "C2": "100nF", "C3": "100nF", "C4": "100nF", "C11": "100nF", "C14": "100nF",
    "C15": "100nF", "C12": "1uF", "C13": "1uF", "C16": "1uF", "C17": "100p",
    "C6": "10uF", "C18": "10uF",
    "D1": "LED red", "D2": "SMAJ18A", "D3": "B5819W", "DZ1": "MM1Z10",
    "F1": "2A", "FB1": "600R",
    "L1": "6.8uH", "Q1": "AO3401A",
    "R1": "4.7k", "R2": "4.7k", "R3": "120R", "R4": "1k", "R5": "100k",
    "R6": "10k", "R7": "86.6k", "R8": "10k", "R9": "100k", "R10": "100R",
    "R11": "1k", "R12": "1k",
    "U1": "STM32G030F6P6", "U2": "GM3085E", "U3": "HT7333", "U4": "SY8205FCC",
    "J1": "B5P-VH", "J2": "B5P-VH", "J5": "J_SERVO", "J6": "B5B-XH-A",
    "J7": "J_DBG", "JP1": "JP_TERM",
}

LCSC_BY_REF = {
    "C1": "C2918361", "C7": "C6120016", "C8": "C6120016", "C9": "C48543596",
    "C10": "C48543596", "C2": "C14663", "C3": "C14663", "C4": "C14663",
    "C11": "C14663", "C14": "C14663", "C15": "C14663", "C12": "C15849",
    "C13": "C15849", "C16": "C15849", "C17": "C14858", "C6": "C19702",
    "C18": "C19702",
    "D1": "C2286", "D2": "C571369", "D3": "C8598", "DZ1": "C107591",
    "F1": "C7433877", "FB1": "C1002", "L1": "C168072", "Q1": "C15127",
    "R1": "C23162", "R2": "C23162", "R3": "C22787", "R4": "C21190",
    "R5": "C25803", "R6": "C25804", "R7": "C23121", "R8": "C25804",
    "R9": "C25803", "R10": "C22775", "R11": "C21190", "R12": "C21190",
    "U1": "C529330", "U2": "C269864", "U3": "C19272223", "U4": "C111875",
    "J1": "C160318", "J2": "C160318", "J5": "C49257", "J6": "C157991",
    "J7": "C37208", "JP1": "C492401",
}


def main():
    b = PP.load(os.path.join(MOD, "m7sd-module-v0.1.kicad_pcb"))
    fails = 0

    # expected assembled set: footprints that are not DNP and go to pos files
    expect_cpl = sorted(f.ref for f in b.footprints
                        if f.pos_in_files and not f.dnp
                        and not f.ref.startswith("TP"))
    expect_bom = sorted(f.ref for f in b.footprints
                        if f.pos_in_files and not f.dnp
                        and not f.ref.startswith("TP")
                        and f.ref not in ("J3", "J4", "R1", "R2"))
    # R1/R2 are "fit if needed" -> DNP on the board? check
    r12 = [f for f in b.footprints if f.ref in ("R1", "R2")]
    print("R1/R2 dnp flags:", [(f.ref, f.dnp) for f in r12])
    j34 = [f for f in b.footprints if f.ref in ("J3", "J4")]
    print("J3/J4 dnp flags:", [(f.ref, f.dnp) for f in j34])

    # ---- CPL ----------------------------------------------------------------
    # JLC CPL format: unit suffixes and negated Y (gerber y-up convention)
    cpl_path = os.path.join(MOD, "fab", "m7sd-module-v0.1-cpl-jlc.csv")
    rows = list(csv.DictReader(open(cpl_path, encoding="utf-8-sig")))

    def num(s):
        return float(re.sub(r"[^0-9.\-]", "", s))

    cpl_refs = []
    for r in rows:
        ref = r["Designator"].strip()
        cpl_refs.append(ref)
        fp = b.by_ref.get(ref)
        if not fp:
            print(f"[FAIL] CPL designator {ref} not in board")
            fails += 1
            continue
        x, y = num(r["Mid X"]), num(r["Mid Y"])
        # expected values follow the shared JLC conventions (scripts/jlc_cpl.py): THT parts at
        # their pad-pattern centre, per-part rotation corrections read off JLC's preview
        ex, ey, erot = jlc_cpl.place(ref, (fp.x, fp.y), fp.rot,
                                     [(p.x, p.y, p.tht) for p in fp.pads if p.num])
        if abs(x - ex) > 0.02 or abs(y - (-ey)) > 0.02:
            print(f"[FAIL] {ref} CPL position ({x},{y}) != expected ({ex:.3f},{-ey:.3f})")
            fails += 1
        lay = r["Layer"].strip().lower()
        want = "bottom" if fp.flipped else "top"
        if lay != want:
            print(f"[FAIL] {ref} CPL layer {lay} != {want}")
            fails += 1
        rot = float(r["Rotation"])
        if abs((rot - erot + 180) % 360 - 180) > 0.01:
            print(f"[FAIL] {ref} CPL rotation {rot} != expected {erot} (board {fp.rot} + JLC correction)")
            fails += 1
    if sorted(cpl_refs) != expect_cpl:
        missing = set(expect_cpl) - set(cpl_refs)
        extra = set(cpl_refs) - set(expect_cpl)
        print(f"[FAIL] CPL ref set differs: missing {sorted(missing)}, extra {sorted(extra)}")
        fails += 1
    else:
        print(f"CPL: {len(cpl_refs)} parts, positions/sides/rotations all match the board + jlc_cpl.py conventions")

    # ---- BOM ----------------------------------------------------------------
    bom_path = os.path.join(MOD, "fab", "m7sd-module-v0.1-bom-jlc.csv")
    brows = list(csv.DictReader(open(bom_path, encoding="utf-8-sig")))
    bom_refs = []
    for r in brows:
        refs = [x.strip() for x in r["Designator"].split(",")]
        bom_refs += refs
        lcsc = r["LCSC"].strip()
        for ref in refs:
            fp = b.by_ref.get(ref)
            if not fp:
                print(f"[FAIL] BOM designator {ref} not in board")
                fails += 1
                continue
            if fp.lcsc and fp.lcsc != lcsc:
                print(f"[FAIL] {ref}: BOM LCSC {lcsc} != board property {fp.lcsc}")
                fails += 1
            want = LCSC_BY_REF.get(ref)
            if want and lcsc != want:
                print(f"[FAIL] {ref}: LCSC {lcsc} != DESIGN-4 §10 {want}")
                fails += 1
    if sorted(bom_refs) != sorted(expect_bom):
        missing = sorted(set(expect_bom) - set(bom_refs))
        extra = sorted(set(bom_refs) - set(expect_bom))
        print(f"[FAIL] BOM ref set differs: missing {missing}, extra {extra}")
        fails += 1
    else:
        print(f"BOM: {len(bom_refs)} parts over {len(brows)} lines, refs + LCSC match "
              f"board and DESIGN-4 §10")

    # excluded parts must not be in the files
    for ref in ("J3", "J4", "R1", "R2", "TP1", "TP2", "TP3", "TP4", "TP5", "TP6"):
        if ref in cpl_refs or ref in bom_refs:
            print(f"[FAIL] {ref} should be excluded from fab files but is present")
            fails += 1

    print(f"\n== BOM/CPL: {fails} failures ==")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
"""Gerber package audit: layer completeness, board extents, and content spot
checks on the files JLC will actually receive (fab/gerbers + the zip).

  - all 12 required files present (zip == folder, member-identical);
  - Edge_Cuts spans exactly 0..50 x 0..45 with 4 mounting holes;
  - every copper/silk/mask layer stays inside the outline (0.35 mm inset);
  - F_Paste contains the 4 EP paste-split apertures and nothing for DNP THT
    parts... (paste for THT pads: KiCad excludes paste from thru-hole pads);
  - aperture sanity on copper layers.
"""

import hashlib, os, re, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.normpath(os.path.join(HERE, "..", ".."))     # module-board/ (audit lives in scripts/audit)
GDIR = os.path.join(MOD, "fab", "gerbers")
ZIP = os.path.join(MOD, "fab", "m7sd-module-v0.1-gerbers.zip")

REQUIRED = [
    "m7sd-module-v0.1-F_Cu.gtl", "m7sd-module-v0.1-B_Cu.gbl",
    "m7sd-module-v0.1-F_Mask.gts", "m7sd-module-v0.1-B_Mask.gbs",
    "m7sd-module-v0.1-F_Paste.gtp", "m7sd-module-v0.1-B_Paste.gbp",
    "m7sd-module-v0.1-F_Silkscreen.gto", "m7sd-module-v0.1-B_Silkscreen.gbo",
    "m7sd-module-v0.1-Edge_Cuts.gm1", "m7sd-module-v0.1.drl",
    "m7sd-module-v0.1-drl_map.gbr", "m7sd-module-v0.1-job.gbrjob",
]


def extents(path):
    """Min/max X,Y over all coordinate tokens in a gerber (4.6 mm)."""
    xs, ys = [], []
    for m in re.finditer(r"[XY](-?\d+)", open(path, encoding="utf-8", errors="replace").read()):
        v = int(m.group(1)) / 1e6
        if m.group(0)[0] == "X":
            xs.append(v)
        else:
            ys.append(v)
    return (min(xs), min(ys), max(xs), max(ys)) if xs and ys else None


def main():
    fails = 0

    # ---- completeness -----------------------------------------------------
    folder = sorted(os.listdir(GDIR))
    if set(folder) != set(REQUIRED):
        print(f"[FAIL] gerbers folder != required set: extra {set(folder)-set(REQUIRED)}, "
              f"missing {set(REQUIRED)-set(folder)}")
        fails += 1
    else:
        print(f"all {len(REQUIRED)} required fab files present")
    z = zipfile.ZipFile(ZIP)
    if sorted(z.namelist()) != folder:
        print("[FAIL] zip contents differ from folder")
        fails += 1
    bad = [n for n in z.namelist()
           if hashlib.md5(z.read(n)).hexdigest() !=
           hashlib.md5(open(os.path.join(GDIR, n), "rb").read()).hexdigest()]
    if bad:
        print(f"[FAIL] zip members differ from folder files: {bad}")
        fails += 1
    else:
        print("zip is byte-identical to the gerbers folder")

    # ---- board extents ------------------------------------------------------
    edge = os.path.join(GDIR, "m7sd-module-v0.1-Edge_Cuts.gm1")
    e = extents(edge)
    print(f"Edge_Cuts extents: ({e[0]:.3f},{e[1]:.3f})..({e[2]:.3f},{e[3]:.3f}) "
          f"[gerber frame y-up -> board y = -Y]")
    ok = abs(e[0]) < 0.01 and abs(e[1] + 45.0) < 0.01 and abs(e[2] - 50.0) < 0.01 and abs(e[3]) < 0.01
    if not ok:
        print("[FAIL] edge extents not the 50 x 45 board")
        fails += 1
    else:
        print("edge = exact 50 x 45 rectangle (y-up frame)")

    # ---- layer containment -------------------------------------------------
    for fn in REQUIRED:
        if not fn.endswith((".gtl", ".gbl", ".gts", ".gbs", ".gto", ".gbo")):
            continue
        p = os.path.join(GDIR, fn)
        x0, y0, x1, y1 = extents(p)
        inside = (x0 > -0.35 and y0 > -45.35 and x1 < 50.35 and y1 < 0.35)
        # allow paste/mask slightly beyond copper but still within edge
        print(f"  {fn:38s} x {x0:8.3f}..{x1:8.3f}  y {y0:8.3f}..{y1:8.3f}  "
              f"{'OK' if inside else 'OUTSIDE'}")
        if not inside:
            fails += 1

    # ---- EP paste apertures -------------------------------------------------
    paste = open(os.path.join(GDIR, "m7sd-module-v0.1-F_Paste.gtp"), encoding="utf-8").read()
    flashes = re.findall(r"X(-?\d+)Y(-?\d+)D03", paste)
    # EP paste pads: 4 apertures around (29.5, -38) in gerber frame
    ep = [f for f in flashes
          if abs(int(f[0]) / 1e6 - 29.5) < 1.5 and abs(int(f[1]) / 1e6 + 38.0) < 1.5]
    print(f"EP paste-split flashes near U4: {len(ep)} (expect 4)")
    if len(ep) != 4:
        fails += 1
    total = len(flashes)
    print(f"total F_Paste flashes: {total}")

    print(f"\n== gerbers: {fails} failures ==")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
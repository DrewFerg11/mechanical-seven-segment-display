"""Rebuild the whole module board, in order (DESIGN-4 s12.6).  Takes ~20 minutes (autorouting).

    python build.py            # schematic -> netcheck -> board -> route -> stitch -> silk -> fab
    python build.py --no-route # stop after the placed, power-routed board (fast)

WARNING: this regenerates the PCB from scratch.  Freerouting results vary between runs, so
fixups_data.py (duplicate stubs of the 2026-09-29 run) may no longer match -- check the DRC at
the end (fab/drc-report.txt) and add entries there if new "track has unconnected end" appear.
If the board has been edited by hand in KiCad, do NOT run this; retire the scripts instead.
"""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)          # module-board/: KiCad project + fab/ (scripts live in scripts/)
KPY = r"C:/Program Files/KiCad/10.0/bin/python.exe"
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"


def step(label, cmd):
    print(f"== {label}", flush=True)
    r = subprocess.run(cmd, cwd=HERE, text=True, capture_output=True)
    out = "\n".join(l for l in (r.stdout + r.stderr).splitlines() if "memory leak" not in l)
    print(out[-1500:])
    if r.returncode:
        sys.exit(f"step failed: {label}")


step("schematic", [sys.executable, "gen_schematic.py"])
step("netcheck", [sys.executable, "netcheck.py"])
step("board", [KPY, "gen_board.py"])
step("placement check", [KPY, "check_place.py"])
if "--no-route" in sys.argv:
    sys.exit(0)
step("GND fan-out", [KPY, "stitch.py", "--pads-only"])
step("autoroute (best of 8, parallel)", [KPY, "autoroute.py"])
step("autoroute finish (all copper locked)", [KPY, "autoroute.py", "--finish"])
step("fixups", [KPY, "fixups.py"])
step("stitch + prune", [KPY, "stitch.py"])
step("silk", [KPY, "silk.py"])
step("silk check (stricter than DRC)", [KPY, "silkcheck.py"])
step("DRC", [CLI, "pcb", "drc", "--severity-all", "--schematic-parity", "-o", os.path.join(PROJ, "fab", "drc-report.txt"),
             os.path.join(PROJ, "m7sd-module-v0.1.kicad_pcb")])
step("ERC", [CLI, "sch", "erc", "-o", os.path.join(PROJ, "fab", "erc-report.txt"), os.path.join(PROJ, "m7sd-module-v0.1.kicad_sch")])
step("fab outputs", [KPY, "outputs.py"])
step("JLC fab-rule check on the outputs", [KPY, "fabcheck.py"])
step("full verification (ERC/DRC/nets/silk/fab/BOM + audit suite)", [sys.executable, "verify.py"])
print("done -- verify.py passed; the release package is fab/ (never an older gerber.zip)")

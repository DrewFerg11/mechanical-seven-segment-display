"""Verify the finished board and its fab package -- read-only, never rebuilds anything.

    python verify.py

Runs every check we have against the files as they are and prints one PASS/FAIL table:
  ERC, DRC (+ schematic parity), expected-nets, silkcheck, JLC fab rules (fabcheck),
  BOM vs JLC's parts catalog, fab-package freshness, and the independent audit suite in
  audit/ (exact-geometry clearance and connectivity, 4-way netlist, drill, Gerbers, BOM/CPL,
  orientation, design intent).  Exit code 1 if anything fails.
"""
import csv, os, re, sqlite3, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
KPY = r"C:/Program Files/KiCad/10.0/bin/python.exe"
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
PROJ = os.path.dirname(HERE)          # module-board/: KiCad project + fab/ (scripts live in scripts/)
PCB = os.path.join(PROJ, "m7sd-module-v0.1.kicad_pcb")
SCH = os.path.join(PROJ, "m7sd-module-v0.1.kicad_sch")
FAB = os.path.join(PROJ, "fab")
JLC_DB = os.path.expanduser(r"~/.kicad-mcp/data/jlcpcb_parts.db")
# DRC items that are known and accepted (DESIGN-4 s17): J_PSU's own pin-1 arrow past the edge
ACCEPTED_DRC = [("silk_edge_clearance", "J3")]
results = []
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")


def run(cmd, cwd=HERE):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    out = "\n".join(l for l in (r.stdout + r.stderr).splitlines()
                    if "memory leak" not in l and "image handler" not in l)
    return r.returncode, out


def record(name, ok, detail):
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)


# ---------------------------------------------------------------- freshness of the fab package
zipf = os.path.join(FAB, "m7sd-module-v0.1-gerbers.zip")
fresh = os.path.exists(zipf) and os.path.getmtime(zipf) >= os.path.getmtime(PCB)
record("fab package newer than the board", fresh,
       "ok" if fresh else "board changed after the Gerbers were made -- run outputs.py")

# ---------------------------------------------------------------- ERC
rpt = os.path.join(FAB, "erc-report.txt")
run([CLI, "sch", "erc", "-o", rpt, SCH])
m = re.search(r"Errors (\d+)\s+Warnings (\d+)", open(rpt, encoding="utf-8").read())
record("ERC", m and m.group(1) == "0", f"{m.group(1)} errors, {m.group(2)} warnings (known: MAX3485 lib-cache note)" if m else "no report")

# ---------------------------------------------------------------- DRC + parity
rpt = os.path.join(FAB, "drc-report.txt")
_, out = run([CLI, "pcb", "drc", "--severity-all", "--schematic-parity", "-o", rpt, PCB])
txt = open(rpt, encoding="utf-8").read()
blocks = re.split(r"\n(?=\[)", txt)
unexpected = []
for blk in blocks:
    m = re.match(r"\[(\w+)\]", blk)
    if not m:
        continue
    if not any(m.group(1) == k and ref in blk for k, ref in ACCEPTED_DRC):
        unexpected.append(blk.splitlines()[0])
unc = re.search(r"Found (\d+) unconnected", txt)
par = re.search(r"Found (\d+) schematic parity", out)
ok = not unexpected and unc and unc.group(1) == "0" and par and par.group(1) == "0"
record("DRC + schematic parity", bool(ok),
       f"{len(unexpected)} unexpected items, {unc.group(1) if unc else '?'} unconnected, "
       f"{par.group(1) if par else '?'} parity" + ("" if not unexpected else " :: " + "; ".join(unexpected[:5])))

# ---------------------------------------------------------------- nets, silk, fab rules
rc, out = run([sys.executable, "netcheck.py"])
open(os.path.join(FAB, "netcheck.txt"), "w", encoding="utf-8").write(out + "\n")
record("expected nets", rc == 0 and "MATCH" in out, out.splitlines()[-1] if out else "no output")
rc, out = run([KPY, "silkcheck.py"])
open(os.path.join(FAB, "silkcheck.txt"), "w", encoding="utf-8").write(out + "\n")
record("silkscreen (stricter than DRC)", rc == 0, out.splitlines()[-1] if out else "no output")
rc, out = run([KPY, "fabcheck.py"])
open(os.path.join(FAB, "fabcheck.txt"), "w", encoding="utf-8").write(out + "\n")
last = [l for l in out.splitlines() if "fail," in l]
record("JLC fab rules on the output files", rc == 0, last[-1] if last else "no output")

# ---------------------------------------------------------------- BOM vs JLC catalog
bom = list(csv.DictReader(open(os.path.join(FAB, "m7sd-module-v0.1-bom-jlc.csv"), encoding="utf-8")))
if os.path.exists(JLC_DB):
    db = sqlite3.connect(JLC_DB)
    missing = [r["LCSC"] for r in bom if not db.execute("select 1 from components where lcsc=?", (r["LCSC"],)).fetchone()]
    record("BOM LCSC numbers exist at JLC", not missing, f"{len(bom)} lines" + (f", missing {missing}" if missing else ", all found"))
else:
    record("BOM LCSC numbers exist at JLC", True, "skipped (no local JLC database)")

# ---------------------------------------------------------------- independent audit suite
aud = os.path.join(HERE, "audit")
if os.path.isdir(aud):
    rc, out = run([KPY, "kicad_dump.py"], cwd=aud)
    open(os.path.join(aud, "kicad-dump.txt"), "w", encoding="utf-8").write(out + "\n")
    for s, pat in (("check_parser_vs_kicad", r"0 mismatches"), ("check_nets", r"0 FAIL"),
                   ("check_connectivity", r"0 open nets"), ("check_clearance", r"0 clearance/width/ring problems, 0 hole-to-hole, 0 edge"),
                   ("check_drill", r"holes in board but not drill file: 0"), ("check_gerbers", r"0 failures"),
                   ("check_bomcpl", r"0 failures"), ("check_orientation", r"0 mismatches"), ("check_intent", r"0 failures")):
        rc, out = run([sys.executable, s + ".py"], cwd=aud)
        ok = rc == 0 and re.search(pat, out) is not None
        tail = [l for l in out.splitlines() if l.startswith("==") or "FAIL" in l]
        record("audit/" + s, ok, (tail[-1] if tail else out.splitlines()[-1] if out else "no output").strip())
else:
    record("audit suite", True, "skipped (audit/ not present)")

bad = [r for r in results if not r[1]]
print(f"\n{len(results) - len(bad)} passed, {len(bad)} failed")
sys.exit(1 if bad else 0)

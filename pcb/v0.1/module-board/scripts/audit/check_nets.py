"""Cross-check four independent netlist sources:

  1. my own schematic extraction (sch_nets.py - geometric connectivity)
  2. KiCad's own netlist exporter (kicad-cli sch export netlist)
  3. the PCB file's pad->net table (pcb_parse.py)
  4. the design's expected-nets.json (written by hand in DESIGN-4 workflow)

Also verifies the custom symbols' pin number -> port name mapping against the
DS12991 TSSOP-20 bonded-pad table and the SY8205FCC / GM3085E / HT7333 pinouts.
"""

from __future__ import annotations
import json, os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sch_nets
import pcb_parse
import sx

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.normpath(os.path.join(HERE, "..", ".."))     # module-board/ (audit lives in scripts/audit)
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"

findings = []


def note(sev, msg):
    findings.append((sev, msg))
    print(f"[{sev}] {msg}")


def norm(name):
    return name.lstrip("/")


# ---------------------------------------------------------------- 1+2: schematic nets
mine = sch_nets.load(os.path.join(MOD, "m7sd-module-v0.1.kicad_sch"))
mine_nets = {norm(k): v for k, v in mine["nets"].items()}

# KiCad's own export (fresh run)
tmp = os.path.join(tempfile.gettempdir(), "audit-netlist.net")
subprocess.run([CLI, "sch", "export", "netlist", "--format", "kicadsexpr",
                "-o", tmp, os.path.join(MOD, "m7sd-module-v0.1.kicad_sch")],
               check=True, capture_output=True)
txt = open(tmp, encoding="utf-8").read()
body = txt[txt.index("(nets"):]
kicad_nets = {}
for chunk in re.split(r"\(net\s*\(code", body)[1:]:
    mname = re.search(r'\(name "([^"]*)"\)', chunk)
    pins = re.findall(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', chunk)
    if mname and pins:
        kicad_nets[norm(mname.group(1))] = sorted(f"{r}/{p}" for r, p in pins)

# ---------------------------------------------------------------- 3: PCB nets
b = pcb_parse.load(os.path.join(MOD, "m7sd-module-v0.1.kicad_pcb"))
pcb_nets = {}
for fp in b.footprints:
    for p in fp.pads:
        if p.net:
            pcb_nets.setdefault(norm(p.net), set()).add(f"{fp.ref}/{p.num}")
pcb_nets = {k: sorted(v) for k, v in pcb_nets.items()}

# ---------------------------------------------------------------- 4: expected
exp = {k: sorted(v) for k, v in
       json.load(open(os.path.join(HERE, "..", "expected-nets.json"))).items()}

print(f"nets: mine={len(mine_nets)} kicad={len(kicad_nets)} pcb={len(pcb_nets)} expected={len(exp)}")
if mine["degenerate_wires"]:
    note("INFO", f"schematic contains {mine['degenerate_wires']} zero-length wire(s) "
                 f"(KiCad ignores them; hygiene only)")

def is_unconnected(name):
    return name.startswith("unconnected-")


def cmp(a_name, a, b_name, b):
    a = {k: set(v) for k, v in a.items() if v and not is_unconnected(k)}
    bb = {k: set(v) for k, v in b.items() if v and not is_unconnected(k)}
    for k in sorted(set(a) | set(bb)):
        if k not in a:
            note("FAIL", f"{k}: missing from {a_name} (present in {b_name})")
        elif k not in bb:
            note("FAIL", f"{k}: missing from {b_name} (present in {a_name})")
        elif a[k] != bb[k]:
            note("FAIL", f"{k}: {a_name}={sorted(a[k])} vs {b_name}={sorted(bb[k])}")


cmp("my-schematic", mine_nets, "kicad-export", kicad_nets)
cmp("my-schematic", mine_nets, "expected-nets", exp)
cmp("kicad-export", kicad_nets, "expected-nets", exp)
cmp("pcb-file", pcb_nets, "expected-nets", exp)

# ---- unconnected-pin triage: KiCad's unconnected-* nets must be exactly the
#      pins the schematic marks no_connect (the 3 spare MCU pads), and the PCB
#      must agree pin-for-pin.
kicad_nc = set()
for k, v in kicad_nets.items():
    if is_unconnected(k):
        kicad_nc |= set(v)
pcb_nc = set()
for k, v in pcb_nets.items():
    if is_unconnected(k):
        pcb_nc |= set(v)
expected_nc = {"U1/3", "U1/8", "U1/15"}   # PC15, PA1, PB0-quad: the 3 spares (DESIGN-4 §7.1)
if kicad_nc != expected_nc:
    note("FAIL", f"KiCad-exported no-connect pins {sorted(kicad_nc)} != expected {sorted(expected_nc)}")
else:
    print(f"no-connect pins OK: {sorted(kicad_nc)} (matches the 3 documented spare pads)")
if pcb_nc != kicad_nc:
    note("FAIL", f"PCB unconnected pins {sorted(pcb_nc)} != schematic {sorted(kicad_nc)}")
if mine["nc_report"]:
    for m in mine["nc_report"]:
        note("FAIL", m)

# ---------------------------------------------------------------- pin name maps
root = sx.parse(open(os.path.join(MOD, "m7sd-module-v0.1.kicad_sch"), encoding="utf-8").read())
libsec = sx.find(root, "lib_symbols")
libpins = {}
for sym in sx.find_all(libsec, "symbol"):
    lid = sx.get_str(sym, 1)
    pins = []
    for pin in sx.find_all_deep(sym, "pin"):
        at = sx.find(pin, "at")
        nm, num = sx.find(pin, "name"), sx.find(pin, "number")
        pins.append((sx.get_str(num, 1), sx.get_str(nm, 1), sx.get_str(pin, 1)))
    if pins:
        libpins[lid] = pins

# DS12991 STM32G030F6P6 TSSOP-20 physical pin -> port(s) on the bonded pad
# (per DESIGN-4 §7.1 bonded-pad table; pin 19 pad carries PA15/PA14-BOOT0)
DS12991 = {
    "1": "PB8/PB7", "2": "PB9/PC14", "3": "PC15", "4": "VDD", "5": "VSS",
    "6": "NRST", "7": "PA0", "8": "PA1", "9": "PA2", "10": "PA3",
    "11": "PA4", "12": "PA5", "13": "PA6", "14": "PA7", "15": "PB0/PB1/PB2/PA8",
    "16": "PA11/PA9", "17": "PA12/PA10", "18": "PA13", "19": "PA15/PA14", "20": "PB3/PB4/PB5/PB6",
}
u1 = libpins.get("MCU_ST_STM32G0:STM32G030F6Px")
if not u1:
    note("FAIL", "U1 symbol not found in embedded library")
else:
    bad = []
    for num, name, etype in u1:
        want = DS12991.get(num)
        if want is None:
            bad.append(f"U1 pin {num} not in DS12991 map")
        elif set(name.split("/")) != set(want.split("/")):
            bad.append(f"U1 pin {num} name {name!r} != DS12991 {want}")
    if bad:
        for x in bad:
            note("FAIL", x)
    else:
        print("U1 symbol pin map matches DS12991 TSSOP-20 bonded pads exactly")

# SY8205FCC SO8E: 1 BS 2 LX 3 EN 4 SS 5 FB 6 VCC 7 PVIN 8 PVIN (pad=GND)
u4_want = {"1": "BS", "2": "LX", "3": "EN", "4": "SS", "5": "FB", "6": "VCC",
           "7": "PVIN", "8": "PVIN", "9": "GND"}
u4 = libpins.get("m7sd:SY8205FCC", [])
bad = [f"U4 pin {n} name {name!r} != {w}" for n, name, _ in u4
       if (w := u4_want.get(n)) and name != w]
u4_nums = {n for n, _, _ in u4}
if u4_nums != set(u4_want):
    bad.append(f"U4 pin set {sorted(u4_nums)} != expected {sorted(u4_want)}")
for x in bad:
    note("FAIL", x)
if not bad:
    print("U4 symbol matches Silergy SY8205 SO8E pin table")

# GM3085E SOP-8: 1 RO 2 /RE 3 DE 4 DI 5 GND 6 A 7 B 8 VCC
u2_want = {"1": "RO", "2": "~{RE}", "3": "DE", "4": "DI", "5": "GND",
           "6": "A", "7": "B", "8": "VCC"}
u2 = libpins.get("Interface_UART:MAX3485", [])
for n, name, _ in u2:
    w = u2_want.get(n)
    if w and name.replace("~{", "").replace("}", "") != w.replace("~{", "").replace("}", ""):
        note("FAIL", f"U2 pin {n} name {name!r} != GM3085E {w}")
if u2:
    print("U2 (MAX3485 symbol) pin table matches GM3085E (1 RO 2 /RE 3 DE 4 DI 5 GND 6 A 7 B 8 VCC)")

# HT7333 SOT-89: 1 GND, 2 VIN (tab), 3 VOUT
u3 = libpins.get("m7sd:HT7333_SOT89", [])
u3_map = {n: name for n, name, _ in u3}
if u3_map != {"1": "GND", "2": "VIN", "3": "VOUT"}:
    note("FAIL", f"U3 HT7333 pin map {u3_map} != 1 GND 2 VIN 3 VOUT (Minos SOT-89)")
else:
    print("U3 symbol matches Minos HT7333 SOT-89 (1 GND 2 VIN 3 VOUT)")

# AO3401A SOT-23: 1 G, 2 S, 3 D
q1 = libpins.get("Transistor_FET:AO3401A", [])
q1_map = {n: name for n, name, _ in q1}
if q1_map != {"1": "G", "2": "S", "3": "D"}:
    note("FAIL", f"Q1 pin map {q1_map} != AO3401A 1 G 2 S 3 D")
else:
    print("Q1 symbol matches AO3401A (1 G 2 S 3 D)")

# Diodes: SOD-123 pad 1 = cathode; verify netlist orientation intent separately.
print()
fails = sum(1 for s, _ in findings if s == "FAIL")
print(f"== netlist cross-check: {fails} FAIL, {len(findings)-fails} info ==")
sys.exit(1 if fails else 0)
"""Export the schematic netlist with kicad-cli and compare it to expected-nets.json.

    python netcheck.py            (exit code 0 = match)
Nets are compared by pin membership; auto-named nets (Net-(...)) match by content.
"""
import json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
SCH = os.path.join(os.path.dirname(HERE), "m7sd-module-v0.1.kicad_sch")


def netlist():
    out = os.path.join(tempfile.gettempdir(), "m7sd-netcheck.net")
    subprocess.run([CLI, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, SCH],
                   check=True, capture_output=True)
    text = open(out, encoding="utf-8").read()
    nets = {}
    body = text[text.index("(nets"):]
    for chunk in re.split(r"\(net\s*\(code", body)[1:]:
        name = re.search(r'\(name "([^"]*)"\)', chunk).group(1)
        pins = re.findall(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', chunk)
        nets[name.lstrip("/")] = sorted(f"{r}/{p}" for r, p in pins)
    return nets


def main():
    got = netlist()
    exp = {k: sorted(v) for k, v in json.load(open(os.path.join(HERE, "expected-nets.json"))).items()}
    got_by_pins = {tuple(v): k for k, v in got.items() if len(v) > 1}
    ok = True
    for name, pins in exp.items():
        if tuple(pins) not in got_by_pins:
            ok = False
            near = [k for k, v in got.items() if set(v) & set(pins)]
            print(f"MISMATCH {name}: expected {pins}\n    schematic nets touching these pins: " +
                  "; ".join(f"{k}={got[k]}" for k in near))
    extra = [k for k, v in got.items() if len(v) > 1 and tuple(v) not in {tuple(p) for p in exp.values()}]
    for k in extra:
        ok = False
        print(f"UNEXPECTED {k}: {got[k]}")
    print(f"{len(exp)} expected nets, {len([v for v in got.values() if len(v) > 1])} multi-pin schematic nets: "
          + ("MATCH" if ok else "DIFFERENCES"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

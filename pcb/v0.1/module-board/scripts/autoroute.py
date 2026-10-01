"""Autoroute the signal nets with Freerouting, on top of gen_board.py's output.

    "C:/Program Files/KiCad/10.0/bin/python.exe" autoroute.py [passes]
    "C:/Program Files/KiCad/10.0/bin/python.exe" autoroute.py --finish

--finish locks every existing track and via, then routes only the connections still open.  That
is how DBG_RX was closed on the revision 4b board: the full run left it open, but with nothing
else movable, Freerouting found a path through the space that was left.

Steps: export Specctra DSN -> strip nets that are copper pours (GND, +12V_CHAIN) so the
router never draws them -> add temporary B.Cu keep-outs over the +12V_CHAIN band so no
signal can cut it -> Freerouting (headless, all tries in parallel) -> import the best SES -> save.  The hand-placed power
routing from routes.py is locked, so Freerouting treats it as fixed.
"""
import os, re, subprocess, sys, tempfile
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)          # module-board/: KiCad project + fab/ (scripts live in scripts/)
PCB = os.path.join(PROJ, "m7sd-module-v0.1.kicad_pcb")
JAR = os.path.expanduser(r"~/.kicad-mcp/freerouting-2.1.0.jar")
POUR_NETS = {"GND", "+12V_CHAIN"}
FINISH = "--finish" in sys.argv       # second pass: lock all copper, route only what is still open
SCHEDULE = [int(x) for x in sys.argv[1:] if x.isdigit()] or     ([30, 30, 40, 40] if FINISH else [60, 60, 80, 80, 100, 100, 60, 120])

# B.Cu regions the router must not use (the +12V_CHAIN band + J3 tab), x0, y0, x1, y1
sys.path.insert(0, HERE)
from geom import Y
NO_B_CU = [(x0, Y(y0), x1, Y(y1)) for x0, y0, x1, y1 in
           [(5.6, 23.6, 43.3, 27.5), (6.65, 27.5, 9.95, 36.6),
            (9.95, 27.5, 44.6, 39.7)]]        # band, J3 tab, power zone (buck's B.Cu ground)

# Freerouting cost model: F.Cu is the signal layer, B.Cu is ground with short hops only.
AUTOROUTE_SETTINGS = """
    (autoroute_settings
      (fanout off)
      (autoroute on)
      (postroute on)
      (vias on)
      (via_costs 40)
      (plane_via_costs 5)
      (start_ripup_costs 100)
      (start_pass_no 1)
      (layer_rule F.Cu (active on) (preferred_direction horizontal)
        (preferred_direction_trace_costs 1.0) (against_preferred_direction_trace_costs 1.2))
      (layer_rule B.Cu (active on) (preferred_direction vertical)
        (preferred_direction_trace_costs 4.0) (against_preferred_direction_trace_costs 5.0))
    )"""


def mm(v):
    return pcbnew.FromMM(v)


def keepout_rect(board, x0, y0, x1, y1, layer):
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False); z.SetDoNotAllowZoneFills(False); z.SetDoNotAllowFootprints(False)
    z.SetLayer(layer)
    z.SetZoneName("TMP_AUTOROUTE_KEEPOUT")
    ol = z.Outline(); ol.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        ol.Append(mm(x), mm(y))
    board.Add(z)
    return z


def strip_pour_nets(dsn_text):
    """Remove (net "GND" ...) blocks from the network section and from any class lists."""
    out, i = [], 0
    pat = re.compile(r'\(net\s+("?)(' + "|".join(re.escape(n) for n in POUR_NETS) + r')\1\s')
    while True:
        m = pat.search(dsn_text, i)
        if not m:
            out.append(dsn_text[i:])
            break
        # only strip inside the network section: a (net ...) that owns (pins ...)
        depth, j = 0, m.start()
        while True:
            c = dsn_text[j]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        block = dsn_text[m.start():j + 1]
        if "(pins" in block:
            out.append(dsn_text[i:m.start()])
        else:
            out.append(dsn_text[i:j + 1])
        i = j + 1
    text = "".join(out)
    for n in POUR_NETS:     # class membership lists: (class name net1 "net 2" ...)
        text = re.sub(r'(\(class\s+\S+[^()]*?)\s"?' + re.escape(n) + r'"?(?=[\s)])', r"\1", text)
    return text


def main():
    board = pcbnew.LoadBoard(PCB)
    if FINISH:
        for t in board.GetTracks():
            t.SetLocked(True)
    tmp = [keepout_rect(board, *r, pcbnew.B_Cu) for r in NO_B_CU]
    work = tempfile.mkdtemp(prefix="m7sd-route-")
    dsn, ses = os.path.join(work, "board.dsn"), os.path.join(work, "board.ses")
    assert pcbnew.ExportSpecctraDSN(board, dsn), "DSN export failed"
    text = strip_pour_nets(open(dsn, encoding="utf-8").read())
    j = text.find("    (boundary", text.find("(structure"))     # right after the (layer ...) blocks
    text = text[:j] + AUTOROUTE_SETTINGS.strip("\n") + "\n" + text[j:]
    open(dsn, "w", encoding="utf-8").write(text)
    print("DSN:", dsn)
    # All tries run at once (Freerouting is single-threaded and its result varies run to
    # run), then the fewest-incomplete / fewest-vias result is kept.
    procs = []
    for k, passes in enumerate(SCHEDULE):
        out = os.path.join(work, f"try{k}.ses")
        log = open(os.path.join(work, f"try{k}.log"), "w", encoding="utf-8")
        procs.append((k, passes, out, log, subprocess.Popen(
            ["java", "-jar", JAR, "-de", dsn, "-do", out, "-mp", str(passes), "--gui.enabled=false"],
            stdout=log, stderr=subprocess.STDOUT)))
    best = None
    for k, passes, out, log, pr in procs:
        try:
            pr.wait(timeout=1800)
        except subprocess.TimeoutExpired:
            pr.kill()
        log.close()
        text_log = open(log.name, encoding="utf-8", errors="replace").read()
        m = re.findall(r'"incomplete_count":\s*(\d+)', text_log)
        v = re.findall(r'"vias":\s*\{\s*"total_count":\s*(\d+)', text_log)
        if not m or not os.path.exists(out):
            print(f"  try {k}: no result"); continue
        score = (int(m[-1]), int(v[-1]) if v else 999)
        print(f"  try {k} (-mp {passes}): incomplete {score[0]}, vias {score[1]}")
        if best is None or score < best[0]:
            best = (score, out)
    assert best, "no SES produced"
    import shutil
    shutil.copy(best[1], ses)
    print("best:", best[0])
    assert os.path.exists(ses), "no SES produced"
    for z in tmp:
        board.Remove(z)
    assert pcbnew.ImportSpecctraSES(board, ses), "SES import failed"
    pcbnew.SaveBoard(PCB, board)
    print("routed ->", PCB)


if __name__ == "__main__":
    main()

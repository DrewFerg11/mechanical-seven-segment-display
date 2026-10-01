"""Generate m7sd-module-v0.1.kicad_pcb (50 x 40 mm) from the schematic netlist.

    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_board.py

Deterministic: net classes + design rules (JLC 2-layer), outline, M2 holes, footprint
placement, zones.  Routing is applied afterwards by route_board.py.  Re-running this
script discards all routing.

Board coordinates: mm, origin at the top-left corner of the 50 x 40 outline, +y down.
40 mm, not 35: DESIGN-3 s8.1's escape hatch -- the 35 mm board is ~85% courtyard-full.
Rails grip the two SHORT (35 mm) edges; 3 mm component keep-out along both.
"""
import json, os, subprocess, sys, tempfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sexpr  # noqa: E402

NAME = "m7sd-module-v0.1"
PROJ = os.path.dirname(HERE)          # module-board/: KiCad project + fab/ (scripts live in scripts/)
PCB = os.path.join(PROJ, NAME + ".kicad_pcb")
PRO = os.path.join(PROJ, NAME + ".kicad_pro")
SCH = os.path.join(PROJ, NAME + ".kicad_sch")
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
FPDIR = r"C:/Program Files/KiCad/10.0/share/kicad/footprints"

from geom import W, H, HOLES, Y   # 50 x 45 since revision 4b (geom.py)
RAIL = 3.0
HOLE_D, HOLE_KEEPOUT_D = 2.2, 4.4


def mm(v):
    return pcbnew.FromMM(v)


def V(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


# ============================================================================ project: net classes + rules
NETCLASSES = {
    # name: (track, clearance, via_dia, via_drill, [nets])
    "Chain":  (1.0, 0.3, 0.8, 0.4, ["+12V_CHAIN"]),
    "Ground": (0.5, 0.2, 0.8, 0.4, ["GND"]),
    "Power":  (0.8, 0.25, 0.8, 0.4, ["+12V_FUSED", "+12V_LOCAL", "/BUCK_LX"]),
    "Rail":   (0.5, 0.2, 0.6, 0.3, ["+6V", "+3V3", "/ENC_3V3", "/ESP_5V", "/SERVO_SIG"]),
}


def write_project():
    pro = json.load(open(PRO, encoding="utf-8"))
    ns = pro["net_settings"]
    base = dict(ns["classes"][0])
    base.update(track_width=0.25, clearance=0.2, via_diameter=0.6, via_drill=0.3)
    classes = [base]
    patterns = []
    for i, (name, (tw, cl, vd, vdr, nets)) in enumerate(NETCLASSES.items()):
        c = dict(base)
        c.update(name=name, track_width=tw, clearance=cl, via_diameter=vd, via_drill=vdr, priority=i)
        classes.append(c)
        patterns += [{"netclass": name, "pattern": n} for n in nets]
    ns["classes"] = classes
    ns["netclass_patterns"] = patterns
    ds = pro["board"].setdefault("design_settings", {})
    ds["rules"] = {
        "min_clearance": 0.15, "min_track_width": 0.15, "min_connection": 0.15,
        "min_via_diameter": 0.5, "min_via_annular_width": 0.1, "min_through_hole_diameter": 0.3,
        "min_hole_to_hole": 0.25, "min_hole_clearance": 0.25, "min_copper_edge_clearance": 0.3,
        "min_silk_clearance": 0.0, "min_text_height": 0.8, "min_text_thickness": 0.12,
        "min_microvia_diameter": 0.2, "min_microvia_drill": 0.1, "min_groove_width": 0.0,
        "solder_mask_to_copper_clearance": 0.0, "max_error": 0.005, "use_height_for_length_calcs": True,
        "allow_blind_buried_vias": False, "allow_microvias": False,
    }
    ds["track_widths"] = [0.0, 0.25, 0.4, 0.6, 0.8, 1.0, 1.5, 2.0]
    ds["via_dimensions"] = [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.6, "drill": 0.3},
                            {"diameter": 0.8, "drill": 0.4}]
    ds.setdefault("defaults", {}).update({"board_outline_line_width": 0.05, "copper_line_width": 0.2,
                                          "silk_line_width": 0.12, "silk_text_size_h": 0.8,
                                          "silk_text_size_v": 0.8, "silk_text_thickness": 0.12})
    json.dump(pro, open(PRO, "w", encoding="utf-8"), indent=2)


# ============================================================================ placement table
# ref: (x, y, rotation_deg, side, anchor)   anchor = pad number placed exactly at (x, y), else footprint origin
# rotation: KiCad convention (counter-clockwise on screen).  Pads of 1xN headers run +y at 0 deg.
PLACE = {}


def place(ref, x, y, rot=0, side="F", anchor=None):
    PLACE[ref] = (x, Y(y), rot, side, anchor)      # Y(): 40 mm frame -> 45 mm board


def place_abs(ref, x, y, rot=0, side="F", anchor=None):
    PLACE[ref] = (x, y, rot, side, anchor)         # absolute 45 mm-board coordinates (the new gap)


# --- chain connectors: pin 1 (12V) at the BOTTOM, both in the same rotation --------------------
J_PIN_Y = [25.42, 21.46, 17.5, 13.54, 9.58]          # pads 1..5
J1_X, J2_X = 7.35, 41.56
place("J1", J1_X, J_PIN_Y[0], 90, anchor="1")
place("J2", J2_X, J_PIN_Y[0], 90, anchor="1")

exec(open(os.path.join(HERE, "placement.py"), encoding="utf-8").read())


# ============================================================================ build
def load_fp(fpid):
    lib, name = fpid.split(":")
    m = pcbnew.FootprintLoad(f"{FPDIR}/{lib}.pretty", name)
    assert m is not None, fpid
    m.SetFPID(pcbnew.LIB_ID(lib, name))
    return m


def build():
    net_file = os.path.join(tempfile.gettempdir(), "m7sd-board.net")
    subprocess.run([CLI, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", net_file, SCH],
                   check=True, capture_output=True)
    comps, nets = sexpr.read_netlist(net_file)

    write_project()
    # load every footprint BEFORE LoadBoard: pcbnew.FootprintLoad breaks (SWIG plugin handle)
    # once a populated board has been loaded in the same process
    fp_cache = {ref: load_fp(c["footprint"]) for ref, c in comps.items()}
    # fresh BOARD (not LoadBoard): loading the populated board breaks SWIG typing in-process
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)
    tb = board.GetTitleBlock()
    tb.SetTitle("M7SD Module Board v0.1"); tb.SetRevision("0.1"); tb.SetDate("2026-09-29")
    tb.SetCompany("Mechanical Seven Segment Display"); tb.SetComment(0, "Generated by scripts/gen_board.py per design/DESIGN-4.md")

    netinfo = {}
    for name in sorted(nets):
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    pin_net = {(r, p): n for n, pins in nets.items() for r, p in pins}

    missing = sorted(set(comps) - set(PLACE))
    assert not missing, f"unplaced: {missing}"
    for ref, c in sorted(comps.items()):
        m = fp_cache[ref]
        m.SetReference(ref)
        m.SetValue(c["value"])
        for k, v in c["fields"].items():
            if k in ("Footprint", "Datasheet", "Description") or not v:
                continue
            m.SetField(k, v)
            m.GetField(k).SetVisible(False)
        m.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        if c["dnp"]:
            m.SetDNP(True)            # DNP alone keeps it off BOM/CPL; attributes match the symbol
        for pad in m.Pads():
            n = pin_net.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(netinfo[n])
        x, y, rot, side, anchor = PLACE[ref]
        board.Add(m)
        m.SetPosition(V(0, 0))
        m.SetOrientationDegrees(rot)
        if side == "B":
            m.Flip(V(0, 0), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        if anchor is not None:
            p = [pd for pd in m.Pads() if pd.GetNumber() == anchor][0].GetPosition()
            m.SetPosition(pcbnew.VECTOR2I(mm(x) - p.x, mm(y) - p.y))
        else:
            m.SetPosition(V(x, y))
        # value text on fab only; reference stays on silk
        m.Value().SetLayer(pcbnew.B_Fab if side == "B" else pcbnew.F_Fab)

    # ---- outline + holes
    def seg(a, b, layer=pcbnew.Edge_Cuts, w=0.05):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(V(*a)); s.SetEnd(V(*b)); s.SetLayer(layer); s.SetWidth(mm(w))
        board.Add(s)
    corners = [(0, 0), (W, 0), (W, H), (0, H)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        seg(a, b)
    for hx, hy in HOLES:
        c = pcbnew.PCB_SHAPE(board)
        c.SetShape(pcbnew.SHAPE_T_CIRCLE)
        c.SetCenter(V(hx, hy)); c.SetEnd(V(hx + HOLE_D / 2, hy))
        c.SetLayer(pcbnew.Edge_Cuts); c.SetWidth(mm(0.05))
        board.Add(c)
        keepout_circle(board, hx, hy, HOLE_KEEPOUT_D / 2)
    # rail keep-out drawn on User.Comments for reference
    for x0 in (0.0, W - RAIL):
        for a, b in (((x0, 0), (x0 + RAIL, 0)), ((x0 + RAIL, 0), (x0 + RAIL, H)),
                     ((x0 + RAIL, H), (x0, H)), ((x0, H), (x0, 0))):
            seg(a, b, pcbnew.Cmts_User, 0.1)

    exec(open(os.path.join(HERE, "zones.py"), encoding="utf-8").read(), {"board": board, "pcbnew": pcbnew,
         "V": V, "mm": mm, "netinfo": netinfo, "W": W, "H": H, "Y": Y})
    exec(open(os.path.join(HERE, "routes.py"), encoding="utf-8").read(), {"board": board, "pcbnew": pcbnew,
         "V": V, "mm": mm, "netinfo": netinfo, "Y": Y})
    board.GetDesignSettings().SetAuxOrigin(V(0, 0))
    board.GetDesignSettings().SetGridOrigin(V(0, 0))
    pcbnew.SaveBoard(PCB, board)
    write_project()          # SaveBoard may rewrite the .kicad_pro from defaults; restore ours
    return board


def keepout_circle(board, cx, cy, r, n=32):
    import math
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowPads(True)
    z.SetDoNotAllowZoneFills(True); z.SetDoNotAllowFootprints(True)
    ls = pcbnew.LSET(); ls.AddLayer(pcbnew.F_Cu); ls.AddLayer(pcbnew.B_Cu)
    z.SetLayerSet(ls)
    ol = z.Outline(); ol.NewOutline()
    for i in range(n):
        a = 2 * math.pi * i / n
        ol.Append(mm(cx + r * math.cos(a)), mm(cy + r * math.sin(a)))
    board.Add(z)


if __name__ == "__main__":
    b = build()
    print("wrote", PCB, len(b.GetFootprints()), "footprints")

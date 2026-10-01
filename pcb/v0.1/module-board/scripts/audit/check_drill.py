"""Parse the JLC drill file (Excellon) and cross-check every hole against the
board file: count, tool sizes, and positions.  Also counts holes inside U4's
exposed-pad rect (thermal vias)."""

import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.normpath(os.path.join(HERE, "..", ".."))     # module-board/ (audit lives in scripts/audit)

def parse_excellon(path):
    tools = {}       # tool code -> dia
    holes = []       # (x, y, dia)
    current = None
    units_scale = 1.0
    fmt = (2, 4)     # integer/decimal digits guess
    in_header = True
    for raw in open(path, encoding="utf-8", errors="replace"):
        line = raw.strip()
        if not line:
            continue
        if line.startswith(";"):
            continue
        if line.startswith("M95") or line.startswith("G90"):
            continue
        if line == "METRIC":
            units_scale = 1.0
            if "LZ" in line or "TZ" in line:
                pass
            continue
        if line == "INCH":
            units_scale = 25.4
            continue
        m = re.match(r"(?:FMAT,2(?:,INCH|,METRIC)?)?$", line)
        if line.startswith("%"):
            continue
        m = re.match(r"T(\d+)[C=]([\d.]+)", line)
        if m:
            tools["T" + m.group(1)] = float(m.group(2)) * units_scale
            in_header = False
            continue
        if re.match(r"T\d+$", line):
            current = line
            continue
        m = re.match(r"X([-\d.]+)Y([-\d.]+)", line)
        if m:
            xs, ys = m.group(1), m.group(2)
            if "." in xs:
                x, y = float(xs), float(ys)
            else:
                # fixed zero-terminated format
                xi, di = fmt
                x = int(xs) / (10 ** di)
                y = int(ys) / (10 ** di)
            holes.append((x, y, tools[current]))
            continue
        if line in ("M30",):
            break
        # detect format spec in header
        m = re.search(r";\s*FORMAT\s*=\s*(\d).(\d)", line)
        if m:
            fmt = (int(m.group(1)), int(m.group(2)))
    return tools, holes


def main():
    path = os.path.join(MOD, "fab", "gerbers", "m7sd-module-v0.1.drl")
    tools, holes = parse_excellon(path)
    print(f"tools: {sorted(tools.items(), key=lambda kv: kv[1])}")
    print(f"total holes: {len(holes)}")
    from collections import Counter
    print("holes per size:", dict(sorted(Counter(round(h[2], 3) for h in holes).items())))

    # NB: KiCad Excellon + Gerber export use y = -board_y (y-up), verified
    # against the F_Cu gerber flash for J1.1 (7.35, 30.42) -> Y-30.42.
    holes_board_frame = [(h[0], -h[1], h[2]) for h in holes]

    # U4 EP area: pad 9 at (29.5, 38), 2.514 x 3.2
    ep = [h for h in holes_board_frame if abs(h[0] - 29.5) <= 1.257 + 0.35 and abs(h[1] - 38.0) <= 1.6 + 0.35]
    print(f"\nholes inside U4 EP (+0.35mm): {len(ep)}")
    for h in ep:
        print(f"   ({h[0]:.3f}, {h[1]:.3f}) d={h[2]}")

    # compare against board vias + pad drills
    sys.path.insert(0, HERE)
    import pcb_parse as PP
    b = PP.load(os.path.join(MOD, "m7sd-module-v0.1.kicad_pcb"))
    board_holes = []
    for v in b.vias:
        board_holes.append((v.x, v.y, v.drill))
    for f in b.footprints:
        for p in f.pads:
            if p.drill:
                board_holes.append((p.x, p.y, p.drill))
    print(f"\nboard file holes: {len(board_holes)}  drill file holes: {len(holes_board_frame)}")

    def key(h):
        return (round(h[0], 2), round(h[1], 2), round(h[2], 2))
    # tolerance match: KiCad's Excellon export rounds to 3 decimals (um)
    def unmatched(a_list, b_list):
        used = [False] * len(b_list)
        miss = []
        for ha in a_list:
            best, bd = -1, 1e9
            for i, hb in enumerate(b_list):
                if used[i]:
                    continue
                d = abs(ha[0] - hb[0]) + abs(ha[1] - hb[1]) + abs(ha[2] - hb[2])
                if d < bd:
                    best, bd = i, d
            if best >= 0 and bd < 0.011:
                used[best] = True
            else:
                miss.append(ha)
        return miss
    only_board = unmatched(board_holes, holes_board_frame)
    only_drill = unmatched(holes_board_frame, board_holes)
    print(f"holes in board but not drill file: {len(only_board)}")
    for k in only_board[:10]:
        print("   ", tuple(round(v, 3) for v in k))
    print(f"holes in drill file but not board: {len(only_drill)}")
    for k in only_drill[:10]:
        print("   ", tuple(round(v, 3) for v in k))
    return 0 if not (only_board or only_drill) else 1


if __name__ == "__main__":
    main()
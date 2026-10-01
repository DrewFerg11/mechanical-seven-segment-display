# Hand-placed power routing, exec'd by gen_board.py (board, pcbnew, V, mm, netinfo in scope).
# Everything else is autorouted (autoroute.py); GND is the two pours plus stitching vias.
# Coordinates: see placement.py.  F = F.Cu, B = B.Cu.

F, B = pcbnew.F_Cu, pcbnew.B_Cu


def trk(net, pts, w, layer=F, abs_=False):
    if not abs_:
        pts = [(x, Y(y)) for x, y in pts]            # 40 mm frame -> 45 mm board (geom.py)
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(V(x0, y0)); t.SetEnd(V(x1, y1))
        t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(netinfo[net])
        t.SetLocked(True)
        board.Add(t)


def via(net, x, y, d=0.8, drill=0.4, abs_=False):
    y = y if abs_ else Y(y)
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(V(x, y)); v.SetWidth(mm(d)); v.SetDrill(mm(drill))
    v.SetNet(netinfo[net]); v.SetLocked(True)
    board.Add(v)


# ---- +12V_CHAIN tap for the local branch: F1.1 -> F.Cu stub -> 2 vias into the B.Cu band (2.2 A at +10 C vs 1.44 A stall draw)
trk("+12V_CHAIN", [(19.2, 28.3), (19.2, 26.4)], 1.6)
for x, y in ((18.75, 26.4), (19.65, 26.4)):
    via("+12V_CHAIN", x, y)

# ---- +12V_FUSED: F1.2 -> Q1 drain
trk("+12V_FUSED", [(18.35, 32.64), (18.35, 34.56)], 0.8)

# ---- +12V_LOCAL trunk: Q1 source -> D2 (TVS) -> TP1 -> C7 (+) -> U4 PVIN (pins 7, 8)
L12 = "+12V_LOCAL"
trk(L12, [(19.3, 36.44), (19.3, 36.3), (26.6, 36.3), (27.02, 36.72)], 0.8)
trk(L12, [(22.2, 35.0), (22.2, 36.3)], 0.8)                 # D2 cathode
trk(L12, [(20.4, 36.3), (20.4, 38.3)], 0.5)                 # DZ1 cathode (Q1 V_GS clamp)
via(L12, 23.0, 36.3, 0.6, 0.3)                              # TP1 (bottom-side pad)
trk(L12, [(27.02, 36.6), (27.02, 34.91)], 0.6)              # C7+ -> PVIN pin 8
trk(L12, [(26.4, 34.91), (26.4, 33.63)], 0.4)               # PVIN 8 <-> 7
# EN (pin 3, far side of the package) and C8 (+) via a short B.Cu jumper
via(L12, 26.0, 36.3, 0.6, 0.3)
trk(L12, [(26.0, 36.3), (33.45, 36.3), (33.45, 30.2), (32.7, 29.55)], 0.4, B)
via(L12, 33.45, 32.37, 0.6, 0.3)
trk(L12, [(33.45, 32.37), (32.5, 32.37)], 0.3)              # -> EN
via(L12, 32.7, 29.55, 0.6, 0.3)
trk(L12, [(32.7, 29.55), (31.9, 29.55)], 0.4)               # -> C8 (+)

# ---- U4 exposed pad: 6 x 0.3 mm thermal vias to the B.Cu GND plane (JLC 2-layer min drill 0.3)
for dx in (-0.55, 0.55):
    for dy in (-1.0, 0.0, 1.0):
        via("GND", 29.5 + dx, 33.0 + dy, 0.6, 0.3)

# ---- buck switching node and friends
trk("/BUCK_LX", [(32.4, 33.63), (37.0, 33.63)], 1.0)         # U4 LX -> C14 -> L1
trk("/BUCK_BS", [(32.4, 34.91), (32.9, 35.08), (34.3, 35.08)], 0.4)
trk("/BUCK_SS", [(32.4, 31.09), (33.2, 31.09), (33.8, 30.45), (34.3, 30.45)], 0.3)
trk("/BUCK_VCC", [(26.3, 32.37), (25.6, 32.0), (25.0, 32.0)], 0.3)
trk("/BUCK_FB", [(26.6, 30.9), (26.6, 29.7)], 0.3)            # FB pin -> R8
trk("/BUCK_FB", [(25.0, 30.32), (26.6, 30.32)], 0.3)          # R7 -> node
trk("/BUCK_FB", [(25.57, 26.8), (25.7, 27.3), (25.7, 30.32)], 0.25)  # C17 -> node

# ---- +6V trunk: L1 -> C9, C10, C1 (+) and up the strip under J2's body to J_SERVO
P6 = "+6V"
trk(P6, [(41.4, 34.4), (44.05, 34.4)], 1.2)                 # -> C9 (+)
trk(P6, [(41.4, 35.0), (41.4, 38.4)], 1.2)                  # -> C10 (+)
trk(P6, [(41.4, 31.0), (41.4, 28.9), (34.1, 28.9), (34.1, 24.0)], 1.2)   # -> C1 (+)
trk(P6, [(41.4, 28.9), (44.0, 28.9), (44.0, 7.4)], 1.2)     # 7.4: top end stays in the top strip
via(P6, 44.0, 28.9, 0.8, 0.4)                               # TP2 (bottom-side pad)
for y in (7.4, 6.6):
    via(P6, 44.0, y)
via(P6, 43.2, 7.0)
# top run on B.Cu so the signals leaving the top strip can cross it on F.Cu
trk(P6, [(44.0, 7.35), (33.4, 7.35), (32.64, 6.6), (32.64, 5.6)], 1.2, B)

# ---- +6V branch west along the band: C12/U3 tab, C17/R7 (FB sense), D3 (ESP feed)
trk(P6, [(34.1, 25.3), (22.5, 25.3), (21.8, 24.6), (17.7, 24.6), (17.1, 25.0)], 0.6)
trk(P6, [(24.9, 25.3), (24.9, 23.13)], 0.6)                 # C12 (+)
trk(P6, [(24.6, 22.6), (23.3, 22.4)], 0.6)                  # C12 -> U3 tab (VIN)
trk(P6, [(24.3, 25.3), (24.02, 25.93)], 0.4)                # C17 (+6V side)
trk(P6, [(24.02, 26.87), (24.02, 27.6), (24.55, 28.28)], 0.3)   # R7 (+6V side)

# ---- ESP_5V: D3 cathode -> J_ESP pin 1
trk("/ESP_5V", [(17.1, 21.6), (15.9, 20.4), (14.5, 19.46)], 0.5)

# ---- +3V3 at the LDO: U3 VOUT -> C13 -> C6
trk("+3V3", [(19.0, 23.4), (15.1, 23.57), (14.6, 23.57)], 0.4)
trk("+3V3", [(14.6, 23.57), (14.6, 25.12)], 0.4)

# ---- ENUM_OUT_RAW: R11 -> J2.5 straight
trk("/ENUM_OUT_RAW", [(36.52, 9.6), (41.56, 9.58)], 0.3)

# ---- Q1 gate: Q1.G <-> DZ1 anode on F.Cu, R5 via a short B.Cu jumper
QG = "/Q1_GATE"
trk(QG, [(17.4, 37.0), (17.1, 37.6), (17.1, 38.4)], 0.3)
via(QG, 16.5, 37.7, 0.6, 0.3)
trk(QG, [(16.5, 37.7), (17.1, 37.7)], 0.3)
trk(QG, [(16.5, 37.7), (21.45, 37.85)], 0.3, B)
via(QG, 21.45, 37.85, 0.6, 0.3)
trk(QG, [(21.45, 37.85), (21.88, 38.4), (21.88, 39.2)], 0.3)

# ---- RS-485 A/B: a tight B.Cu pair along the BOTTOM of the logic zone (below U1/U2), so the
#      back layer under the MCU stays free for escapes and ground.  B = upper line (y 20.75),
#      A = lower line (y 21.25).  J_ESP taps J1's A/B pins on F.Cu under J1's body.
A, Bn = "/RS485_A", "/RS485_B"
trk(A, [(7.35, 17.5), (9.2, 17.5), (12.3, 14.4), (14.5, 14.38)], 0.25)          # J1.3 -> J_ESP.3 (F)
trk(Bn, [(7.35, 13.54), (9.2, 13.54), (10.9, 11.84), (14.5, 11.84)], 0.25)      # J1.4 -> J_ESP.4 (F)
trk(Bn, [(7.35, 13.54), (10.4, 13.54), (10.4, 20.75), (36.8, 20.75), (36.8, 13.54)], 0.25, B)
trk(Bn, [(35.5, 13.54), (41.56, 13.54)], 0.25, B)                            # JP1.2 -> J2.4
trk(Bn, [(33.3, 14.56), (34.2, 14.1), (35.0, 13.8)], 0.25)                   # U2.7 -> JP1.2 (F)
trk(A, [(7.35, 17.5), (9.6, 17.5), (9.6, 21.25), (38.0, 21.25), (38.0, 17.5), (41.56, 17.5)], 0.25, B)
trk(A, [(33.3, 15.84), (33.9, 16.4), (33.9, 18.2), (34.4, 18.7), (34.68, 18.9)], 0.25)   # U2.6 -> R3.1 (F)
trk(A, [(34.68, 18.9), (34.68, 21.95)], 0.25)                                # R3.1 -> via below the pair
via(A, 34.68, 21.95, 0.6, 0.3)
trk(A, [(34.68, 21.95), (34.68, 21.25)], 0.25, B)

# ---- +3V3 backbone: LDO -> left channel (beside J_ESP) -> C2 -> U1 VDD; B.Cu run to U2/C4; drop to FB1
V3 = "+3V3"
trk(V3, [(18.7, 23.4), (18.15, 23.4), (18.15, 20.9), (16.0, 18.75), (16.0, 14.2), (16.9, 13.72)], 0.4)
via(V3, 18.15, 23.0, 0.6, 0.3)                              # TP3 (bottom-side pad)
trk(V3, [(17.4, 14.0), (18.3, 14.22)], 0.25)                # C2 -> U1 pin 4 (VDD)
# Revision 4b: the B.Cu run sits at y 10.6 (absolute), in the empty 5 mm strip, not under the
# R12/R6/R9/C4/R11 row.  The back layer between it and U1 is then free, so signals from the top
# connectors can pass under the resistor row; the router left NRST/ENC_SCL open until this moved.
BB = 10.6                                                   # absolute y of the B.Cu backbone
trk(V3, [(17.11, Y(13.72)), (17.23, Y(13.6)), (17.23, BB)], 0.5, abs_=True)
via(V3, 17.23, BB, 0.6, 0.3, abs_=True)
trk(V3, [(17.23, BB), (32.77, BB)], 0.5, B, abs_=True)
via(V3, 32.77, BB, 0.6, 0.3, abs_=True)
trk(V3, [(32.77, BB), (32.77, Y(12.89)), (32.38, Y(13.29))], 0.5, abs_=True)   # -> U2 VCC
trk(V3, [(32.77, 10.9), (33.17, 10.9)], 0.5)                                          # -> C4
trk(V3, [(24.1, 2.62), (24.1, 3.5)], 0.3)                   # FB1 (+3V3 side) -> via
via(V3, 24.1, 3.5, 0.55, 0.3)
trk(V3, [(24.1, 3.5), (24.1, BB)], 0.4, B, abs_=True)

# ---- ENUM_IN: R12/R6 -> straight down under U1's body to pin 7 (pre-routed: the autorouter
#      otherwise boxes pin 7 in between C2 and the +3V3 backbone)
trk("/ENUM_IN", [(20.12, 9.6), (21.68, 9.6)], 0.25)
trk("/ENUM_IN", [(21.3, 9.6), (21.3, 15.8), (20.92, 16.18), (19.68, 16.18)], 0.2)

# ---- top strip, region A (between J_ENC and J_DBG): encoder supply filter, LED, NRST cap
E3 = "/ENC_3V3"
trk(E3, [(19.4, 4.4), (25.75, 4.38)], 0.4)                  # J_ENC.1 -> C11b, R1, R2 (row 2 tops)
trk(E3, [(19.0, 3.3), (20.9, 1.6), (21.4, 1.02), (24.1, 0.97)], 0.4)   # -> C11a, FB1 (row 1 tops)
# D1/R4 (LED) and C3 (NRST) moved out of region A into the 5 mm gap (revision 4b); only the
# LED anode link is pre-routed, the router takes LED and NRST.
trk("/LED_A", [(39.32, 10.0), (40.81, 10.0)], 0.25, abs_=True)   # R4.2 -> D1 anode

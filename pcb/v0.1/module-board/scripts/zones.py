# Copper zones, exec'd by gen_board.py with board, pcbnew, V, mm, netinfo, W, H in scope.
#
#  * +12V_CHAIN pass-through: B.Cu band along the chain pin-1 row (J1.1 <-> J2.1), tab to J3.1.
#    Carries up to 6.6 A (7.2 A transient) on the first hop; single-feed.  Priority 2.
#  * GND: both layers, whole board.  Priority 0.  Pads of the chain connectors connect solid.

EDGE = 0.35          # copper-to-edge margin (rule is 0.3)


def poly_zone(net, layer, pts, priority=0, clearance=0.25, min_w=0.2, thermal_gap=0.3, spoke=0.5,
              solid=False, name=""):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(netinfo[net])
    z.SetAssignedPriority(priority)
    z.SetLocalClearance(mm(clearance))
    z.SetMinThickness(mm(min_w))
    z.SetThermalReliefGap(mm(thermal_gap))
    z.SetThermalReliefSpokeWidth(mm(spoke))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    if name:
        z.SetZoneName(name)
    ol = z.Outline()
    ol.NewOutline()
    for x, y in pts:
        ol.Append(mm(x), mm(y))
    board.Add(z)
    return z


full = [(EDGE, EDGE), (W - EDGE, EDGE), (W - EDGE, H - EDGE), (EDGE, H - EDGE)]
poly_zone("GND", pcbnew.F_Cu, full, 0, name="GND_TOP")
poly_zone("GND", pcbnew.B_Cu, full, 0, name="GND_BOT")

# +12V_CHAIN pass-through along the pin-1 row, with a tab down to J_PSU pin 1.
BAND = [(x, Y(y)) for x, y in [
    (5.9, 23.9), (43.0, 23.9), (43.0, 27.2),
    (9.65, 27.2), (9.65, 36.3), (6.95, 36.3), (6.95, 27.2), (5.9, 27.2),
]]
poly_zone("+12V_CHAIN", pcbnew.B_Cu, BAND, 2, clearance=0.3, solid=True, name="12V_CHAIN_BAND")

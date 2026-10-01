# Run-specific clean-up for the routing that was kept (50 x 45 layout, revision 4b).  Freerouting re-laid a few pre-routed segments and left short duplicates whose ends
# land mid-segment on the originals (DRC "track has unconnected end").  Each is removed by
# the point where it ends (any track with an end there goes); DRC afterwards must still
# report 0 unconnected items.
# exec'd by fixups.py with b, pcbnew, mm in scope.

DUPLICATES = [                       # (net, (x, y) of either end), mm -- filled per routing run
    ("+6V", (24.9, 29.215)),         # copy of the locked C12 (+) run
    ("+6V", (24.9, 29.758)),
    ("+6V", (24.674, 29.984)),
    ("+6V", (23.95, 27.5)),          # copy of the locked C12 -> U3 tab link
    ("+6V", (24.725, 27.5)),
    ("/ENC_3V3", (23.275, 0.985)),   # copy of the locked row-1 run into FB1
    ("/RS485_B", (35.09, 18.95)),    # copy of the locked U2.7 -> JP1.2 link
    ("+12V_LOCAL", (20.358, 41.821)),  # copy of the locked DZ1 cathode link
    ("/ENUM_OUT_RAW", (39.04, 14.59)),  # copy of the locked R11 -> J2.5 run
    # 0.8 mm router copies alongside the locked 1.0 mm LX run (U4.2 -> C14.2 -> L1.1 is complete
    # without them; C14.2 sits on the 1.0 mm trace).  Removed so LX is 1.0 mm throughout.
    ("/BUCK_LX", (34.39, 38.635)),
    ("/BUCK_LX", (34.605, 38.63)),
    ("/BUCK_LX", (35.943, 38.63)),
    ("/BUCK_LX", (36.673, 37.9)),
]
gone = 0
removed = set()
all_tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
for net, (x, y) in DUPLICATES:
    for i, t in enumerate(all_tracks):
        if i in removed or t.GetNetname() != net:
            continue
        for e in (t.GetStart(), t.GetEnd()):
            if abs(pcbnew.ToMM(e.x) - x) < 0.02 and abs(pcbnew.ToMM(e.y) - y) < 0.02:
                b.Remove(t); removed.add(i); gone += 1
                break
print("removed", gone, "duplicate stubs")

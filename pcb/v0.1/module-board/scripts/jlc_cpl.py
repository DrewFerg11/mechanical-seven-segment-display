"""JLC placement-file (CPL) conventions, shared by outputs.py and audit/check_bomcpl.py.

KiCad and JLC disagree in two ways, both seen in JLC's PCBA preview on 2026-09-30:

1. Rotation: JLC's 3D library models are not oriented like KiCad's footprints for some
   packages.  The corrections below were read off JLC's own preview (its pin-1 dot vs. our
   silkscreen pin-1 mark), per part, because the community rotation tables disagreed with the
   preview for C1 (CP_Elec) and Q1 (SOT-23):
     U1 TSSOP-20, U2 SOIC-8, U4 SOIC-8-EP   model was 90 deg off   -> +270
     U3 SOT-89, Q1 SOT-23                   model was 180 deg off  -> +180
     J5, J7, JP1 straight pin headers       model ran across the pad row -> +270 (no polarity)
     C1, D1-D3, DZ1, passives, J1/J2/J6     matched -> no correction
   Always re-check in the preview after uploading: a wrong correction is worse than none.
2. Position: for through-hole parts KiCad's footprint origin is pin 1, but JLC centres its
   model on the CPL point.  THT parts therefore report the centre of their pad pattern.
"""

JLC_ROT = {
    "U1": 270, "U2": 270, "U4": 270,
    "U3": 180, "Q1": 180,
    "J5": 270, "J7": 270, "JP1": 270,
}


def place(ref, origin, rot, pads):
    """CPL position and rotation for one part.

    origin: footprint origin (x, y) in board mm, y down.  rot: KiCad angle, degrees.
    pads:   iterable of (x, y, is_tht) for the numbered pads.
    Returns (x, y, rot) in board mm (the caller negates y for the CPL file)."""
    tht = [(x, y) for x, y, t in pads if t]
    if tht:
        xs, ys = [p[0] for p in tht], [p[1] for p in tht]
        x, y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    else:
        x, y = origin
    return x, y, (rot + JLC_ROT.get(ref, 0)) % 360

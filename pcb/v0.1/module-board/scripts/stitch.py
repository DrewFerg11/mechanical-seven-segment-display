"""Add GND vias: one beside every SMD GND pad (tied in with a short track), then a stitching
grid wherever both layers are free GND copper.  Refills zones and saves.

    "C:/Program Files/KiCad/10.0/bin/python.exe" stitch.py

Every candidate is checked against pads, tracks, vias, the +12V_CHAIN band, the M2 hole
keep-outs and the board edge, so the vias it places are DRC-clean by construction.
"""
import math, os, sys
import pcbnew

PADS_ONLY = "--pads-only" in sys.argv     # before autorouting: fan-out vias only, locked

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(os.path.dirname(HERE), "m7sd-module-v0.1.kicad_pcb")
import sys as _s; _s.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geom import W, H, HOLES, Y
VIA_D, VIA_DRILL = 0.6, 0.3
CLR = 0.25          # to other-net copper (GND class is 0.2; keep a margin)
GRID_CLR = 0.55     # stitching-grid vias sit well inside pour
GRID = 2.5
TIE_W = 0.4


def mm(v):
    return pcbnew.FromMM(v)


def tomm(v):
    return pcbnew.ToMM(v)


b = pcbnew.LoadBoard(PCB)
gnd = b.FindNet("GND")
F, B = pcbnew.F_Cu, pcbnew.B_Cu

# ---------------------------------------------------------------- obstacle model (other nets)
pads = []            # (layerset, poly, netcode)
for fp in b.GetFootprints():
    for p in fp.Pads():
        for L in (F, B):
            if p.IsOnLayer(L):
                pads.append((L, p.GetEffectivePolygon(L), p.GetNetCode(), p))
tracks = []          # (layer, x0,y0,x1,y1, halfwidth, netcode)
vias = []            # (x, y, r, netcode)
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        vias.append((tomm(t.GetPosition().x), tomm(t.GetPosition().y), tomm(t.GetWidth(F)) / 2, t.GetNetCode()))
    else:
        tracks.append((t.GetLayer(), tomm(t.GetStart().x), tomm(t.GetStart().y), tomm(t.GetEnd().x),
                       tomm(t.GetEnd().y), tomm(t.GetWidth()) / 2, t.GetNetCode()))
band = [z for z in b.Zones() if z.GetZoneName() == "12V_CHAIN_BAND"][0]
keepouts = [z for z in b.Zones() if z.GetIsRuleArea()]


def seg_dist(px, py, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - x0) * dx + (py - y0) * dy) / L2))
    return math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))


def circle_ok(x, y, r, clr, layers=(F, B), ignore_pad=None):
    if x - r < 0.3 + 0.05 or y - r < 0.35 or x + r > W - 0.35 or y + r > H - 0.35:
        return False
    for hx, hy in HOLES:
        if math.hypot(x - hx, y - hy) < 2.2 + r + 0.05:
            return False
    pt = pcbnew.VECTOR2I(mm(x), mm(y))
    for L, poly, nc, pad in pads:
        if L in layers and nc != gnd.GetNetCode():
            if poly.Collide(pt, mm(r + clr)):
                return False
        if L in layers and pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and pad is not ignore_pad:
            # never drill next to a plated hole
            if math.hypot(x - tomm(pad.GetPosition().x), y - tomm(pad.GetPosition().y)) < \
                    tomm(pad.GetDrillSize().x) / 2 + VIA_DRILL / 2 + 0.3:
                return False
    for L, x0, y0, x1, y1, hw, nc in tracks:
        if L in layers and nc != gnd.GetNetCode() and seg_dist(x, y, x0, y0, x1, y1) < r + hw + clr:
            return False
    for vx, vy, vr, nc in vias:
        d = math.hypot(x - vx, y - vy)
        if nc != gnd.GetNetCode() and d < r + vr + clr:
            return False
        if d < r + vr + 0.25:                       # hole-to-hole margin, any net
            return False
    if B in layers and band.Outline().Collide(pt, mm(r + 0.3)):
        return False
    for z in keepouts:
        if z.Outline().Collide(pt, mm(r)):
            return False
    return True


def seg_ok(x0, y0, x1, y1, hw, clr, layer, own_pad):
    n = max(2, int(math.hypot(x1 - x0, y1 - y0) / 0.1))
    for i in range(n + 1):
        x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
        pt = pcbnew.VECTOR2I(mm(x), mm(y))
        for L, poly, nc, pad in pads:
            if L == layer and nc != gnd.GetNetCode() and poly.Collide(pt, mm(hw + clr)):
                return False
        for L, a0, b0, a1, b1, thw, nc in tracks:
            if L == layer and nc != gnd.GetNetCode() and seg_dist(x, y, a0, b0, a1, b1) < hw + thw + clr:
                return False
        for vx, vy, vr, nc in vias:
            if nc != gnd.GetNetCode() and math.hypot(x - vx, y - vy) < hw + vr + clr:
                return False
    return True


def add_via(x, y):
    v = pcbnew.PCB_VIA(b)
    v.SetLocked(PADS_ONLY)
    v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    v.SetWidth(mm(VIA_D)); v.SetDrill(mm(VIA_DRILL)); v.SetNet(gnd)
    b.Add(v)
    vias.append((x, y, VIA_D / 2, gnd.GetNetCode()))


def add_track(x0, y0, x1, y1):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(mm(x0), mm(y0))); t.SetEnd(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    t.SetWidth(mm(TIE_W)); t.SetLayer(F); t.SetNet(gnd)
    t.SetLocked(PADS_ONLY)
    b.Add(t)
    tracks.append((F, x0, y0, x1, y1, TIE_W / 2, gnd.GetNetCode()))


# remove vias/ties from a previous run (GND items this script made; routes.py's are named by position)
if PADS_ONLY:
    for t in list(b.GetTracks()):
        if t.GetNetCode() == gnd.GetNetCode() and t.GetClass() == "PCB_VIA" and t.GetWidth(F) == mm(VIA_D)                 and t.GetDrill() == mm(VIA_DRILL) and not (28.5 < tomm(t.GetPosition().x) < 30.5
                                                           and Y(31.5) < tomm(t.GetPosition().y) < Y(34.5)):   # keep U4's 6 EP vias (routes.py)
            b.Remove(t)
    for t in list(b.GetTracks()):
        if t.GetNetCode() == gnd.GetNetCode() and t.GetClass() == "PCB_TRACK":
            b.Remove(t)
tracks = [t for t in tracks if t[6] != gnd.GetNetCode()]
vias = [v for v in vias if v[3] != gnd.GetNetCode() or True]
vias = [(tomm(t.GetPosition().x), tomm(t.GetPosition().y), tomm(t.GetWidth(F)) / 2, t.GetNetCode())
        for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]

# ---------------------------------------------------------------- 1. a via beside every SMD GND pad
placed_pad, failed = 0, []
for fp in b.GetFootprints():
    if fp.IsFlipped():
        continue
    for p in fp.Pads():
        if p.GetNetCode() != gnd.GetNetCode() or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
            continue
        if fp.GetReference() == "U4":
            continue                                   # exposed pad already has 6 vias
        if not PADS_ONLY and any(t.GetNetCode() == gnd.GetNetCode() and t.GetClass() == "PCB_TRACK"
                                 and (p.HitTest(t.GetStart()) or p.HitTest(t.GetEnd())) for t in b.GetTracks()):
            continue                                   # already tied in the fan-out pass
        cx, cy = tomm(p.GetPosition().x), tomm(p.GetPosition().y)
        bb = p.GetBoundingBox()
        hw, hh = tomm(bb.GetWidth()) / 2, tomm(bb.GetHeight()) / 2
        best = None
        for dist in (0.55, 0.8, 1.1, 1.5, 2.0, 2.6):
            for ang in range(0, 360, 15):
                a = math.radians(ang)
                # step out from the pad edge along the direction
                ex = cx + math.cos(a) * (hw + dist)
                ey = cy + math.sin(a) * (hh + dist)
                if circle_ok(ex, ey, VIA_D / 2, CLR) and seg_ok(cx, cy, ex, ey, TIE_W / 2, CLR, F, p):
                    best = (ex, ey)
                    break
            if best:
                break
        if best:
            add_via(*best)
            add_track(cx, cy, *best)
            placed_pad += 1
            continue
        # fallback: L-shaped tie (via a corner point) to a via up to 4 mm away, shortest first
        cands = []
        for gx in [cx + 0.2 * i for i in range(-20, 21)]:
            for gy in [cy + 0.2 * j for j in range(-20, 21)]:
                d = abs(gx - cx) + abs(gy - cy)
                if 0.9 < d < 4.5:
                    cands.append((d, gx, gy))
        cands.sort()
        for d, gx, gy in cands:
            if not circle_ok(gx, gy, VIA_D / 2, CLR):
                continue
            for kx, ky in ((gx, cy), (cx, gy)):
                if seg_ok(cx, cy, kx, ky, TIE_W / 2, CLR, F, p) and seg_ok(kx, ky, gx, gy, TIE_W / 2, CLR, F, p):
                    best = (gx, gy, kx, ky)
                    break
            if best:
                break
        if best:
            gx, gy, kx, ky = best
            add_via(gx, gy)
            add_track(cx, cy, kx, ky)
            add_track(kx, ky, gx, gy)
            placed_pad += 1
        else:
            failed.append(f"{fp.GetReference()}.{p.GetNumber()}")

# ---------------------------------------------------------------- 2. stitching grid
grid = 0
if PADS_ONLY:
    GRID = 1e9
y = 1.5
while y < H - 1.0:
    x = 1.5
    while x < W - 1.0:
        if circle_ok(x, y, VIA_D / 2, GRID_CLR):
            add_via(x, y)
            grid += 1
        x += GRID
    y += GRID

pcbnew.ZONE_FILLER(b).Fill(b.Zones())

# ---------------------------------------------------------------- 3. prune floating copper
# Graph: filled-outline nodes on each layer, joined by GND vias and plated GND pads.  Any
# unlocked GND via whose outlines are not reachable from J1 pin 2 only ties floating copper
# together -> remove it, refill, repeat.
def outlines():
    res = []
    for z in b.Zones():
        if z.GetNetCode() != gnd.GetNetCode() or z.GetIsRuleArea():
            continue
        for L in (F, B):
            if z.IsOnLayer(L):
                fp = z.GetFilledPolysList(L)
                for i in range(fp.OutlineCount()):
                    res.append((L, fp.Outline(i)))
    return res


def main_component():
    outs = outlines()
    def find(L, pt):
        return [k for k, (l, ol) in enumerate(outs) if l == L and ol.PointInside(pt)]
    adj = {k: set() for k in range(len(outs))}
    links = []
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA" and t.GetNetCode() == gnd.GetNetCode():
            links.append((t, find(F, t.GetPosition()) + find(B, t.GetPosition())))
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetCode() == gnd.GetNetCode() and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                # fills are fractured around thermal reliefs: sample a ring just outside the gap
                r = tomm(max(p.GetSize(F).x, p.GetSize(F).y)) / 2 + 0.45
                ks = set()
                for k in range(16):
                    a = 2 * math.pi * k / 16
                    q = pcbnew.VECTOR2I(p.GetPosition().x + mm(r * math.cos(a)), p.GetPosition().y + mm(r * math.sin(a)))
                    ks.update(find(F, q)); ks.update(find(B, q))
                links.append((p, sorted(ks)))
    for _, ks in links:
        for a in ks:
            for c in ks:
                if a != c:
                    adj[a].add(c)
    seed = pcbnew.VECTOR2I(mm(28.95), mm(Y(33.0)))          # a U4 exposed-pad via: GND on both layers
    seen = set(find(F, seed) + find(B, seed))
    stack = list(seen)
    while stack:
        k = stack.pop()
        for c in adj[k]:
            if c not in seen:
                seen.add(c); stack.append(c)
    return links, seen


pruned = 0
for _ in range(5):
    links, seen = main_component()
    dead = [it for it, ks in links if it.GetClass() == "PCB_VIA" and not it.IsLocked()
            and ks and not (set(ks) & seen)]
    if not dead:
        break
    for v in dead:
        b.Remove(v)
    pruned += len(dead)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
links, seen = main_component()
floating = [f"{fp.GetReference()}.{p.GetNumber()}" for fp in b.GetFootprints() for p in fp.Pads()
            if p.GetNetCode() == gnd.GetNetCode() and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
            and False]
print(f"pruned {pruned} floating-copper vias")
pcbnew.SaveBoard(PCB, b)
print(f"pad vias {placed_pad}, grid vias {grid}, no spot for: {failed}")

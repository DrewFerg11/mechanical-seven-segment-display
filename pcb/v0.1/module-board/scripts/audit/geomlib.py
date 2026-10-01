"""Geometry helpers for the independent PCB audit. All units mm, y-down.

Distances are exact copper-to-copper (edge of copper to edge of copper).
Shapes used:
  capsule : segment with radius r (track, or via treated as degenerate capsule)
  rect    : axis-aligned or rotated rectangle (SMD/THT pads)
  polygon : zone fill outline (simple polygon, may be an island)
"""

from __future__ import annotations
import math

EPS = 1e-9


# ---------------------------------------------------------------- points/segments

def sub(a, b): return (a[0] - b[0], a[1] - b[1])
def add(a, b): return (a[0] + b[0], a[1] + b[1])
def mul(a, s): return (a[0] * s, a[1] * s)
def dot(a, b): return a[0] * b[0] + a[1] * b[1]
def norm(a): return math.hypot(a[0], a[1])
def dist(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])


def seg_point_dist(p, a, b):
    """Distance point p to segment ab."""
    ax, ay = a; bx, by = b; px, py = p
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    if L < EPS:
        return dist(p, a)
    t = ((px - ax) * dx + (py - ay) * dy) / L
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def seg_seg_dist(p1, p2, p3, p4):
    """Min distance between segments p1p2 and p3p4 (including crossing = 0)."""
    d1 = sub(p2, p1); d2 = sub(p4, p3); d3 = sub(p1, p3)
    # quick reject via bounding boxes
    def bb(a, b):
        return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
    b1, b2 = bb(p1, p2), bb(p3, p4)
    r = max(d1[0], d1[1], d2[0], d2[1]) * 2 + max(abs(d3[0]), abs(d3[1])) + 1.0
    if b1[2] + r < b2[0] or b2[2] + r < b1[0] or b1[3] + r < b2[1] or b2[3] + r < b1[1]:
        pass
    a11, a12, a21, a22 = d1[0], -d2[0], d1[1], -d2[1]
    denom = a11 * a22 - a21 * a12
    if abs(denom) > EPS:
        b1s = -d3[0]; b2s = -d3[1]
        t = (a22 * b1s - a12 * b2s) / denom
        u = (a11 * b2s - a21 * b1s) / denom
        if -EPS <= t <= 1 + EPS and -EPS <= u <= 1 + EPS:
            return 0.0
    return min(seg_point_dist(p3, p1, p2), seg_point_dist(p4, p1, p2),
               seg_point_dist(p1, p3, p4), seg_point_dist(p2, p3, p4))


# ---------------------------------------------------------------- rects

def rect_corners(cx, cy, w, h, rot):
    """Corners of a w*h rect centred at (cx,cy), rotated by rot degrees."""
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    hw, hh = w / 2.0, h / 2.0
    pts = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    return [(cx + x * ca + y * sa, cy - x * sa + y * ca) for (x, y) in pts]
    # note: visual-CCW rotation matches KiCad's convention (see audit README)


def point_rect_dist(p, corners):
    """Distance from point p to rect given by its 4 corners (convex, ordered)."""
    if point_in_convex(p, corners):
        return 0.0
    d = float("inf")
    for i in range(4):
        a, b = corners[i], corners[(i + 1) % 4]
        d = min(d, seg_point_dist(p, a, b))
    return d


def point_in_convex(p, corners):
    """Point in convex polygon (corners CCW or CW, consistent)."""
    sign = 0
    for i in range(len(corners)):
        a, b = corners[i], corners[(i + 1) % len(corners)]
        cr = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        if abs(cr) < EPS:
            continue
        s = 1 if cr > 0 else -1
        if sign == 0:
            sign = s
        elif s != sign:
            return False
    return True


def rect_rect_dist(c1, c2):
    """Min copper distance between two rects given by ordered corners."""
    # overlap?
    if _polygons_overlap(c1, c2):
        return 0.0
    d = float("inf")
    for p in c1:
        d = min(d, point_rect_dist(p, c2))
    for p in c2:
        d = min(d, point_rect_dist(p, c1))
    for i in range(4):
        for j in range(4):
            d = min(d, seg_seg_dist(c1[i], c1[(i + 1) % 4], c2[j], c2[(j + 1) % 4]))
    return d


def _polygons_overlap(c1, c2):
    def edges_cross(c):
        for i in range(len(c)):
            for j in range(len(c2)):
                if seg_seg_dist(c[i], c[(i + 1) % len(c)], c2[j], c2[(j + 1) % len(c2)]) <= EPS:
                    return True
        return False
    if edges_cross(c1):
        return True
    return point_in_convex(c1[0], c2) or point_in_convex(c2[0], c1)


# ---------------------------------------------------------------- capsules & circles

def capsule_point_dist(p, a, b, r):
    return seg_point_dist(p, a, b) - r


def capsule_rect_dist(a, b, r, corners):
    """Distance from a capsule (seg ab, radius r) to a rect (corners).

    True distance: 0 if the segment crosses a rect edge or lies inside;
    otherwise min over (endpoints->rect, corners->segment).
    """
    d0 = None
    for i in range(4):
        c1, c2 = corners[i], corners[(i + 1) % 4]
        if seg_seg_dist(a, b, c1, c2) <= EPS:
            d0 = 0.0
            break
    if d0 is None:
        if point_in_convex(a, corners) or point_in_convex(b, corners):
            d0 = 0.0
        else:
            d0 = min(point_rect_dist(a, corners), point_rect_dist(b, corners))
            for c in corners:
                d0 = min(d0, seg_point_dist(c, a, b))
    return d0 - r


def capsule_capsule_dist(a1, b1, r1, a2, b2, r2):
    return seg_seg_dist(a1, b1, a2, b2) - r1 - r2


# ---------------------------------------------------------------- shapes
# Every copper shape is modelled exactly as a Minkowski sum  core (+) disk(r):
#   circle    -> core = point,            r = d/2
#   oval      -> core = long-axis segment, r = min(w,h)/2
#   roundrect -> core = inner rect,       r = rratio*min(w,h)
#   rect      -> core = rect,             r = 0
#   track     -> core = segment,          r = width/2
#   via       -> core = point,            r = size/2
# Distance(P=(A,r1), Q=(B,r2)) = dist(A,B) - r1 - r2  (convex cores), where
# dist(A,B) = 0 when the cores intersect.  Zone fills are plain polygons.


class Shape:
    __slots__ = ("kind", "net", "layers", "bbox", "core", "r", "desc")

    def __init__(self, kind, net, layers, bbox, core, r, desc):
        self.kind, self.net, self.layers = kind, net, layers
        self.bbox, self.core, self.r, self.desc = bbox, core, r, desc


def _core_rect_dist(c1, c2):
    """Exact distance between two rect cores (corner lists)."""
    if _polygons_overlap(c1, c2):
        return 0.0
    d = float("inf")
    for p in c1:
        d = min(d, point_rect_dist(p, c2))
    for p in c2:
        d = min(d, point_rect_dist(p, c1))
    for i in range(4):
        for j in range(4):
            d = min(d, seg_seg_dist(c1[i], c1[(i + 1) % 4],
                                    c2[j], c2[(j + 1) % 4]))
    return d


def _seg_rect_core_dist(p1, p2, corners):
    """Exact distance segment->rect core, 0 when crossing or inside."""
    for i in range(4):
        if seg_seg_dist(p1, p2, corners[i], corners[(i + 1) % 4]) <= EPS:
            return 0.0
    if point_in_convex(p1, corners) or point_in_convex(p2, corners):
        return 0.0
    d = min(point_rect_dist(p1, corners), point_rect_dist(p2, corners))
    for c in corners:
        d = min(d, seg_point_dist(c, p1, p2))
    return d


def core_dist(core1, core2):
    """Distance between two cores: point/segment/rect."""
    def as_parts(core):
        t = core[0]
        if t == "point":
            return ("point", core[1], None)
        if t == "seg":
            return ("seg", core[1], core[2])
        return ("rect", core[1], None)   # corners

    t1, a1, b1 = as_parts(core1)
    t2, a2, b2 = as_parts(core2)
    if t1 == "point" and t2 == "point":
        return dist(a1, a2)
    if t1 == "point" and t2 == "seg":
        return seg_point_dist(a1, a2, b2)
    if t1 == "seg" and t2 == "point":
        return seg_point_dist(a2, a1, b1)
    if t1 == "point" and t2 == "rect":
        return point_rect_dist(a1, a2)
    if t1 == "rect" and t2 == "point":
        return point_rect_dist(a2, a1)
    if t1 == "seg" and t2 == "seg":
        return seg_seg_dist(a1, b1, a2, b2)
    if t1 == "seg" and t2 == "rect":
        return _seg_rect_core_dist(a1, b1, a2)
    if t1 == "rect" and t2 == "seg":
        return _seg_rect_core_dist(a2, b2, a1)
    if t1 == "rect" and t2 == "rect":
        return _core_rect_dist(a1, a2)
    raise ValueError((t1, t2))


def core_poly_dist(core, pts):
    """Distance from a core to a filled polygon (0 when touching/inside)."""
    t = core[0]
    if t == "point":
        return poly_point_dist(core[1], pts)
    if t == "seg":
        a, b = core[1], core[2]
        if seg_intersects_poly(a, b, pts):
            return 0.0
        d = float("inf")
        n = len(pts)
        for i in range(n):
            d = min(d, seg_point_dist(pts[i], a, b))
        return d
    # rect core
    corners = core[1]
    for c in corners:
        if point_in_poly(c, pts):
            return 0.0
    if point_in_poly(pts[0], list(corners)):
        return 0.0
    d = float("inf")
    n = len(pts)
    for i in range(n):
        for j in range(4):
            d = min(d, seg_seg_dist(pts[i], pts[(i + 1) % n],
                                    corners[j], corners[(j + 1) % 4]))
    return d

def point_in_poly(p, poly):
    """Ray casting; works for any simple polygon. poly = list of (x,y)."""
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x:
                inside = not inside
    return inside


def seg_intersects_poly(a, b, poly):
    """True if segment ab touches/crosses any polygon edge or both ends inside."""
    if point_in_poly(a, poly) or point_in_poly(b, poly):
        return True
    n = len(poly)
    for i in range(n):
        if seg_seg_dist(a, b, poly[i], poly[(i + 1) % n]) <= EPS:
            return True
    return False


def poly_bbox(poly):
    xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def poly_point_dist(p, poly):
    """Distance from p to polygon boundary (0 if inside)."""
    if point_in_poly(p, poly):
        return 0.0
    d = float("inf")
    n = len(poly)
    for i in range(n):
        d = min(d, seg_point_dist(p, poly[i], poly[(i + 1) % n]))
    return d


def poly_rect_dist(corners, poly):
    """Distance between rect (corners) and polygon (0 if they touch/overlap)."""
    # any corner inside?
    for c in corners:
        if point_in_poly(c, poly):
            return 0.0
    if point_in_poly(poly[0], list(corners)):
        return 0.0
    d = float("inf")
    n = len(poly)
    for i in range(n):
        for j in range(4):
            d = min(d, seg_seg_dist(poly[i], poly[(i + 1) % n],
                                    corners[j], corners[(j + 1) % 4]))
    return d


def poly_capsule_dist(a, b, r, poly):
    """Distance between capsule and polygon (0 if they touch/overlap)."""
    if seg_intersects_poly(a, b, poly):
        return 0.0
    d = float("inf")
    n = len(poly)
    for i in range(n):
        d = min(d, seg_point_dist(poly[i], a, b))
    return d - r
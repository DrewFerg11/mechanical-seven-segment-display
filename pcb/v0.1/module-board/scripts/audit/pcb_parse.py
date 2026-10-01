"""Parse the .kicad_pcb into plain dataclasses for the independent audit.

Absolute-position convention (verified against J1/J2 pin geometry):
  visual-CCW rotation by angle A:  abs = (ox + x*cosA + y*sinA, oy - x*sinA + y*cosA)
Pads are approximated by their w x h bounding rectangle at the pad's absolute
rotation (conservative for clearance; exact for rect pads and for circles when
w == h).  The single custom pad is replaced by the bbox of its primitives.
"""

from __future__ import annotations
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sx
import geomlib as G

LAYER_F, LAYER_B = "F.Cu", "B.Cu"


class Pad:
    __slots__ = ("ref", "num", "type", "shape", "x", "y", "w", "h", "rot",
                 "drill", "net", "layers", "tht", "smd", "is_circle", "rr")

    @property
    def corners(self):
        return G.rect_corners(self.x, self.y, self.w, self.h, self.rot)

    @property
    def copper_layers(self):
        if self.tht or self.type == "np_thru_hole":
            return (LAYER_F, LAYER_B)
        out = []
        for l in (LAYER_F, LAYER_B):
            if l in self.layers or "*.Cu" in self.layers:
                out.append(l)
        return tuple(out)

    @property
    def core(self):
        """(kind, data...) core for the Minkowski shape model; see geomlib."""
        if self.shape == "circle" or self.is_circle:
            return ("point", (self.x, self.y))
        if self.shape == "oval":
            a = math.radians(self.rot)
            ca, sa = math.cos(a), math.sin(a)
            if self.w >= self.h:
                half = (self.w - self.h) / 2.0
                d = (half * ca, -half * sa)
            else:
                half = (self.h - self.w) / 2.0
                d = (half * sa, half * ca)
            p1 = (self.x - d[0], self.y - d[1])
            p2 = (self.x + d[0], self.y + d[1])
            return ("seg", p1, p2)
        if self.shape == "roundrect":
            r = self.rr * min(self.w, self.h)
            return ("rect", G.rect_corners(self.x, self.y,
                                           max(self.w - 2 * r, 1e-6),
                                           max(self.h - 2 * r, 1e-6), self.rot))
        # rect / trapezoid / custom-bbox
        return ("rect", G.rect_corners(self.x, self.y, self.w, self.h, self.rot))

    @property
    def r(self):
        """Minkowski radius of the pad shape."""
        if self.shape == "circle" or self.is_circle:
            return max(self.w, self.h) / 2.0
        if self.shape == "oval":
            return min(self.w, self.h) / 2.0
        if self.shape == "roundrect":
            return self.rr * min(self.w, self.h)
        return 0.0


class Footprint:
    __slots__ = ("ref", "value", "fp_id", "layer", "x", "y", "rot", "lcsc",
                 "dnp", "attr", "pads", "courtyard", "pos_in_files", "silk_lines")

    @property
    def flipped(self):
        return self.layer == "B.Cu"


class Track:
    __slots__ = ("net", "layer", "x1", "y1", "x2", "y2", "w", "uuid")

    @property
    def r(self):
        return self.w / 2.0


class Via:
    __slots__ = ("net", "x", "y", "size", "drill", "layers", "uuid")

    @property
    def r(self):
        return self.size / 2.0


class Zone:
    __slots__ = ("net", "name", "layers", "polys", "min_thickness",
                 "connect_clearance", "thermal_gap", "thermal_bridge")


def _rot(px, py, ox, oy, a):
    """KiCad visual-CCW rotation of local (px,py) about origin, y-down board."""
    ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
    return (ox + px * ca + py * sa, oy - px * sa + py * ca)


def load(path):
    root = sx.parse(open(path, encoding="utf-8").read())
    b = Board()
    b.root = root

    # ---- footprints -----------------------------------------------------
    for fp_node in sx.find_all(root, "footprint"):
        fp = Footprint()
        fp.fp_id = sx.get_str(fp_node, 1)
        fp.layer = sx.get_str(sx.find(fp_node, "layer"), 1)
        at = sx.find(fp_node, "at")
        fp.x, fp.y = sx.get_f(at, 1), sx.get_f(at, 2)
        fp.rot = sx.get_f(at, 3, 0.0)
        fp.lcsc = None
        fp.dnp = False
        fp.pos_in_files = True
        fp.attr = []
        attr = sx.find(fp_node, "attr")
        if attr:
            fp.attr = [t for t in attr[1:] if isinstance(t, str)]
        if "dnp" in fp.attr or sx.find(fp_node, "dnp") is not None:
            fp.dnp = True
        if "exclude_from_pos_files" in fp.attr:
            fp.pos_in_files = False
        for p in sx.find_all(fp_node, "property"):
            name = sx.get_str(p, 1)
            if name == "Reference":
                fp.ref = sx.get_str(p, 2)
            elif name == "Value":
                fp.value = sx.get_str(p, 2)
            elif name == "LCSC":
                fp.lcsc = sx.get_str(p, 2)
        # courtyard polygon(s) in absolute coordinates
        fp.courtyard = []
        want = "B.CrtYd" if fp.flipped else "F.CrtYd"
        for ln in sx.find_all(fp_node, "fp_line") + sx.find_all(fp_node, "fp_rect"):
            lay = sx.find(ln, "layer")
            if lay and sx.get_str(lay, 1) == want:
                s, e = sx.find(ln, "start"), sx.find(ln, "end")
                if s and e:
                    p1 = _rot(sx.get_f(s, 1), sx.get_f(s, 2), fp.x, fp.y, fp.rot)
                    p2 = _rot(sx.get_f(e, 1), sx.get_f(e, 2), fp.x, fp.y, fp.rot)
                    fp.courtyard.append((p1, p2))
        # silk lines (front silk only) for label checks
        fp.silk_lines = []
        for kind in ("fp_line", "fp_rect", "fp_circle", "fp_text"):
            for ln in sx.find_all(fp_node, kind):
                lay = sx.find(ln, "layer")
                if lay and sx.get_str(lay, 1) in ("F.SilkS", "B.SilkS"):
                    seg = {"kind": kind, "layer": sx.get_str(lay, 1)}
                    s = sx.find(ln, "start") or sx.find(ln, "at") or sx.find(ln, "center")
                    e = sx.find(ln, "end")
                    if s:
                        seg["p1"] = _rot(sx.get_f(s, 1), sx.get_f(s, 2), fp.x, fp.y, fp.rot)
                    if e:
                        seg["p2"] = _rot(sx.get_f(e, 1), sx.get_f(e, 2), fp.x, fp.y, fp.rot)
                    seg["text"] = sx.get_str(ln, 1) if kind == "fp_text" else None
                    fp.silk_lines.append(seg)
        # pads
        fp.pads = []
        for pad in sx.find_all(fp_node, "pad"):
            p = Pad()
            p.ref = fp.ref
            p.num = sx.get_str(pad, 1)
            p.type = sx.get_str(pad, 2)          # smd / thru_hole / np_thru_hole / connect
            p.shape = sx.get_str(pad, 3)          # rect / circle / roundrect / oval / trapezoid / custom
            at = sx.find(pad, "at")
            lx, ly = sx.get_f(at, 1), sx.get_f(at, 2)
            prot = sx.get_f(at, 3, 0.0)
            p.x, p.y = _rot(lx, ly, fp.x, fp.y, fp.rot)
            # NB: the file stores the pad's rotation as the ABSOLUTE angle in
            # board coordinates (verified against pcbnew PAD::GetOrientation).
            p.rot = prot % 360.0
            size = sx.find(pad, "size")
            p.w, p.h = sx.get_f(size, 1), sx.get_f(size, 2)
            dr = sx.find(pad, "drill")
            p.drill = sx.get_f(dr, 2) if dr is not None and len(dr) > 2 else (
                sx.get_f(dr, 1) if dr is not None and sx.get_f(dr, 1) is not None else None)
            netn = sx.find(pad, "net")
            p.net = sx.get_str(netn, 1) if netn is not None else None
            lay = sx.find(pad, "layers")
            p.layers = [sx.get_str(lay, i) for i in range(1, len(lay))
                        if isinstance(lay[i], str)] if lay else []
            p.tht = p.type == "thru_hole"
            p.smd = p.type == "smd"
            p.is_circle = p.shape == "circle" and abs(p.w - p.h) < 1e-6
            rr = sx.find(pad, "roundrect_rratio")
            p.rr = sx.get_f(rr, 1, 0.0) if rr is not None else 0.0
            # paste/mask-only apertures (e.g. EP stencil splits) carry no copper
            if not p.copper_layers:
                continue
            # custom pad: use primitives bbox as an exact rect core
            if p.shape == "custom":
                xs, ys = [], []
                for prim in sx.find_all(pad, "primitives"):
                    for xy in sx.find_all(prim, "xy"):
                        vx, vy = sx.get_f(xy, 1), sx.get_f(xy, 2)
                        # primitives are in pad frame; rotate by pad rot then translate
                        ax, ay = _rot(vx, vy, 0.0, 0.0, p.rot)
                        xs.append(p.x + ax); ys.append(p.y + ay)
                if xs:
                    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
                    p.x, p.y = (x0 + x1) / 2, (y0 + y1) / 2
                    p.w, p.h = x1 - x0, y1 - y0
                    p.rot = 0.0
                    p.shape = "rect"
            fp.pads.append(p)
        b.footprints.append(fp)
        b.by_ref[fp.ref] = fp

    # ---- tracks ----------------------------------------------------------
    for seg in sx.find_all(root, "segment"):
        t = Track()
        t.net = sx.get_str(sx.find(seg, "net"), 1)
        t.layer = sx.get_str(sx.find(seg, "layer"), 1)
        s, e = sx.find(seg, "start"), sx.find(seg, "end")
        t.x1, t.y1 = sx.get_f(s, 1), sx.get_f(s, 2)
        t.x2, t.y2 = sx.get_f(e, 1), sx.get_f(e, 2)
        t.w = sx.get_f(sx.find(seg, "width"), 1)
        t.uuid = sx.get_str(sx.find(seg, "uuid"), 1)
        b.tracks.append(t)

    # ---- vias --------------------------------------------------------------
    for v in sx.find_all(root, "via"):
        via = Via()
        via.net = sx.get_str(sx.find(v, "net"), 1)
        at = sx.find(v, "at")
        via.x, via.y = sx.get_f(at, 1), sx.get_f(at, 2)
        via.size = sx.get_f(sx.find(v, "size"), 1)
        via.drill = sx.get_f(sx.find(v, "drill"), 1)
        lays = sx.find(v, "layers")
        via.layers = [sx.get_str(lays, i) for i in range(1, len(lays))
                      if isinstance(lays[i], str)] if lays else [LAYER_F, LAYER_B]
        via.uuid = sx.get_str(sx.find(v, "uuid"), 1)
        b.vias.append(via)

    # ---- zones -------------------------------------------------------------
    for z in sx.find_all(root, "zone"):
        zo = Zone()
        zo.net = sx.get_str(sx.find(z, "net"), 1)
        zo.name = sx.get_str(sx.find(z, "name"), 1)
        lay = sx.find(z, "layers") or sx.find(z, "layer")
        zo.layers = [sx.get_str(lay, i) for i in range(1, len(lay))
                     if isinstance(lay[i], str)] if lay else []
        cp = sx.find(z, "connect_pads")
        zo.connect_clearance = sx.get_f(sx.find(cp, "clearance"), 1) if cp and sx.find(cp, "clearance") else None
        fill = sx.find(z, "fill")
        zo.thermal_gap = sx.get_f(sx.find(fill, "thermal_gap"), 1) if fill else None
        zo.thermal_bridge = sx.get_f(sx.find(fill, "thermal_bridge_width"), 1) if fill else None
        zo.min_thickness = sx.get_f(sx.find(z, "min_thickness"), 1)
        zo.polys = []
        for f in sx.find_all(z, "filled_polygon"):
            layer = sx.get_str(sx.find(f, "layer"), 1)
            pts_node = sx.find(f, "pts")
            pts = [(sx.get_f(pt, 1), sx.get_f(pt, 2))
                   for pt in sx.find_all(pts_node, "xy")] if pts_node else []
            if pts:
                zo.polys.append((layer, pts))
        # unfilled zones would be a red flag by themselves
        b.zones.append(zo)

    # ---- board edge (Edge.Cuts) --------------------------------------------
    b.edge_segments = []
    b.edge_circles = []
    b.edge_arcs = []
    for ln in sx.find_all(root, "gr_line") + sx.find_all(root, "gr_rect") + sx.find_all(root, "gr_arc"):
        lay = sx.find(ln, "layer")
        if lay and sx.get_str(lay, 1) == "Edge.Cuts":
            if ln[0] == "gr_rect":
                s, e = sx.find(ln, "start"), sx.find(ln, "end")
                pts = [(sx.get_f(s, 1), sx.get_f(s, 2)), (sx.get_f(e, 1), sx.get_f(s, 2)),
                       (sx.get_f(e, 1), sx.get_f(e, 2)), (sx.get_f(s, 1), sx.get_f(e, 2))]
                for i in range(4):
                    b.edge_segments.append((pts[i], pts[(i + 1) % 4]))
            elif ln[0] == "gr_arc":
                st, en, c = sx.find(ln, "start"), sx.find(ln, "end"), sx.find(ln, "mid")
                b.edge_arcs.append(((sx.get_f(st, 1), sx.get_f(st, 2)),
                                    (sx.get_f(en, 1), sx.get_f(en, 2)),
                                    (sx.get_f(c, 1), sx.get_f(c, 2))))
            else:
                s, e = sx.find(ln, "start"), sx.find(ln, "end")
                b.edge_segments.append(((sx.get_f(s, 1), sx.get_f(s, 2)),
                                        (sx.get_f(e, 1), sx.get_f(e, 2))))
    for c in sx.find_all(root, "gr_circle"):
        lay = sx.find(c, "layer")
        if lay and sx.get_str(lay, 1) == "Edge.Cuts":
            cen, en = sx.find(c, "center"), sx.find(c, "end")
            ctr = (sx.get_f(cen, 1), sx.get_f(cen, 2))
            r = G.dist(ctr, (sx.get_f(en, 1), sx.get_f(en, 2)))
            b.edge_circles.append((ctr, r))
    # footprint graphics on Edge.Cuts (e.g. mounting holes) in a second pass
    for fp_node in sx.find_all(root, "footprint"):
        ref = sx.get_str(sx.find(fp_node, "property"), 2)
        at = sx.find(fp_node, "at")
        ox, oy, oa = sx.get_f(at, 1), sx.get_f(at, 2), sx.get_f(at, 3, 0.0)
        for kind in ("fp_line", "fp_rect", "fp_circle"):
            for ln in sx.find_all(fp_node, kind):
                lay = sx.find(ln, "layer")
                if not (lay and sx.get_str(lay, 1) == "Edge.Cuts"):
                    continue
                if kind == "fp_circle":
                    cen, en = sx.find(ln, "center"), sx.find(ln, "end")
                    ctr = _rot(sx.get_f(cen, 1), sx.get_f(cen, 2), ox, oy, oa)
                    ep = _rot(sx.get_f(en, 1), sx.get_f(en, 2), ox, oy, oa)
                    b.edge_circles.append((ctr, G.dist(ctr, ep)))
                else:
                    if kind == "fp_rect":
                        s, e = sx.find(ln, "start"), sx.find(ln, "end")
                        p1 = _rot(sx.get_f(s, 1), sx.get_f(s, 2), ox, oy, oa)
                        p2 = _rot(sx.get_f(e, 1), sx.get_f(e, 2), ox, oy, oa)
                        # rect as two x/y lines: expand into 4 segments via axis-aligned assumption
                        x0, x1 = min(p1[0], p2[0]), max(p1[0], p2[0])
                        y0, y1 = min(p1[1], p2[1]), max(p1[1], p2[1])
                        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
                        for i in range(4):
                            b.edge_segments.append((pts[i], pts[(i + 1) % 4]))
                    else:
                        s, e = sx.find(ln, "start"), sx.find(ln, "end")
                        b.edge_segments.append((
                            _rot(sx.get_f(s, 1), sx.get_f(s, 2), ox, oy, oa),
                            _rot(sx.get_f(e, 1), sx.get_f(e, 2), ox, oy, oa)))

    # ---- silkscreen text ----------------------------------------------------
    for node in sx.find_all(root, "gr_text") + sx.find_all(root, "text"):
        lay = sx.find(node, "layer")
        if lay and sx.get_str(lay, 1) in ("F.SilkS", "B.SilkS"):
            at = sx.find(node, "at")
            b.silk_texts.append({
                "text": sx.get_str(node, 1), "layer": sx.get_str(lay, 1),
                "x": sx.get_f(at, 1), "y": sx.get_f(at, 2),
            })
    for fp in b.footprints:
        for seg in fp.silk_lines:
            if seg.get("text") is not None and "p1" in seg:
                b.silk_texts.append({
                    "text": seg["text"], "layer": seg["layer"],
                    "x": seg["p1"][0], "y": seg["p1"][1],
                })

    # ---- net table ------------------------------------------------------------
    for n in sx.find_all(root, "net"):
        name = sx.get_str(n, 1)
        b.nets[name] = len(b.nets) + 1
    return b


class Board:
    def __init__(self):
        self.footprints = []
        self.by_ref = {}
        self.tracks = []
        self.vias = []
        self.zones = []
        self.edge_segments = []
        self.edge_circles = []
        self.edge_arcs = []
        self.silk_texts = []
        self.nets = {}

    # helpers ------------------------------------------------------------
    def net_of(self, ref, num):
        fp = self.by_ref.get(ref)
        if not fp:
            return None
        for p in fp.pads:
            if p.num == str(num):
                return p.net
        return None

    def copper_items(self):
        """Yield dicts describing every copper object for clearance checking."""
        out = []
        for fp in self.footprints:
            for p in fp.pads:
                if p.type == "np_thru_hole":
                    continue  # no copper
                out.append({"kind": "pad", "obj": p, "net": p.net,
                            "ref": p.ref, "num": p.num})
        for t in self.tracks:
            out.append({"kind": "track", "obj": t, "net": t.net})
        for v in self.vias:
            out.append({"kind": "via", "obj": v, "net": v.net})
        return out


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    b = load(os.path.join(here, "..", "..", "m7sd-module-v0.1.kicad_pcb"))
    print(f"footprints {len(b.footprints)}, pads {sum(len(f.pads) for f in b.footprints)}, "
          f"tracks {len(b.tracks)}, vias {len(b.vias)}, zones {len(b.zones)}")
    print("nets:", len(b.nets))
    print("edge segments:", len(b.edge_segments), "edge circles:",
          [(f"({c[0][0]:.2f},{c[0][1]:.2f})", f"r={c[1]:.2f}") for c in b.edge_circles])
    j1 = b.by_ref["J1"]
    for p in j1.pads:
        print(f"J1.{p.num}: abs=({p.x:.3f},{p.y:.3f}) net={p.net} drill={p.drill}")
    tp = {f.ref: (f.x, f.y, f.pads[0].net, f.pads[0].drill) for f in b.footprints if f.ref.startswith("TP")}
    print("test points:", tp)
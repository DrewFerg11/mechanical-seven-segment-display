"""Independent schematic netlist extraction from the .kicad_sch file.

Model (matches KiCad 10 semantics, verified against the official power library
and against this project's KiCad-exported netlist):
  - wires connect geometrically (shared endpoint, T endpoint-on-segment, or
    via an explicit junction dot);
  - symbol pins connect to wires they touch, and pin-to-pin at the same point;
  - local labels with equal text in the same sheet merge their components;
  - power symbols (lib marked `(power ...)`) contribute a *global* net named
    by the pin name, or by the instance's Value when the pin name is empty
    and the pin is `power_in`.  `power_out` power pins (PWR_FLAG) do not name
    or merge nets - they only mark the net driven;
  - no_connect markers must land on a pin endpoint (checked, not assumed).

Output: net name -> sorted list of "REF/pin" strings.
"""

from __future__ import annotations
import math, os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sx

TOL = 1e-6


class Pin:
    __slots__ = ("ref", "lib", "num", "name", "etype", "x", "y", "is_power",
                 "power_out")


def _pin_world(inst, px, py):
    x, y, rot, mirror = inst["x"], inst["y"], inst["rot"], inst["mirror"]
    if mirror == "y":
        px = -px
    if rot == 0:
        return (x + px, y - py)
    if rot == 90:
        return (x - py, y - px)
    if rot == 180:
        return (x - px, y + py)
    if rot == 270:
        return (x + py, y + px)
    raise ValueError(f"unexpected symbol rotation {rot}")


def load(path):
    root = sx.parse(open(path, encoding="utf-8").read())

    # ---- library symbols ---------------------------------------------------
    libs = {}
    libsec = sx.find(root, "lib_symbols")
    for sym in sx.find_all(libsec, "symbol"):
        lib_id = sx.get_str(sym, 1)
        is_power = sx.find(sym, "power") is not None
        pins = []
        # pins may live in unit sub-symbols or directly (hence deep search)
        for pin in sx.find_all_deep(sym, "pin"):
            etype = sx.get_str(pin, 1)
            at = sx.find(pin, "at")
            px, py = sx.get_f(at, 1), sx.get_f(at, 2)
            nm = sx.find(pin, "name")
            num = sx.find(pin, "number")
            pins.append({
                "etype": etype,
                "x": px, "y": py,
                "name": sx.get_str(nm, 1) if nm else "",
                "num": sx.get_str(num, 1) if num else None,
            })
        libs[lib_id] = {"power": is_power, "pins": pins}

    # ---- symbol instances ---------------------------------------------------
    instances = []
    for sym in sx.find_all(root, "symbol"):
        lib_id = sx.get_str(sx.find(sym, "lib_id"), 1)
        if lib_id not in libs:
            raise ValueError(f"instance of unknown lib symbol {lib_id}")
        at = sx.find(sym, "at")
        inst = {
            "lib": lib_id,
            "x": sx.get_f(at, 1), "y": sx.get_f(at, 2),
            "rot": sx.get_f(at, 3, 0.0),
            "mirror": None,
            "ref": None, "value": None, "footprint": None, "lcsc": None,
            "dnp": sx.find(sym, "dnp") is not None or
                   (sx.find(sym, "dnp") and sx.get_str(sx.find(sym, "dnp"), 1) == "yes"),
            "pins": [],
        }
        for m in ("mirror",):
            mn = sx.find(sym, m)
            if mn is not None and len(mn) > 1:
                inst["mirror"] = sx.get_str(mn, 1)
        for p in sx.find_all(sym, "property"):
            k = sx.get_str(p, 1)
            if k == "Reference":
                inst["ref"] = sx.get_str(p, 2)
            elif k == "Value":
                inst["value"] = sx.get_str(p, 2)
            elif k == "Footprint":
                inst["footprint"] = sx.get_str(p, 2)
            elif k == "LCSC":
                inst["lcsc"] = sx.get_str(p, 2)
        lib = libs[lib_id]
        for lp in lib["pins"]:
            if lp["num"] is None:
                continue
            wx, wy = _pin_world(inst, lp["x"], lp["y"])
            pin = Pin()
            pin.ref = inst["ref"]
            pin.lib = lib_id
            pin.num = str(lp["num"])
            pin.name = lp["name"]
            pin.etype = lp["etype"]
            pin.x, pin.y = wx, wy
            pin.is_power = lib["power"]
            pin.power_out = lp["etype"] == "power_out" and lib["power"]
            inst["pins"].append(pin)
        instances.append(inst)

    # ---- wires / labels / junctions / no-connects -----------------------------
    wires = []          # (a, b)
    degenerate = 0
    for w in sx.find_all(root, "wire"):
        pts = sx.find_all(sx.find(w, "pts"), "xy")
        pts = [(sx.get_f(p, 1), sx.get_f(p, 2)) for p in pts]
        for a, b in zip(pts, pts[1:]):
            if abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9:
                degenerate += 1
                continue
            wires.append((a, b))
    labels = []         # (name, x, y)
    for kind in ("label", "global_label", "hierarchical_label"):
        for l in sx.find_all(root, kind):
            at = sx.find(l, "at")
            labels.append((sx.get_str(l, 1), sx.get_f(at, 1), sx.get_f(at, 2), kind))
    junctions = []
    for j in sx.find_all(root, "junction"):
        at = sx.find(j, "at")
        junctions.append((sx.get_f(at, 1), sx.get_f(at, 2)))
    noconnects = []
    for nc in sx.find_all(root, "no_connect"):
        at = sx.find(nc, "at")
        noconnects.append((sx.get_f(at, 1), sx.get_f(at, 2)))

    # ---- geometric connectivity ------------------------------------------------
    def on_seg(p, a, b):
        """point exactly on segment (within tolerance)"""
        cross = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        if abs(cross) > 1e-4:
            return False
        dot = (p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])
        L = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
        return -1e-6 <= dot <= L + 1e-6

    parent = {}

    def find(n):
        while parent.setdefault(n, n) != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    NW = len(wires)
    wire_nodes = [("w", i) for i in range(NW)]
    # wire-wire: shared endpoints or endpoint on interior
    for i in range(NW):
        ai, bi = wires[i]
        for j in range(i + 1, NW):
            aj, bj = wires[j]
            hit = (ai == aj or ai == bj or bi == aj or bi == bj
                   or on_seg(ai, aj, bj) or on_seg(bi, aj, bj)
                   or on_seg(aj, ai, bi) or on_seg(bj, ai, bi))
            if hit:
                union(("w", i), ("w", j))
    # junctions: merge every wire passing through the dot
    for (jx, jy) in junctions:
        hit = [i for i in range(NW) if on_seg((jx, jy), wires[i][0], wires[i][1])]
        for i in hit[1:]:
            union(("w", hit[0]), ("w", i))

    # pin-wire / pin-pin
    all_pins = [p for inst in instances for p in inst["pins"]]
    for pi, pin in enumerate(all_pins):
        node = ("p", pi)
        for i in range(NW):
            if on_seg((pin.x, pin.y), wires[i][0], wires[i][1]):
                union(node, ("w", i))
        for pj in range(pi):
            o = all_pins[pj]
            if abs(o.x - pin.x) < TOL and abs(o.y - pin.y) < TOL:
                union(node, ("p", pj))

    # ---- name assignment -----------------------------------------------------
    comp_names = {}   # root -> set of names

    def add_name(node, name):
        r = find(node)
        comp_names.setdefault(r, set()).add(name)

    # labels: attach to wire or pin at that position
    for (name, lx, ly, kind) in labels:
        attached = False
        for i in range(NW):
            if on_seg((lx, ly), wires[i][0], wires[i][1]):
                add_name(("w", i), name)
                attached = True
        for pi, pin in enumerate(all_pins):
            if abs(pin.x - lx) < TOL and abs(pin.y - ly) < TOL:
                add_name(("p", pi), name)
                attached = True
        if not attached:
            raise ValueError(f"label {name!r} at ({lx},{ly}) floats on nothing")

    # power pins: global net by pin name or by Value (power_in with empty name)
    for pi, pin in enumerate(all_pins):
        if not pin.is_power:
            continue
        inst = next(i for i in instances if i["ref"] == pin.ref)
        if pin.name:
            add_name(("p", pi), pin.name)
        elif pin.etype == "power_in":
            add_name(("p", pi), inst["value"])

    # ---- build netlist -----------------------------------------------------------
    nets = {}      # name -> set of (ref, pin)
    unlabeled = []
    for pi, pin in enumerate(all_pins):
        if pin.ref is None or pin.ref.startswith("#"):
            continue  # power/flag symbols themselves don't join netlists as parts
        r = find(("p", pi))
        names = comp_names.get(r, set())
        if not names:
            unlabeled.append(pin)
            continue
        if len(names) > 1:
            raise ValueError(f"pin {pin.ref}/{pin.num} sits on multiple names: {sorted(names)}")
        name = next(iter(names))
        nets.setdefault(name, set()).add(f"{pin.ref}/{pin.num}")

    # no-connect check: every NC marker must sit on exactly one unconnected pin
    nc_report = []
    for (nx, ny) in noconnects:
        hits = [pi for pi, pin in enumerate(all_pins)
                if abs(pin.x - nx) < TOL and abs(pin.y - ny) < TOL]
        if len(hits) != 1:
            nc_report.append(f"no_connect at ({nx},{ny}) does not land on exactly one pin ({len(hits)})")

    return {
        "nets": {k: sorted(v) for k, v in nets.items()},
        "unlabeled_pins": [f"{p.ref}/{p.num}@({p.x:.2f},{p.y:.2f})" for p in unlabeled],
        "nc_report": nc_report,
        "degenerate_wires": degenerate,
        "instances": instances,
    }


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    out = load(os.path.join(here, "..", "..", "m7sd-module-v0.1.kicad_sch"))
    print(f"{len(out['nets'])} named nets")
    for k in sorted(out["nets"]):
        print(f"  {k:16s} {out['nets'][k]}")
    print("unlabeled pins:", out["unlabeled_pins"])
    print("nc report:", out["nc_report"])
    json.dump(out["nets"], open(os.path.join(here, "sch-nets.json"), "w"), indent=1)
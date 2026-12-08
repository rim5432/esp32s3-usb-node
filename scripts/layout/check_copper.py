"""Offline checks on the board's copper (``dump_copper.py`` writes .jitx/copper.json).

Connectivity is solved on geometry alone. Copper on one layer that shares area
is one piece; the layers of a via or of a through-hole pad are one piece (a
via is told by its key and its place: the stitch vias share a key). A
net is joined when all of its pads lie on one piece. The net the runtime
reports for a trace is never used to join anything (it reports both traces of
the west USB pair as D+), only to name copper in the reports; where it
reports none, the trace takes the net of the pads and vias it is joined to.

Two views: ``routed`` (traces, vias, control point copper and pads) and
``with_planes`` (the same plus pour fills). Copper that meets on a boundary
only, with no shared area, is a ``touch_only`` joint: listed, not joined. Two
nets with pads on one piece is a short.

Clearance: on every copper layer, copper of two nets closer than the rule
(pours included). The two lines of the USB pair (and the copper the runtime
leaves unlabelled on it) are held to the pair's own spacing instead, the
structure of their DiffPairConstraint; the traces of one coupled route and
the two sides of one control point are left out, being one line. Gaps inside
the pair that fall short of the single-ended rule are listed apart
(``pair``), not counted as violations.

Holes: copper of another net, on any layer, closer than the copper-to-hole
rule to a hole's edge. A pad's or a via's own copper may sit next to its
hole; next to a board cutout (a mounting hole, the receptacle's peg slots)
nothing may. And two holes closer than JLCPCB's hole-to-hole rule, edge to
edge (``hole_spacing``).

``python scripts/layout/check_copper.py [.jitx/copper.json] [clearance_mm]
[hole_clearance_mm]`` prints all of it; with two item keys more it prints the
copper path between those pads (``Board.trace``).
"""

import heapq
import json
import sys
from math import pi

from shapely import STRtree
from shapely.wkt import loads

EPS = 1e-9
"""Shared area below this is a boundary touch, not a joint."""
TOL = 0.005
"""Below a rule by less than this is the rule, at the router's grid."""
HOLE_RULE = 0.254
"""JLCPCB's copper-to-hole floor (``JLCPCBRules.min_copper_hole_space``)."""
PAD_HOLE_RULE = 0.45
"""JLCPCB's hole-to-hole minimum once a component hole is involved: a pad's,
a tab slot's, a board cutout's. (``JLCPCBRules.min_hole_to_hole`` says 0.5.)"""
VIA_HOLE_RULE = 0.2
"""The same between two vias on a four-layer board."""

PAIR = ("USB_DP", "USB_DM")
"""The differential pair's nets."""

PAIR_GAP = 0.09
"""The pair's spacing (``JLC04161H_1080.DRS_90``)."""


def tag(item: dict) -> str:
    return f"{item['kind']} {item['key']}"


def _owner(hole: dict) -> str:
    """The key of the pad or via a hole belongs to."""
    return hole["key"][: -len(".cutout")] if hole["key"].endswith(".cutout") else hole["key"]


def _how(hole: dict) -> str:
    return "plated" if hole["plated"] else "not plated"


class Join:
    """The items of one view, joined into pieces: a union-find with the graph
    of the joints (which item overlaps which, and by how much area)."""

    def __init__(self, items: list[dict], planes: bool):
        self.items = items
        self.parent = list(range(len(items)))
        self.graph: dict[int, list[tuple[int, float]]] = {}
        self.touch_only: list[tuple[int, int]] = []
        keep = [
            i
            for i, it in enumerate(items)
            if it["kind"] != "hole" and (planes or it["kind"] != "pour")
        ]
        # A via's and a through-hole pad's layers are one piece. The stitch
        # vias the rule makes share one key, so a via is told by its place too.
        first_of: dict[tuple, int] = {}
        for i in keep:
            kind = items[i]["kind"]
            if kind in ("via", "pad"):
                place = (
                    tuple(round(c, 3) for c in items[i]["geom"].centroid.coords[0])
                    if kind == "via"
                    else None
                )
                j = first_of.setdefault((kind, items[i]["key"], place), i)
                if j != i:
                    self.union(i, j)
                    self.graph.setdefault(i, []).append((j, 0.0))
                    self.graph.setdefault(j, []).append((i, 0.0))
        by_layer: dict[int, list[int]] = {}
        for i in keep:
            by_layer.setdefault(items[i]["layer"], []).append(i)
        for ids in by_layer.values():
            geoms = [items[i]["geom"] for i in ids]
            tree = STRtree(geoms)
            for a, ga in enumerate(geoms):
                for b in tree.query(ga, predicate="intersects"):
                    if b <= a:
                        continue
                    i, j = ids[a], ids[b]
                    shared = ga.intersection(geoms[b]).area
                    if shared > EPS:
                        self.union(i, j)
                        self.graph.setdefault(i, []).append((j, shared))
                        self.graph.setdefault(j, []).append((i, shared))
                    else:
                        self.touch_only.append((i, j))

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _length(item: dict) -> float:
    """How far a signal runs along an item: a trace's centreline, a control
    point's longer side, nothing for pads and vias."""
    g = item["geom"]
    if item["kind"] == "trace":
        if item.get("points"):
            pts = item["points"]
            return sum(
                ((pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2) ** 0.5
                for i in range(len(pts) - 1)
            )
        width = item.get("width")
        if width:
            return max((g.area - pi * width * width / 4) / width, 0.0)
        return 0.0
    if item["kind"] == "point":
        x0, y0, x1, y1 = g.minimum_rotated_rectangle.bounds
        return max(x1 - x0, y1 - y0)
    return 0.0


class Board:
    """The copper and holes of one dump, joined in both views, with the
    clearances."""

    def __init__(self, items: list[dict], clearance: float = 0.2, hole_rule: float = HOLE_RULE):
        for item in items:
            item["geom"] = loads(item["wkt"]).buffer(0)
        self.items = items
        self._index = {id(item): i for i, item in enumerate(items)}
        self.copper = [it for it in items if it["kind"] != "hole"]
        self.holes = [it for it in items if it["kind"] == "hole"]
        self.pads = [it for it in self.copper if it["kind"] == "pad" and it["net"]]
        self.views = {"routed": Join(items, False), "with_planes": Join(items, True)}
        self._infer_nets()
        self._mark_pair()
        self.clearance = self._clearance(clearance)
        self.hole_clearance = self._holes(hole_rule)
        self.hole_spacing = self._hole_spacing()

    def _infer_nets(self) -> None:
        """Give a trace or control point the runtime left without a net the
        net of the pads and vias it is joined to, when they name one. The
        runtime drops the net of a route on a re-capture; ``label`` keeps what
        it said."""
        join = self.views["routed"]
        named: dict[int, set[str]] = {}
        for it in self.copper:
            if it["kind"] in ("pad", "via") and it["net"]:
                named.setdefault(join.find(self._at(it)), set()).add(it["net"])
        for it in self.copper:
            it["label"] = it["net"]
            if it["net"] is None and it["kind"] in ("trace", "point"):
                found = named.get(join.find(self._at(it)), set())
                if len(found) == 1:
                    it["net"] = next(iter(found))

    def _mark_pair(self) -> None:
        """Copper on the pair: by its net, or unlabelled and jointed to it (the
        runtime leaves the pair's control point copper without a net)."""
        named = [it for it in self.copper if it["net"] in PAIR]
        for it in self.copper:
            it["pair"] = it["net"] in PAIR
        if not named:
            return
        tree = STRtree([it["geom"] for it in named])
        for it in self.copper:
            if it["pair"] or it["net"] is not None or it["kind"] == "pour":
                continue
            for b in tree.query(it["geom"], predicate="intersects"):
                if it["geom"].intersection(named[b]["geom"]).area > EPS:
                    it["pair"] = True
                    break

    def _at(self, item: dict) -> int:
        return self._index[id(item)]

    def _groups(self, view: str) -> dict[str, list[list[dict]]]:
        join = self.views[view]
        groups: dict[str, dict[int, list[dict]]] = {}
        for pad in self.pads:
            groups.setdefault(pad["net"], {}).setdefault(join.find(self._at(pad)), []).append(pad)
        return {net: list(g.values()) for net, g in groups.items()}

    def connectivity(self) -> dict:
        out: dict = {}
        for view in self.views:
            join = self.views[view]
            groups = self._groups(view)
            split = {
                net: [[pad["key"] for pad in g] for g in gs]
                for net, gs in groups.items()
                if len(gs) > 1
            }
            nets_of: dict[int, set[str]] = {}
            for pad in self.pads:
                nets_of.setdefault(join.find(self._at(pad)), set()).add(pad["net"])
            shorts = set()
            for nets in nets_of.values():
                for a in nets:
                    shorts.update(f"{a} + {b}" for b in nets if a < b)
            mismatched = sorted(
                {
                    tag(it)
                    for it in self.copper
                    if it["kind"] in ("trace", "point")
                    and it["label"]
                    and join.find(self._at(it)) in nets_of
                    and it["label"] not in nets_of[join.find(self._at(it))]
                }
            )
            out[view] = {
                "nets": len(groups),
                "joined": sum(1 for gs in groups.values() if len(gs) == 1),
                "airwires": sum(len(gs) - 1 for gs in groups.values()),
                "split": split,
                "shorts": sorted(shorts),
                "label_mismatch": mismatched,
                "unlabelled": sorted(
                    {
                        tag(it)
                        for it in self.copper
                        if it["kind"] in ("trace", "point")
                        and it["label"] is None
                        and not it["pair"]
                    }
                ),
                "touch_only": [
                    [tag(self.items[i]), tag(self.items[j])] for i, j in join.touch_only
                ],
            }
        return out

    def _clearance(self, rule: float) -> dict:
        out = []
        pair = []
        nominal = rule
        by_layer: dict[int, list[int]] = {}
        for i, it in enumerate(self.copper):
            by_layer.setdefault(it["layer"], []).append(i)
        for layer, ids in by_layer.items():
            geoms = [self.copper[i]["geom"] for i in ids]
            tree = STRtree(geoms)
            for a, ga in enumerate(geoms):
                for b in tree.query(ga, predicate="dwithin", distance=rule):
                    if b <= a:
                        continue
                    first, second = self.copper[ids[a]], self.copper[ids[b]]
                    if first["net"] is not None and first["net"] == second["net"]:
                        continue
                    if first["key"] == second["key"] and (first["kind"], second["kind"]) in (
                        ("trace", "trace"),
                        ("point", "point"),
                    ):
                        continue
                    gap = ga.distance(geoms[b])
                    both = {
                        "layer": layer,
                        "nets": [first["net"], second["net"]],
                        "gap_mm": round(gap, 4),
                        "a": tag(first),
                        "b": tag(second),
                    }
                    if first["pair"] and second["pair"]:
                        # One line's pieces overlap where they join.
                        if gap > EPS and gap < rule - TOL:
                            pair.append(both)
                        continue
                    if gap < rule - TOL:
                        out.append(both)
                    else:
                        nominal = min(nominal, gap)
        pair.sort(key=lambda v: v["gap_mm"])
        out.sort(key=lambda v: v["gap_mm"])
        gaps = [v["gap_mm"] for v in pair]
        return {
            "rule_mm": rule,
            "violations": out,
            "count": len(out),
            "closest_nominal_mm": round(nominal, 4),
            "pair": {
                "gap_mm": PAIR_GAP,
                "count": len(pair),
                "min_gap_mm": min(gaps) if gaps else None,
                "sub_rule": pair,
            },
        }

    def _holes(self, rule: float) -> dict:
        """Copper within ``rule`` of a hole's edge, on any layer."""
        out = []
        geoms = [it["geom"] for it in self.copper]
        tree = STRtree(geoms)
        for hole in self.holes:
            owner = _owner(hole)
            for b in tree.query(hole["geom"], predicate="dwithin", distance=rule):
                it = self.copper[b]
                if it["key"] == owner or (hole["net"] is not None and it["net"] == hole["net"]):
                    continue
                gap = hole["geom"].distance(it["geom"])
                if gap < rule - TOL:
                    out.append(
                        {
                            "layer": it["layer"],
                            "net": it["net"],
                            "gap_mm": round(gap, 4),
                            "copper": tag(it),
                            "hole": f"{hole['key']} ({_how(hole)}, {hole['net']})",
                        }
                    )
        out.sort(key=lambda v: v["gap_mm"])
        return {"rule_mm": rule, "violations": out, "count": len(out), "holes": len(self.holes)}

    def _hole_spacing(self) -> dict:
        """Two holes closer than JLCPCB's hole-to-hole rule, edge to edge. Two
        vias may come nearer than a via and a pad, a slot or a cutout may."""
        via_keys = {it["key"] for it in self.copper if it["kind"] == "via"}
        out = []
        closest: dict[str, float] = {}
        for a, first in enumerate(self.holes):
            for second in self.holes[a + 1 :]:
                gap = first["geom"].distance(second["geom"])
                kind = (
                    "via_via"
                    if _owner(first) in via_keys and _owner(second) in via_keys
                    else "other"
                )
                closest[kind] = min(closest.get(kind, gap), gap)
                if gap < (VIA_HOLE_RULE if kind == "via_via" else PAD_HOLE_RULE) - TOL:
                    out.append(
                        {
                            "kind": kind,
                            "gap_mm": round(gap, 4),
                            "a": f"{first['key']} ({_how(first)})",
                            "b": f"{second['key']} ({_how(second)})",
                        }
                    )
        out.sort(key=lambda v: v["gap_mm"])
        return {
            "rules_mm": {"via_via": VIA_HOLE_RULE, "other": PAD_HOLE_RULE},
            "violations": out,
            "count": len(out),
            "closest_mm": {k: round(v, 4) for k, v in closest.items()},
            "holes": len(self.holes),
        }

    def chain(self, start: str, end: str) -> list[int] | None:
        """The item indexes of the copper path from the pad ``start`` to the
        pad ``end`` (both item keys), or None when there is none: the shortest
        path, so it reads a route right only where the copper offers no
        shortcut."""
        join = self.views["routed"]

        def is_pad(i: int, key: str) -> bool:
            return self.items[i]["kind"] == "pad" and self.items[i]["key"] == key

        first = next((i for i in range(len(self.items)) if is_pad(i, start)), None)
        if first is None:
            return None
        dist = {first: 0.0}
        pred: dict[int, int] = {}
        queue = [(0.0, first)]
        while queue:
            d, i = heapq.heappop(queue)
            if d > dist.get(i, d):
                continue
            if i != first and is_pad(i, end):
                chain = [i]
                while chain[-1] != first:
                    chain.append(pred[chain[-1]])
                chain.reverse()
                return chain
            for j, _ in join.graph.get(i, []):
                far = d + (_length(self.items[j]) if self.items[j]["kind"] == "trace" else 0.0)
                if far < dist.get(j, float("inf")):
                    dist[j] = far
                    pred[j] = i
                    heapq.heappush(queue, (far, j))
        return None

    def trace(self, start: str, end: str) -> dict | None:
        """``chain`` measured: its length, vias, layers and the length on each
        layer. The length runs along the trace centrelines; through a control
        point's copper, from where the path enters it to where it leaves."""
        chain = self.chain(start, end)
        return None if chain is None else self.measure(chain)

    def measure(self, chain: list[int]) -> dict:
        total = 0.0
        per_layer: dict[int, float] = {}
        for n, i in enumerate(chain):
            item = self.items[i]
            if item["kind"] == "trace":
                piece = _length(item)
            elif item["kind"] == "point" and 0 < n < len(chain) - 1:
                g = item["geom"]
                piece = g.intersection(self.items[chain[n - 1]]["geom"]).centroid.distance(
                    g.intersection(self.items[chain[n + 1]]["geom"]).centroid
                )
            else:
                continue
            total += piece
            per_layer[item["layer"]] = per_layer.get(item["layer"], 0.0) + piece
        return {
            "length_mm": round(total, 3),
            "vias": len({self.items[k]["key"] for k in chain if self.items[k]["kind"] == "via"}),
            "layers": sorted(layer + 1 for layer in per_layer),
            "length_per_layer_mm": {
                layer + 1: round(v, 3) for layer, v in sorted(per_layer.items())
            },
        }


def analyse(items: list[dict], clearance: float = 0.2, hole_rule: float = HOLE_RULE) -> dict:
    board = Board(items, clearance, hole_rule)
    return {
        **board.connectivity(),
        "clearance": board.clearance,
        "hole_clearance": board.hole_clearance,
        "hole_spacing": board.hole_spacing,
    }


def main() -> None:
    items = json.load(
        open(sys.argv[1] if len(sys.argv) > 1 else ".jitx/copper.json", encoding="utf-8")
    )
    if len(sys.argv) > 5:
        print(json.dumps(Board(items).trace(sys.argv[4], sys.argv[5]), indent=1))
        return
    rule = float(sys.argv[2]) if len(sys.argv) > 2 else 0.2
    holes = float(sys.argv[3]) if len(sys.argv) > 3 else HOLE_RULE
    print(json.dumps(analyse(items, rule, holes), indent=1))


if __name__ == "__main__":
    main()

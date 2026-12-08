"""What the fab will see: DFM checks read from the exported packet's own files.

    python -I scripts/gerber/check_packet.py <folder holding the packet's files> [report.json]

``scripts/audit_board.py`` checks the design's rules on the design's copper,
inside a design session. This reads the Gerber and drill files of an exported
packet instead, which is where three things exist that the design's geometry
never showed on this board: a receptacle turned to face into the board, mask
openings with no dam between them, and a via over a drill slot. The limits are
JLCPCB's published capabilities (jlcpcb.com/capabilities/pcb-capabilities,
read 2026-12-08) for a 4-layer board with 1 oz outer copper and green mask:

- Pad hole-to-hole 0.45 mm; via hole-to-hole 0.20 mm (drill edge to edge).
- Copper 0.2 mm from a routed board edge. (The board holds itself to 0.3.)
- Soldermask bridge 0.10 mm; a mask opening 0.09 mm from copper of another net.
- Legend: line width 0.15 mm (the exporter strokes text at a tenth of its
  height, so 0.15 mm is the 1.0 mm text height too), and 0.15 mm from a mask
  opening: printed over an opening, or within 0.15 mm of another part's. A
  part's own outline within 0.15 mm of its own lands is counted, not failed.

and one rule of the board's own: a connector that mates with a cable puts its
mating face 0.5 to 1.5 mm past the board edge it faces, with every pin on the
board (``EDGE_MOUNTED``). Read too, for the order: which vias sit in a
soldered land (``vias_in_pads``), a process JLCPCB treats as extra on four
layers.
"""

from __future__ import annotations

import json
import shutil
import sys
import zipfile
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rs274x
from jitxlib.gerber.format import font
from rs274x import Gerber, Object
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from esp32s3_node.designs import legend as names

TOL = 0.005
"""Below a limit by less than this is the limit: the files carry microns."""

HOLE_TO_HOLE = {"pad": 0.45, "via": 0.20}
COPPER_TO_EDGE = 0.2
MASK_BRIDGE = 0.10
MASK_TO_COPPER = 0.09
LEGEND_WIDTH = 0.15
LEGEND_HEIGHT = 1.0
LEGEND_TO_MASK = 0.15
LEGEND_TO_LEGEND = 0.15
"""The board's own rule with the last: how far a part's name keeps from every
other line of legend, that two never read as one."""

LEGEND_TO_EDGE = 0.2
LEGEND_TO_HOLE = 0.3
"""The board's own rules for its names: how far a name keeps from the routed
edge and from the rim of a mounting hole or a shell slot, mm."""

LABEL_REACH = 4.5
"""How far a name's centre may be from its own part's outline, mm. A header's
name sits under its pin names, 4.3 mm below its outline; the module's, over
its body, is the next farthest."""

EDGE_MOUNTED = {"USB-C receptacle": 0.5}
"""Parts whose mating face must stand past the board edge, by LCSC part number
(its value in ``comp_*.gbr``'s ``.CMPN`` is the part's own): the least
overhang allowed, in mm. The most is 1.5 mm: the drawing's recommended PCB
edge sits 1.0 mm behind the receptacle's front."""

LCSC_OF = {"USB-C receptacle": "C165948"}
"""Each edge-mounted part's LCSC number, as ``comp_*.gbr`` does not carry it."""

MPN = {"C165948": "TYPE-C-31-M-12"}
"""LCSC number to the MPN ``comp_*.gbr`` writes in ``.CMPN``."""

LAND_FUNCTIONS = ("ComponentPad", "SMDPad")
"""The aperture functions the exporter gives a land on a copper layer (a via
is ``ViaPad``)."""

OFF_BOARD_OK = ("ESP32-S3-WROOM-1", "TYPE-C-31-M-12")
"""Part numbers whose legend may leave the board, by prefix of the MPN: the
module's outline runs round its antenna, which stands past the left edge, and
the receptacle's outline closes at its mating face, 1 mm past the right."""


def _refdes(obj: Object) -> str | None:
    """The part an object belongs to: from ``.C``, or for the pins the
    component layer and the copper write after ``%TD*%``, from ``.P``."""
    return obj.component or (obj.attrs["P"].partition(",")[0] if obj.attrs.get("P") else None)


def _find(folder: Path, *ends: str) -> Path | None:
    for path in sorted(folder.iterdir()):
        if path.name.upper().endswith(tuple(e.upper() for e in ends)):
            return path
    return None


def packet_folder(path: str | Path) -> Path:
    """The folder holding a packet's files.

    The exporter leaves one ``*-gerber.zip``; give this either that zip, the
    folder holding it, or an already-unpacked folder. A zip is unpacked into a
    sibling folder named after it (``...-gerber``), so the report can name where
    it read from.
    """
    path = Path(path)
    if path.is_file() and path.suffix.lower() == ".zip":
        return _unpack(path)
    if path.is_dir() and _find(path, ".GTL") is None:
        archives = sorted(path.glob("*.zip"))
        if archives:
            return _unpack(archives[0])
    return path


def _unpack(archive: Path) -> Path:
    target = archive.with_name(archive.stem)
    if target.exists():
        shutil.rmtree(target)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(target)
    return target


class Packet:
    """The files of one exported packet, read."""

    def __init__(self, folder: str | Path):
        self.folder = packet_folder(folder)
        f = self.folder
        self.outline_file = _find(f, ".GKO")
        self.top_copper = Gerber(_find(f, ".GTL"))
        self.top_mask = Gerber(_find(f, ".GTS"))
        self.top_legend = Gerber(_find(f, ".GTO"))
        self.components = Gerber(_find(f, "comp_top.gbr"))
        self.bottom_copper = Gerber(_find(f, ".GBL"))
        self.bottom_mask = Gerber(_find(f, ".GBS"))
        bottom_legend = _find(f, ".GBO")
        self.bottom_legend = Gerber(bottom_legend) if bottom_legend else None
        self.holes = rs274x.read_drill(_find(f, "-PTH.XLN"), plated=True) + rs274x.read_drill(
            _find(f, "-NPTH.XLN"), plated=False
        )
        # The outline is one closed path, written as a run of strokes that
        # each start where the last one ended.
        coords: list[tuple[float, float]] = []
        for stroke in Gerber(self.outline_file).strokes():
            assert stroke.path is not None
            coords.extend(
                pt
                for pt in stroke.path.coords
                if not coords or Point(coords[-1]).distance(Point(pt)) > 1e-9
            )
        self.board = Polygon(coords).buffer(0)
        assert self.board.is_valid and not self.board.is_empty, "the outline did not close"

    def components_of(self) -> dict[str, dict]:
        """Per reference designator: courtyard, pin flashes, part number."""
        out: dict[str, dict] = {}
        for o in self.components.objects:
            refdes = _refdes(o)
            if refdes is None:
                continue
            entry = out.setdefault(refdes, {"courtyard": [], "pins": [], "mpn": ""})
            if o.aperture is not None and "Courtyard" in o.aperture.attrs.get("AperFunction", ""):
                entry["courtyard"].append(o.geom)
            elif "ComponentPin" in o.aperture.attrs.get("AperFunction", ""):
                entry["pins"].append(o)
            if o.attrs.get("CMPN"):
                entry["mpn"] = o.attrs["CMPN"]
        return out


# -- checks -------------------------------------------------------------------


def hole_spacing(packet: Packet) -> dict:
    """Drill edge to drill edge, over every pair of holes."""
    holes = packet.holes

    def kind(hole) -> str:
        return "via" if hole.function == "ViaDrill" else "pad"

    rows = []
    for a, b in combinations(holes, 2):
        gap = a.geom.distance(b.geom)
        limit = HOLE_TO_HOLE["pad"] if "pad" in (kind(a), kind(b)) else HOLE_TO_HOLE["via"]
        rows.append(
            {
                "gap_mm": round(gap, 4),
                "limit_mm": limit,
                "a": str(a),
                "b": str(b),
                "kinds": f"{kind(a)}/{kind(b)}",
            }
        )
    rows.sort(key=lambda r: r["gap_mm"])
    bad = [r for r in rows if r["gap_mm"] < r["limit_mm"] - TOL]
    return {
        "holes": len(holes),
        "vias": sum(1 for h in holes if kind(h) == "via"),
        "closest": rows[:12],
        "violations": bad,
        "count": len(bad),
    }


def copper_to_edge(packet: Packet) -> dict:
    rows = []
    for name, image in (("top", packet.top_copper), ("bottom", packet.bottom_copper)):
        paint = image.paint()
        outside = paint.difference(packet.board)
        gap = packet.board.exterior.distance(paint) if outside.is_empty else 0.0
        rows.append(
            {"side": name, "closest_mm": round(gap, 4), "outside_board_mm2": round(outside.area, 5)}
        )
    bad = [
        r for r in rows if r["closest_mm"] < COPPER_TO_EDGE - TOL or r["outside_board_mm2"] > 1e-6
    ]
    return {"rule_mm": COPPER_TO_EDGE, "sides": rows, "violations": bad, "count": len(bad)}


def _openings(image: Gerber) -> list[tuple[str, object]]:
    """One geometry per mask opening, named by its component: the pieces of one
    opening touch, pieces of different openings never do."""
    groups: list[tuple[str, list]] = []
    for o in image.objects:
        if o.polarity != "D" or o.geom.is_empty:
            continue
        for g in groups:
            if g[0] == o.component and g[1][-1].distance(o.geom) < 1e-6:
                g[1].append(o.geom)
                break
        else:
            groups.append((o.component, [o.geom]))
    return [(name, unary_union(geoms)) for name, geoms in groups]


def mask_dams(packet: Packet) -> dict:
    """The copper left between two mask openings on one side."""
    out = {}
    for side, image in (("top", packet.top_mask), ("bottom", packet.bottom_mask)):
        openings = _openings(image)
        geoms = [g for _, g in openings]
        tree = STRtree(geoms)
        rows = []
        for i, (name, g) in enumerate(openings):
            for j in tree.query(g, predicate="dwithin", distance=MASK_BRIDGE):
                if j <= i:
                    continue
                gap = g.distance(geoms[j])
                if gap < MASK_BRIDGE - TOL:
                    x, y = g.centroid.coords[0]
                    rows.append(
                        {
                            "gap_mm": round(gap, 4),
                            "between": [name, openings[j][0]],
                            "at_mm": [round(x, 3), round(y, 3)],
                        }
                    )
        rows.sort(key=lambda r: r["gap_mm"])
        out[side] = {"openings": len(openings), "violations": rows, "count": len(rows)}
    return {"rule_mm": MASK_BRIDGE, **out, "count": sum(s["count"] for s in out.values())}


def mask_over_copper(packet: Packet) -> dict:
    """Copper of a net the opening's own part does not carry, inside the
    opening or within JLCPCB's clearance of it."""
    parts = packet.components_of()
    nets_of = {refdes: {p.net for p in entry["pins"] if p.net} for refdes, entry in parts.items()}
    image = packet.top_copper
    clear = unary_union(
        [o.geom for o in image.objects if o.polarity == "C" and not o.geom.is_empty]
    )
    by_net: dict[str, list] = {}
    for o in image.objects:
        if o.polarity == "D" and o.net and not o.geom.is_empty:
            by_net.setdefault(o.net, []).append(o.geom)
    paint_of = {
        net: (union.difference(clear) if not clear.is_empty else union)
        for net, union in ((net, unary_union(geoms)) for net, geoms in by_net.items())
    }
    rows = []
    for name, g in _openings(packet.top_mask):
        own = nets_of.get(name, set())
        for net, paint in paint_of.items():
            if net in own:
                continue
            gap = g.distance(paint)
            if gap < MASK_TO_COPPER - TOL:
                near = (
                    g.intersection(paint.buffer(LEGEND_TO_MASK))
                    if gap < 1e-9
                    else paint.buffer(gap + 1e-6).intersection(g.buffer(gap + 1e-6))
                )
                x, y = near.centroid.coords[0] if not near.is_empty else g.centroid.coords[0]
                rows.append(
                    {
                        "opening": name,
                        "copper_net": net,
                        "gap_mm": round(gap, 4),
                        "at_mm": [round(x, 3), round(y, 3)],
                    }
                )
    rows.sort(key=lambda r: r["gap_mm"])
    return {"rule_mm": MASK_TO_COPPER, "violations": rows, "count": len(rows)}


def legend(packet: Packet) -> dict:
    """Stroke widths, legend over a mask opening or too near another part's,
    and legend off the board."""
    mpn_of = {refdes: entry["mpn"] for refdes, entry in packet.components_of().items()}
    out = {}
    for side, image in (("top", packet.top_legend), ("bottom", packet.bottom_legend)):
        if image is None:
            continue
        openings = _openings(packet.top_mask if side == "top" else packet.bottom_mask)
        names = [name for name, _ in openings]
        geoms = [g for _, g in openings]
        tree = STRtree(geoms)
        over, near, gone = [], [], []
        for o in image.objects:
            if o.polarity != "D" or o.geom.is_empty:
                continue
            who = o.component or "board text"
            for j in tree.query(o.geom, predicate="dwithin", distance=LEGEND_TO_MASK):
                gap = o.geom.distance(geoms[j])
                if gap >= LEGEND_TO_MASK - TOL:
                    continue
                shared = o.geom.intersection(geoms[j]).area
                x, y = (
                    o.geom.intersection(geoms[j]).centroid.coords[0]
                    if shared > 1e-4
                    else o.geom.centroid.coords[0]
                )
                row = {
                    "legend": who,
                    "opening": names[j],
                    "gap_mm": round(gap, 4),
                    "overlap_mm2": round(shared, 4),
                    "at_mm": [round(x, 3), round(y, 3)],
                }
                # Printed over an opening (the fab clips it there), or beside
                # another part's land (it reads as that part's outline).
                (over if shared > 1e-4 or names[j] != who else near).append(row)
            off = o.geom.difference(packet.board)
            if off.area > 1e-6 and not (
                o.component and mpn_of.get(o.component, "").startswith(OFF_BOARD_OK)
            ):
                x, y = off.centroid.coords[0]
                gone.append(
                    {
                        "legend": who,
                        "off_board_mm2": round(off.area, 4),
                        "at_mm": [round(x, 3), round(y, 3)],
                    }
                )
        over.sort(key=lambda r: (r["legend"], r["opening"]))
        near.sort(key=lambda r: r["gap_mm"])
        strokes = list(image.strokes())
        narrow = [o for o in strokes if o.width is not None and o.width < LEGEND_WIDTH - TOL]
        out[side] = {
            "objects": len(image.objects),
            "stroke_widths_mm": sorted({round(o.width, 4) for o in strokes if o.width is not None}),
            "thin_strokes": len(narrow),
            "thin_by": sorted({f"{o.component or 'board text'} {o.width:.3f} mm" for o in narrow}),
            "over_mask": over,
            "own_lands_near": len(near),
            "own_lands_closest_mm": near[0]["gap_mm"] if near else None,
            "off_board": gone,
            "count": len(narrow) + len(over) + len(gone),
        }
    return {
        "line_width_mm": LEGEND_WIDTH,
        "to_mask_mm": LEGEND_TO_MASK,
        **out,
        "count": sum(s["count"] for s in out.values()),
    }


def _labels() -> list[tuple]:
    """Every name the board prints: designator, centre, side, kind, ink. A
    text name's strokes are the exporter's font's, at the anchor it will give
    them; a small name's are its own polylines."""
    out = []
    for name, x, y in names.TEXT_LABELS:
        w, h = font.extents(name, names.TEXT_SIZE)
        strokes = font.strokes(name, names.TEXT_SIZE, (x - w / 2, y - h / 2))
        ink = [LineString(s).buffer(font.stroke_width(names.TEXT_SIZE) / 2) for s in strokes]
        out.append((name, x, y, "top", "text", unary_union(ink)))
    for side, table in (("top", names.SMALL_LABELS), ("bottom", names.SMALL_LABELS_BOTTOM)):
        for name, x, y in table:
            strokes = names.small_strokes(name, x, y, mirror=side == "bottom")
            out.append(
                (
                    name,
                    x,
                    y,
                    side,
                    "small",
                    unary_union([LineString(s).buffer(names.SMALL_STROKE / 2) for s in strokes]),
                )
            )
    return out


def refdes(packet: Packet, plan: bool = False) -> dict:
    """Every part named once, printed, over nothing and clear of other legend.

    Where the board prints each designator is ``esp32s3_node.designs.legend``.
    Each name's ink is looked for in the legend of its side (``not_printed``),
    held ``LEGEND_TO_LEGEND`` from every other line of legend there and from
    every other name (``near_legend``: two names in one another read as one)
    and ``LABEL_REACH`` from its own part. Its distance to a mask opening and to
    the board edge the ``legend`` check holds every legend object to.

    ``plan`` is for choosing the places, on a packet that may not carry the
    names yet: a name that is not found there is not a fault."""
    parts = packet.components_of()
    yards = {
        refdes: unary_union(e["courtyard"]).convex_hull
        for refdes, e in parts.items()
        if e["courtyard"]
    }
    labels = _labels()
    printed_names = [name for name, *_ in labels]
    missing = [f"no name for {refdes}" for refdes in sorted(parts) if refdes not in printed_names]
    missing += [f"{name} names no part" for name in sorted(set(printed_names) - set(parts))]
    missing += [
        f"{name} named {printed_names.count(name)} times"
        for name in sorted(set(printed_names))
        if printed_names.count(name) > 1
    ]
    holes = [h for h in packet.holes if h.diameter >= 0.8]
    rows = []
    for name, x, y, side, kind, ink in labels:
        image = packet.top_legend if side == "top" else packet.bottom_legend
        openings = [
            g for _, g in _openings(packet.top_mask if side == "top" else packet.bottom_mask)
        ]
        to_mask = min((ink.distance(g) for g in openings), default=None)
        to_hole = min((ink.distance(h.geom) for h in holes), default=None)
        to_edge = packet.board.exterior.distance(ink) if packet.board.covers(ink) else 0.0
        objects = (
            []
            if image is None
            else [o for o in image.objects if o.polarity == "D" and not o.geom.is_empty]
        )
        # The name's own legend objects lie in its ink; anything that leaves
        # it is another's, however much of it overlaps the name.
        own = [o for o in objects if o.geom.difference(ink.buffer(0.02)).area < 1e-6]
        others = [(o.geom, o.component or "board text") for o in objects if o not in own]
        others += [
            (other_ink, f"{other_name} name")
            for other_name, _, _, other_side, _, other_ink in labels
            if other_name != name and other_side == side
        ]
        gap, who = min(
            ((ink.distance(g), whose) for g, whose in others),
            key=lambda t: t[0],
            default=(None, None),
        )
        lost = ink.difference(unary_union([o.geom for o in own])).area
        reach = yards[name].distance(Point(x, y)) if name in yards else None
        faults = []
        if not plan and lost / ink.area > 0.05:
            faults.append("not_printed")
        if gap is not None and gap < LEGEND_TO_LEGEND - TOL:
            faults.append("near_legend")
        if reach is None or reach > LABEL_REACH:
            faults.append("far_from_part")
        if to_mask is not None and to_mask < LEGEND_TO_MASK - TOL:
            faults.append("near_mask")
        if to_hole is not None and to_hole < LEGEND_TO_HOLE - TOL:
            faults.append("near_hole")
        if to_edge < LEGEND_TO_EDGE - TOL:
            faults.append("near_edge")
        rows.append(
            {
                "refdes": name,
                "side": side,
                "text": kind,
                "at_mm": [x, y],
                "to_part_mm": None if reach is None else round(reach, 3),
                "to_legend_mm": None if gap is None else round(gap, 4),
                "nearest": who,
                "to_mask_mm": None if to_mask is None else round(to_mask, 4),
                "to_hole_mm": None if to_hole is None else round(to_hole, 4),
                "to_edge_mm": round(to_edge, 4),
                "printed_pct": round(100 * (1 - lost / ink.area), 1),
                "faults": faults,
            }
        )
    bad = [row for row in rows if row["faults"]]
    return {
        "to_legend_mm": LEGEND_TO_LEGEND,
        "reach_mm": LABEL_REACH,
        "to_edge_mm": LEGEND_TO_EDGE,
        "to_hole_mm": LEGEND_TO_HOLE,
        "parts": len(parts),
        "names": len(labels),
        "planned": plan,
        "missing": missing,
        "violations": bad,
        "labels": rows,
        "count": len(missing) + len(bad),
    }


def vias_in_pads(packet: Packet) -> dict:
    """Vias whose drill lies in a land's copper on the top layer: a fact for
    the order, as JLCPCB treats a via in a soldered pad as a via-in-pad job."""
    lands: dict[str, list] = {}
    for o in packet.top_copper.objects:
        refdes = _refdes(o)
        function = o.aperture.attrs.get("AperFunction", "").partition(",")[0] if o.aperture else ""
        if refdes and o.polarity == "D" and function in LAND_FUNCTIONS:
            lands.setdefault(refdes, []).append(o.geom)
    rows = []
    for hole in packet.holes:
        if hole.function == "ViaDrill":
            rows += [
                {"part": refdes, "at_mm": [round(hole.x, 2), round(hole.y, 2)]}
                for refdes, shapes in sorted(lands.items())
                if any(g.covers(hole.geom) for g in shapes)
            ]
    return {"count": len(rows), "parts": sorted({row["part"] for row in rows}), "vias": rows}


def mating(packet: Packet) -> dict:
    """Every pin on the board; every edge-mounted part's mating face past the
    edge it faces, by the overhang its entry allows and 1.5 mm at the most.
    The mating face is the courtyard edge farthest from the part's pins: a
    cable comes in where no pin is."""
    parts = packet.components_of()
    rows, pins_off = [], []
    for refdes, entry in sorted(parts.items()):
        pins = unary_union([p.geom for p in entry["pins"]]) if entry["pins"] else None
        if pins is not None and not pins.is_empty:
            gone = pins.difference(packet.board)
            if gone.area > 1e-6:
                pins_off.append(
                    {"part": refdes, "mpn": entry["mpn"], "off_board_mm2": round(gone.area, 4)}
                )
        mpn = entry["mpn"]
        lcsc = next((c for c, m in MPN.items() if m == mpn), None)
        name = next((n for n, c in LCSC_OF.items() if c == lcsc), None)
        if name is None:
            continue
        courtyard = unary_union(entry["courtyard"])
        if courtyard.is_empty or pins is None:
            rows.append({"part": refdes, "error": "no courtyard or no pins in the component layer"})
            continue
        rect = courtyard.minimum_rotated_rectangle
        coords = list(rect.exterior.coords)
        edges = [LineString([coords[i], coords[i + 1]]) for i in range(len(coords) - 1)]
        centre = pins.centroid
        face = max(edges, key=lambda e: e.distance(centre))
        mid = face.interpolate(0.5, normalized=True)
        # Outward normal: away from the pins.
        dx, dy = face.coords[-1][0] - face.coords[0][0], face.coords[-1][1] - face.coords[0][1]
        length = (dx * dx + dy * dy) ** 0.5
        nx, ny = -dy / length, dx / length
        if (mid.x - centre.x) * nx + (mid.y - centre.y) * ny < 0:
            nx, ny = -nx, -ny
        overhangs = []
        for k in range(11):
            p = face.interpolate(k / 10, normalized=True)
            probe = LineString([(p.x - nx * 20, p.y - ny * 20), (p.x + nx * 20, p.y + ny * 20)])
            hit = probe.intersection(packet.board.exterior)
            sign = -1.0 if packet.board.covers(p) else 1.0
            overhangs.append(sign * p.distance(hit))
        least, most = min(overhangs), max(overhangs)
        rows.append(
            {
                "part": refdes,
                "mpn": mpn,
                "face_centre_mm": [round(mid.x, 3), round(mid.y, 3)],
                "faces": "+x"
                if nx > 0.9
                else "-x"
                if nx < -0.9
                else "+y"
                if ny > 0.9
                else "-y"
                if ny < -0.9
                else f"({nx:.2f}, {ny:.2f})",
                "overhang_mm": [round(least, 3), round(most, 3)],
                "allowed_mm": [EDGE_MOUNTED[name], 1.5],
                "ok": least >= EDGE_MOUNTED[name] - TOL and most <= 1.5 + TOL,
            }
        )
    bad = [r for r in rows if not r.get("ok")]
    return {"edge_mounted": rows, "pins_off_board": pins_off, "count": len(bad) + len(pins_off)}


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    packet = Packet(args[0])
    if "--plan" in sys.argv[1:]:
        # Only where the names will go, read against a packet without them.
        check = refdes(packet, plan=True)
        for row in check["labels"]:
            print(
                f"  {row['refdes']:4s} {row['side']:6s} {row['text']:5s} at {row['at_mm']}"
                f"  part {row['to_part_mm']}  legend {row['to_legend_mm']} ({row['nearest']})"
                f"  mask {row['to_mask_mm']}  hole {row['to_hole_mm']}  edge {row['to_edge_mm']}"
                f" {row['faults'] or ''}"
            )
        print(
            f"names: {check['names']} for {check['parts']} parts;"
            f" missing {check['missing'] or 'none'}; faults {check['count']}"
        )
        return 1 if check["count"] else 0
    checks = {
        "hole_spacing": hole_spacing(packet),
        "copper_to_edge": copper_to_edge(packet),
        "mask_dams": mask_dams(packet),
        "mask_over_copper": mask_over_copper(packet),
        "legend": legend(packet),
        "refdes": refdes(packet),
        "mating": mating(packet),
    }
    counts = {name: c["count"] for name, c in checks.items()}
    report = {
        "packet": str(packet.folder),
        "passed": not any(counts.values()),
        "by_check": counts,
        "violations": sum(counts.values()),
        "checks": checks,
        "vias_in_pads": vias_in_pads(packet),
    }
    text = json.dumps(report, indent=1, default=str)
    if len(args) > 1:
        Path(args[1]).write_text(text, encoding="utf-8")
    print(f"packet {packet.folder.name}: {'PASS' if report['passed'] else 'FAIL'}: {counts}")
    for name, check in checks.items():
        for row in check.get("missing", []):
            print(f"  {name}.missing: {row}")
        for row in check.get("labels", []):
            if row["faults"]:
                print(f"  {name}.label: {row}")
    for name, check in checks.items():
        for key in ("violations", "over_mask", "off_board", "pins_off_board"):
            for row in check.get(key, [])[:12]:
                print(f"  {name}.{key}: {row}")
        for side in ("top", "bottom"):
            s = check.get(side)
            if isinstance(s, dict):
                for key in ("violations", "over_mask", "off_board"):
                    for row in s.get(key, [])[:12]:
                        print(f"  {name}.{side}.{key}: {row}")
                print(
                    f"  {name}.{side}: strokes {s.get('stroke_widths_mm')} thin {s.get('thin_by')};"
                    f" over a mask opening {len(s.get('over_mask', []))}, own lands within"
                    f" {LEGEND_TO_MASK} mm: {s.get('own_lands_near')}"
                    f" (closest {s.get('own_lands_closest_mm')});"
                    f" off the board {len(s.get('off_board', []))}"
                )
        for row in check.get("edge_mounted", []):
            print(f"  {name}.edge_mounted: {row}")
        if "closest" in check:
            print("  closest holes:", check["closest"][:4])
    print(f"  vias in pads: {report['vias_in_pads']['count']} in {report['vias_in_pads']['parts']}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

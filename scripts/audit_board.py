"""Audit the board the session holds and write reports/audit_report.json.

    jitx --format json design exec <TARGET> scripts/audit_board.py

Four gates, each with the numbers it rests on; ``passed`` is false when any
gate's ``ok`` is false:

- ``airwires``: every net's pads on one piece of copper, planes included, and
  no piece carrying two nets. Solved on the copper's geometry alone
  (``check_copper`` on a ``dump_copper`` dump): after a re-capture the
  runtime labels both lines of the USB pair D+, so trace labels are not read.
- ``drc``: no open issue from the runtime; no copper of two nets closer than
  the rule (the USB pair is held to its own spacing); no copper within
  JLCPCB's copper-to-hole floor of a hole; no two holes closer than JLCPCB's
  hole-to-hole rule; no copper nearer the board edge than JLCPCB's minimum;
  no via in a band the board keeps vias out of; no overlapping courtyards; no
  blocked route; no more than 8 mm of trace between the ESD array and any of
  the receptacle's data contacts (the A row's hang on the B row's through
  the L4 jumpers); no pour piece that reaches no pad or via of its net.
- ``si``: every signal constraint satisfied, and the pair matched to within
  the skew budget for a plug either way round: module pin to B-row contact
  (the constrained path, coupled on L1 through the ESD array) and module pin
  to A-row contact (the same, then the L4 jumpers: a branch the runtime's
  constraint does not see).
- ``parts``: no placeholder (``IDEAL-``) part, nothing unplaced, every header
  pin on the net its printed name stands for, and the receptacle mating off
  the board's right edge.
- ``designators``: every placed part has exactly one name on the board, in
  ``designs/legend.py``, every name is a placed part's, and each lies on the
  board. (Whether the exported legend carries each name, clear of mask
  openings and of other legend, ``scripts/gerber/check_packet.py`` reads from
  the packet.)

What each check is worth: the mating face is found from the land pattern's
own frame, the placement the session holds and the board outline, never from
the floorplan table, and ``off_floorplan`` only says the board still matches
the script that placed it (a reproducibility check: on the first board the
table and the placement agreed, and both had the receptacle facing into the
board). Soldermask dams and legend are checked on the exported Gerbers by
``scripts/gerber/check_packet.py``, which does not need a session.

Placement and issue facts come from the interactive-layout skill's report
(``layout_report``), copper facts from ``dump_copper`` and ``check_copper``.
"""

import json
import math
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_SCRIPTS = Path("skills") / "jitx-interactive-layout" / "scripts"


def _skills_scripts(start: Path) -> Path:
    """The interactive-layout skill's scripts.

    Inside a workspace (``.jitx-workspace`` above this project) the skills live
    once, at the workspace root; a project cloned on its own keeps its own
    ``.third_party``. Both layouts are supported, so the gates and the
    published repository work the same.
    """
    skills = Path(".third_party") / "jitx-skills"
    for parent in (start, *start.parents):
        if (parent / ".jitx-workspace").is_file() or (parent / skills).is_dir():
            return parent / skills / SKILL_SCRIPTS
    return start / skills / SKILL_SCRIPTS


sys.path.insert(0, str(ROOT / "scripts" / "layout"))
sys.path.insert(0, str(_skills_scripts(ROOT)))

import check_copper  # noqa: E402
import dump_copper  # noqa: E402
import layout_report  # noqa: E402
from floorplan import PLACEMENTS  # noqa: E402
from jitx.component import Component  # noqa: E402
from jitx.feature import KeepOut  # noqa: E402
from jitx.net import Port  # noqa: E402
from shapely.geometry import LineString, Point, box  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

from esp32s3_node.components.connectors.hro_type_c_31_m_12 import MATING_FACE_Y, PCB_EDGE_Y  # noqa: E402
from esp32s3_node.constraints.rules import DEFAULT_CLEARANCE  # noqa: E402
from esp32s3_node.constraints.usb import USB_HS_LOSS_DB, USB_HS_SKEW  # noqa: E402
from esp32s3_node.designs import legend  # noqa: E402
from esp32s3_node.designs.node import (  # noqa: E402
    BOARD_CORNER_RADIUS,
    BOARD_HEIGHT,
    BOARD_WIDTH,
    HEADER_POSITIONS,
    MOUNT_HOLE_COPPER_RADIUS,
    MOUNT_HOLE_DIAMETER,
    MOUNT_HOLE_POSITIONS,
)

REPORT = ROOT / "reports" / "audit_report.json"
STATE_DIR = ROOT / ".jitx" / "interactive-layout"

C = 2.99792458e11
"""Speed of light, mm/s."""

DIELECTRIC = 3.91
"""Relative permittivity of the 0.0764 mm 1080 prepreg between an outer layer
and its plane in JLC04161H_1080 (the gerber job file's material stackup). A
line on it runs at c / sqrt((er + 1) / 2), the figure the runtime's
constraint works with: it makes the pair's 1.111 mm of mismatch 5.807 ps."""

PS_PER_MM = 1e12 / (C / ((DIELECTRIC + 1) / 2) ** 0.5)
"""Picoseconds a signal takes over one mm on L1 or L4."""

EDGE_RULE = 0.3
"""JLCPCB's copper-to-board-edge minimum, mm."""

ESD_LIMIT = 8.0
"""Trace allowed between the receptacle's data contacts and the ESD array
that protects them, mm."""

MODULE = "circuit.mcu.module.landpattern.landpattern."
CONNECTOR = "circuit.usb.conn.landpattern.landpattern."
ARRAY = "circuit.esd.esd.landpattern.landpattern."
"""The three catalogue land patterns in a dump, whose pads are p0, p1, ... in
the order of their pad lists: the module's and the array's in pin order (pad
n is pin n + 1), the receptacle's as ``CONTACTS`` has them."""

USB_PATHS = {
    "b_row": {
        "d_plus": (MODULE + "p13", CONNECTOR + "p5"),
        "d_minus": (MODULE + "p12", CONNECTOR + "p2"),
    },
    "a_row": {
        "d_plus": (MODULE + "p13", CONNECTOR + "p3"),
        "d_minus": (MODULE + "p12", CONNECTOR + "p4"),
    },
}
"""The pair's paths, pad to pad, for a plug either way round: module pins
14/13 to contacts B6/B7, where the coupled run ends (all on L1, through the
array), and to contacts A6/A7: the same run, then the L4 jumpers."""

HEADERS = (
    ("headers.uart_hdr", "headers.uart_hdr"),
    ("headers.i2c_hdr.0", "headers.i2c_hdr[0]"),
    ("headers.i2c_hdr.1", "headers.i2c_hdr[1]"),
    ("headers.spi_hdr", "headers.spi_hdr"),
)
"""The headers in HEADER_POSITIONS's order: each one's key in the layout
report, and its path in the circuit (where a list index is in brackets)."""

HEADER_NETS = {
    "3V3": "P3V3",
    "GND": "GND",
    "TX": "UART_TX",
    "RX": "UART_RX",
    "SDA0": "I2C0_SDA",
    "SCL0": "I2C0_SCL",
    "SDA1": "I2C1_SDA",
    "SCL1": "I2C1_SCL",
    "SCK": "SPI_SCK",
    "MOSI": "SPI_MOSI",
    "MISO": "SPI_MISO",
    "CS": "SPI_CS",
}
"""The net a header pin's printed name stands for."""

OVERHANG = (0.5, 1.5)
"""How far the receptacle's mating face may overhang the board edge, mm: less
and a plug's moulding fouls the edge, more and the shell tabs hang off it."""

GPIO_OF_PIN = {
    1: "GND",
    2: "3V3",
    3: "EN",
    4: "IO4",
    5: "IO5",
    6: "IO6",
    7: "IO7",
    8: "IO15",
    9: "IO16",
    10: "IO17",
    11: "IO18",
    12: "IO8",
    13: "IO19",
    14: "IO20",
    15: "IO3",
    16: "IO46",
    17: "IO9",
    18: "IO10",
    19: "IO11",
    20: "IO12",
    21: "IO13",
    22: "IO14",
    23: "IO21",
    24: "IO47",
    25: "IO48",
    26: "IO45",
    27: "IO0",
    28: "IO35",
    29: "IO36",
    30: "IO37",
    31: "IO38",
    32: "IO39",
    33: "IO40",
    34: "IO41",
    35: "IO42",
    36: "IO44 (RXD0)",
    37: "IO43 (TXD0)",
    38: "IO2",
    39: "IO1",
    40: "GND",
}
"""ESP32-S3-WROOM-1 pin number to the pad's name."""

OFF_LIMITS = {3, 26, 27, 28, 29, 30, 31, 32, 35, 36, 37, 45, 46}
"""GPIO numbers no peripheral may have: the strapping pins other than IO0,
and pins 26 to 32, which the -R8 module's Octal PSRAM uses and does not bring
out. IO0 is a strapping pin too and carries the BOOT key on purpose."""

ARRAY_PINS = {
    1: ("I/O1", "D- toward the receptacle"),
    2: ("GND", "ground"),
    3: ("I/O2", "D+ toward the receptacle"),
    4: ("I/O2", "D+ from the module"),
    5: ("VBUS", "5 V bus"),
    6: ("I/O1", "D- from the module"),
}
"""USBLC6-2SC6: one line runs through I/O1 (pins 1 and 6), the other through
I/O2 (pins 3 and 4). The array is turned so that the pair arrives from the
module at pins 6 and 4 and leaves for the receptacle at pins 1 and 3
(``designs/node.py``: ``ESD_ROTATION``)."""

CONTACTS = (
    (0, "B8", "SBU2"),
    (1, "A5", "CC1"),
    (2, "B7", "D-"),
    (3, "A6", "D+"),
    (4, "A7", "D-"),
    (5, "B6", "D+"),
    (6, "A8", "SBU1"),
    (7, "B5", "CC2"),
    (8, "A1/B12", "GND"),
    (9, "B1/A12", "GND"),
    (10, "B4/A9", "VBUS"),
    (11, "A4/B9", "VBUS"),
    (12, "shell 2", "GND"),
    (13, "shell 1", "GND"),
    (14, "shell 4", "GND"),
    (15, "shell 3", "GND"),
)
"""The receptacle's pads (``lcsc.lock.json``, C165948): pad index, contact,
use. A6 and B6 are D+, A7 and B7 D-: one pair of each per plug orientation."""


def _safe(fn):
    try:
        return fn()
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"[:400]}


def _index(key: str) -> int:
    """A pad's number in its key: ``p7`` is pad 7 of a land pattern, ``p[2]``
    is pin 2 of a basic part."""
    return int(key.rsplit("p", 1)[-1].strip("[]"))


def _top_pads(items: list[dict], prefix: str, first_pin: int = 1) -> dict[int, str | None]:
    """Pin number to net for the top-layer pads of one land pattern: pad n is
    pin ``first_pin + n`` (0 for a pattern whose pads have no pin numbers)."""
    return {
        first_pin + _index(it["key"]): it["net"]
        for it in items
        if it["kind"] == "pad" and it["layer"] == 0 and it["key"].startswith(prefix)
    }


def _read_issues() -> list[dict]:
    return json.loads((STATE_DIR / "issues.json").read_text(encoding="utf-8"))["issues"]


def _short(entry: dict, keys: tuple[str, ...]) -> dict:
    return {k: entry.get(k) for k in keys}


# -- facts --------------------------------------------------------------------


def board_facts(rd, items: list[dict], board_geom) -> dict:
    x0, y0, x1, y1 = board_geom.bounds
    return {
        "outline_mm": [round(x1 - x0, 3), round(y1 - y0, 3)],
        "nominal_mm": [BOARD_WIDTH, BOARD_HEIGHT],
        "corner_radius_mm": BOARD_CORNER_RADIUS,
        "conductors": len(rd.root.substrate.stackup.conductors),
        "stackup_layer_thickness_mm": [
            round(float(layer.thickness), 5) for layer in rd.root.substrate.stackup.layers
        ],
        "mount_holes": {
            "count": len(MOUNT_HOLE_POSITIONS),
            "diameter_mm": MOUNT_HOLE_DIAMETER,
            "centres_mm": MOUNT_HOLE_POSITIONS,
            "copper_free_radius_mm": MOUNT_HOLE_COPPER_RADIUS,
        },
        "copper_items": dict(Counter(it["kind"] for it in items)),
        "nets": len({it["net"] for it in items if it["kind"] == "pad" and it["net"]}),
    }


def parts_table(rd) -> list[dict]:
    rows = []
    for trace, comp in rd.query(Component):
        if trace.transform is None or comp.transform is None:
            continue
        xf = trace.transform * comp.transform
        lcsc = getattr(comp, "lcsc", None)
        rows.append(
            {
                "refdes": str(getattr(comp, "reference_designator", "")),
                "key": str(trace.path).split(".circuit.")[-1].removeprefix("circuit."),
                "mpn": str(getattr(comp, "mpn", "")),
                "lcsc": str(getattr(lcsc, "partnumber", lcsc or "")),
                "value": str(getattr(comp, "value", "") or ""),
                "at": [round(v, 3) for v in xf.translation],
                "rotation_deg": round(xf.rotation % 360, 1),
            }
        )
    return sorted(rows, key=lambda r: r["key"])


def _pieces(geom):
    return list(geom.geoms) if hasattr(geom, "geoms") else [geom]


def pour_pieces(board) -> dict:
    """Each pour's pieces by layer, and the pieces that touch no pad or via of
    the pour's net on their layer: copper with no way to its net. The runtime
    fills pockets it cannot drain and does not drop the islands itself."""
    pours, floating = {}, []
    anchors: dict[tuple[str, int], list] = {}
    for it in board.copper:
        if it["kind"] in ("pad", "via") and it["net"]:
            anchors.setdefault((it["net"], it["layer"]), []).append(it["geom"])
    for it in board.copper:
        if it["kind"] != "pour":
            continue
        held = unary_union(anchors.get((it["net"], it["layer"]), []))
        pieces = sorted(_pieces(it["geom"]), key=lambda g: -g.area)
        pours.setdefault(f"L{it['layer'] + 1}", []).append(
            {
                "net": it["net"],
                "pieces": len(pieces),
                "areas_mm2": [round(g.area, 3) for g in pieces],
            }
        )
        for g in pieces:
            if held.is_empty or not g.intersects(held):
                x, y = g.centroid.coords[0]
                floating.append(
                    {
                        "layer": it["layer"] + 1,
                        "net": it["net"],
                        "area_mm2": round(g.area, 4),
                        "centre_mm": [round(x, 2), round(y, 2)],
                        "bounds": [round(v, 3) for v in g.bounds],
                    }
                )
    return {"pours": pours, "floating": floating}


def copper_facts(items: list[dict], board_geom) -> dict:
    board = check_copper.Board(items)
    views = board.connectivity()
    edge = []
    for it in board.copper:
        g = it["geom"]
        gap = board_geom.exterior.distance(g) if board_geom.covers(g) else 0.0
        if gap < EDGE_RULE - check_copper.TOL:
            edge.append(
                {
                    "layer": it["layer"],
                    "net": it["net"],
                    "gap_mm": round(gap, 4),
                    "copper": check_copper.tag(it),
                }
            )
    edge.sort(key=lambda v: v["gap_mm"])
    length: dict[str, float] = {}
    for it in board.copper:
        if it["kind"] == "trace":
            length[it["net"] or "none"] = round(
                length.get(it["net"] or "none", 0.0) + check_copper._length(it), 3
            )
    return {
        "board": board,
        "views": {
            view: {
                **{k: v for k, v in c.items() if k not in ("touch_only", "split")},
                "touch_only": len(c["touch_only"]),
                "split_nets": {net: len(groups) for net, groups in c["split"].items()},
                "split": c["split"] if view == "with_planes" else {},
            }
            for view, c in views.items()
        },
        "clearance": board.clearance,
        "hole_clearance": board.hole_clearance,
        "hole_spacing": board.hole_spacing,
        "edge": {
            "rule_mm": EDGE_RULE,
            "closest_mm": round(
                min(board_geom.exterior.distance(it["geom"]) for it in board.copper), 4
            ),
            "violations": edge,
        },
        "pour": pour_pieces(board),
        "trace_length_mm_by_net_label": dict(sorted(length.items())),
    }


def split_nets(copper: dict, view: str) -> set[str]:
    """The nets whose pads lie on more than one piece of copper in a view."""
    return {net for net, groups in copper["views"][view]["split_nets"].items() if groups > 1}


def mating_face(rd, items: list[dict], board_geom) -> dict:
    """Where the receptacle's mating face lies against the board, from the land
    pattern's own frame, the placement the session holds and the board
    outline. ``MATING_FACE_Y`` and ``PCB_EDGE_Y`` are the connector module's:
    the face's and the board edge's place in a footprint drawn as the
    datasheet's PCB layout has it, lands toward +y."""
    for trace, comp in rd.query(Component):
        # The path reads "circuit.usb.conn" in some sessions and
        # "<design>.circuit.usb.conn" in others.
        if str(trace.path).endswith("circuit.usb.conn") and comp.transform is not None:
            xf = trace.transform * comp.transform
            break
    else:
        return {"ok": False, "error": "the receptacle is not placed"}
    face, edge = xf * (0.0, MATING_FACE_Y), xf * (0.0, PCB_EDGE_Y)
    angle = math.radians(xf.rotation)
    normal = (round(math.sin(angle), 6), round(-math.cos(angle), 6))
    lands = [
        it["geom"]
        for it in items
        if it["kind"] == "pad" and it["layer"] == 0 and it["key"].startswith(CONNECTOR)
    ]
    holes = [it["geom"] for it in items if it["kind"] == "hole" and it["key"].startswith(CONNECTOR)]
    centre = unary_union(lands).centroid
    on_board = board_geom.covers(Point(face))
    overhang = 0.0 if on_board else board_geom.exterior.distance(Point(face))
    edge_gap = board_geom.exterior.distance(Point(edge))
    inside = (centre.x - face[0]) * normal[0] + (centre.y - face[1]) * normal[1] < 0
    row = {
        "face_centre_mm": [round(face[0], 3), round(face[1], 3)],
        "faces": "".join(
            ("+" if n > 0.5 else "-") + axis
            for axis, n in zip("xy", normal, strict=True)
            if abs(n) > 0.5
        ),
        "lands_centre_mm": [round(centre.x, 3), round(centre.y, 3)],
        "overhang_mm": round(overhang, 3),
        "allowed_mm": list(OVERHANG),
        "frame_edge_on_outline_mm": round(edge_gap, 3),
        "lands_and_holes_on_board": all(board_geom.covers(g) for g in lands + holes),
    }
    row["ok"] = (
        (not on_board)
        and OVERHANG[0] <= overhang <= OVERHANG[1]
        and inside
        and edge_gap < 0.05
        and row["lands_and_holes_on_board"]
    )
    return row


def via_facts(rd, items: list[dict]) -> dict:
    """The routing vias against the board: in none of the bands it keeps vias
    out of (the stitch lattice's), and which lie in a pad of their net, an
    extra process at JLCPCB on a four-layer board."""
    bands = [
        (trace.transform * ko.shape).to_shapely().g
        for trace, ko in rd.query(KeepOut)
        if trace.transform is not None and getattr(ko, "via", False)
    ]
    vias = [it for it in items if it["kind"] == "via" and it["layer"] == 0]
    pads = [it for it in items if it["kind"] == "pad" and it["layer"] == 0]

    def where(it: dict) -> str:
        return (
            f"{check_copper.tag(it)} at ({it['geom'].centroid.x:.2f}, {it['geom'].centroid.y:.2f})"
        )

    return {
        "bands": len(bands),
        "in_band": sorted({where(v) for v in vias for band in bands if v["geom"].intersects(band)}),
        "in_pad": sorted(
            {
                f"{where(v)} in {check_copper.tag(p)}"
                for v in vias
                for p in pads
                if v["geom"].intersection(p["geom"]).area > check_copper.EPS
            }
        ),
    }


def placement_facts(layout: dict, state: dict, port_nets: dict[str, str | None]) -> dict:
    at = {c["key"]: c["placement"] for c in state["components"]}
    headers = []
    for (name, x, y, names), (key, path) in zip(HEADER_POSITIONS, HEADERS, strict=True):
        pins = []
        for position, label in enumerate(names):
            want = HEADER_NETS[label]
            got = port_nets.get(f"{path}.p[{position}]")
            pins.append({"pin": position + 1, "label": label, "net": got, "ok": got == want})
        here = at[key]
        headers.append(
            {
                "header": name,
                "at_mm": [round(here[0], 3), round(here[1], 3)],
                "rotation_deg": round(here[2], 3),
                "expected_mm": [x, y],
                "pins": pins,
            }
        )
    headers_ok = all(
        h["at_mm"] == h["expected_mm"]
        and h["rotation_deg"] % 360 == 0
        and all(p["ok"] for p in h["pins"])
        for h in headers
    )
    off_floorplan = []
    for key, (x, y, rotation) in PLACEMENTS.items():
        here = at.get(key)
        if (
            here is None
            or abs(here[0] - x) > 0.01
            or abs(here[1] - y) > 0.01
            or here[2] % 360 != rotation % 360
        ):
            off_floorplan.append(
                {"key": key, "at": None if here is None else here[:3], "expected": [x, y, rotation]}
            )
    return {
        "headers": headers,
        "headers_ok": headers_ok,
        "off_floorplan": off_floorplan,
        "counts": layout["counts"],
        "ideal_parts": layout["ideal_parts"],
        "unplaced": layout["unplaced"],
        "courtyard_overlaps": layout["courtyard_overlaps"],
        "off_board": layout["off_board"],
        "blocked_routes": layout["blocked_routes"],
        "route_status": dict(Counter(r["status"] for r in state["routes"])),
        "pours": [_short(p, ("key", "layer", "net", "fill_pieces")) for p in state["pours"]],
        "split_pours": layout["split_pours"],
        "empty_pours": layout["empty_pours"],
        "fill_unknown": layout["fill_unknown"],
    }


def usb_facts(board) -> dict:
    out = {"velocity_ps_per_mm": round(PS_PER_MM, 4)}
    for name, legs in USB_PATHS.items():
        paths = {leg: board.trace(*pads) for leg, pads in legs.items()}
        lengths = [None if p is None else p["length_mm"] for p in paths.values()]
        skew = None if None in lengths else abs(lengths[0] - lengths[1])
        out[name] = {
            "paths": paths,
            "skew_mm": None if skew is None else round(skew, 3),
            "skew_ps": None if skew is None else round(skew * PS_PER_MM, 3),
        }
    return out


ESD_ROWS = {
    "B row": {"D+": (ARRAY + "p2", CONNECTOR + "p5"), "D-": (ARRAY + "p0", CONNECTOR + "p2")},
    "A row": {"D+": (ARRAY + "p2", CONNECTOR + "p3"), "D-": (ARRAY + "p0", CONNECTOR + "p4")},
}
"""From the array's outgoing lands (pin 3 on D+, pin 1 on D-) to each row of
the receptacle's contacts. The B row is where the pair ends; the A row's
contacts hang on it through the jumpers, so their figure includes one."""


def esd_distance(board) -> dict:
    """How much copper lies between the array's outgoing lands and the
    receptacle's contacts, row by row: the trace outside the two lands along
    the copper, and the straight gap between the lands."""
    lands = {
        it["key"]: it["geom"] for it in board.copper if it["kind"] == "pad" and it["layer"] == 0
    }
    rows = {}
    for row, lines in ESD_ROWS.items():
        rows[row] = {}
        for line, (array_pad, contact) in lines.items():
            outside = 0.0
            for i in board.chain(array_pad, contact) or []:
                it = board.items[i]
                if it["kind"] == "trace" and it.get("points"):
                    outside += (
                        LineString(it["points"])
                        .difference(lands[array_pad])
                        .difference(lands[contact])
                        .length
                    )
            rows[row][line] = {
                "trace_between_lands_mm": round(outside, 3),
                "land_to_land_straight_mm": round(lands[array_pad].distance(lands[contact]), 3),
            }
    return rows


def _wanted(use: str) -> str | None:
    """The net a receptacle contact should carry for its use."""
    return None if use.startswith("SBU") else {"D+": "USB_DP", "D-": "USB_DM"}.get(use, use)


def net_facts(rd, items: list[dict]) -> dict:
    """The array's pins, the receptacle's contacts and the CC network as the
    copper has them."""
    array, contacts = _top_pads(items, ARRAY), _top_pads(items, CONNECTOR, 0)
    circuit = rd.root.circuit
    pull_downs = []
    for index, resistor in enumerate(circuit.usb.cc_rd):
        pull_downs.append(
            {
                "on": f"CC{index + 1}",
                "value": str(getattr(resistor, "value", "?")),
                "pins": dict(sorted(_top_pads(items, f"circuit.usb.cc_rd[{index}].", 0).items())),
            }
        )
    receptacle = [
        {
            "pad": pad,
            "contact": contact,
            "use": use,
            "net": contacts.get(pad),
            "ok": contacts.get(pad) == _wanted(use),
        }
        for pad, contact, use in CONTACTS
    ]
    return {
        "esd_array": [
            {
                "pin": pin,
                "name": ARRAY_PINS[pin][0],
                "use": ARRAY_PINS[pin][1],
                "net": array.get(pin),
            }
            for pin in sorted(ARRAY_PINS)
        ],
        "esd_array_ok": array.get(3) == array.get(4) == "USB_DP"
        and array.get(1) == array.get(6) == "USB_DM"
        and array.get(5) == "VBUS"
        and array.get(2) == "GND",
        "receptacle": receptacle,
        "receptacle_ok": all(row["ok"] for row in receptacle),
        "cc_pull_downs": pull_downs,
        "cc_pull_downs_ok": all(row["pins"] == {1: row["on"], 2: "GND"} for row in pull_downs),
        "i2c_pull_up_values": [
            str(getattr(res, "value", "?")) for bus in circuit.i2c_pullups for res in bus
        ],
    }


def pin_facts(items: list[dict]) -> dict:
    module = {pin: net for pin, net in _top_pads(items, MODULE).items() if pin <= 40}
    others: dict[str, set[str]] = {}
    for it in items:
        if (
            it["kind"] == "pad"
            and it["layer"] == 0
            and it["net"]
            and not it["key"].startswith(MODULE)
        ):
            others.setdefault(it["net"], set()).add(
                it["key"].split(".circuit.")[-1].replace(".landpattern.landpattern", "")
            )
    assigned = []
    for pin, net in sorted(module.items()):
        name = GPIO_OF_PIN[pin]
        if net is None or name in ("GND", "3V3", "EN"):
            continue
        assigned.append(
            {"pin": pin, "pad": name, "net": net, "also_on": sorted(others.get(net, []))}
        )
    numbers = {
        int(row["pad"][2:])
        for row in assigned
        if row["pad"][:2] == "IO" and row["pad"][2:].isdigit()
    }
    return {
        "assigned": assigned,
        "off_limits_used": sorted(numbers & OFF_LIMITS),
        "off_limits": sorted(OFF_LIMITS),
        "strapping_pins": {
            name: module.get(pin)
            for pin, name in ((27, "IO0"), (15, "IO3"), (26, "IO45"), (16, "IO46"))
        },
        "usb": {"pin 13 (IO19)": module.get(13), "pin 14 (IO20)": module.get(14)},
        "supply": {
            "pin 1": module.get(1),
            "pin 2": module.get(2),
            "pin 3": module.get(3),
            "pin 40": module.get(40),
        },
    }


def designator_facts(parts: list[dict], board_geom) -> dict:
    """The placed parts against the names the board prints (``legend``): the
    parts without one, names that are no part's, names printed twice, and
    names whose box leaves the board."""
    placed = {row["refdes"] for row in parts}
    boxes = {}

    def ink(name: str, x: float, y: float, extents) -> None:
        w, h = extents(name)
        boxes[name] = box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)

    for table in (legend.TEXT_LABELS,):
        for name, x, y in table:
            ink(name, x, y, legend.text_extents)
    for table in (legend.SMALL_LABELS, legend.SMALL_LABELS_BOTTOM):
        for name, x, y in table:
            ink(name, x, y, legend.small_extents)
    inside = board_geom.buffer(-0.2)
    return {
        "parts": len(placed),
        "unnamed": sorted(placed - boxes.keys()),
        "no_part": sorted(boxes.keys() - placed),
        "doubled": sorted(
            f"{name} x{count}"
            for name, count in Counter(row["refdes"] for row in parts).items()
            if count > 1
        ),
        "off_board": sorted(name for name, box in boxes.items() if not inside.covers(box)),
    }


# -- audit --------------------------------------------------------------------


def main(rd) -> dict:
    layout = layout_report.main(rd)
    state = json.loads((STATE_DIR / layout_report.STATE).read_text(encoding="utf-8"))
    open_summary = layout_report.issues(rd)
    open_issues = _read_issues()
    all_summary = layout_report.issues_all(rd)
    constraints = [
        {
            **_short(i, ("type", "unit", "measured", "acceptable", "margin", "satisfied")),
            "text": i["text"],
        }
        for i in _read_issues()
        if "unit" in i
    ]

    port_nets = {}
    for trace, port in rd.query(Port):
        net = rd.nets.find(port)
        port_nets[str(trace.path).split(".circuit.")[-1].removeprefix("circuit.")] = (
            None if net is None else net.name
        )
    items = dump_copper.collect(rd)
    board_geom = rd.root.board.shape.to_shapely().g
    copper = copper_facts(items, board_geom)
    placement = placement_facts(layout, state, port_nets)
    usb = usb_facts(copper["board"])

    diameter = {d["name"]: d["diameter"] or 0.45 for d in state["via_definitions"]}
    vias_off = []
    for via in state["vias"]:
        gap = (
            board_geom.exterior.distance(Point(via["pos"]))
            - diameter.get(via["definition"], 0.45) / 2
        )
        if gap < EDGE_RULE - check_copper.TOL:
            vias_off.append(
                {
                    "via": via["key"],
                    "net": via["net"],
                    "copper_edge_to_board_edge_mm": round(gap, 4),
                }
            )

    planes = copper["views"]["with_planes"]
    esd = _safe(lambda: esd_distance(copper["board"]))
    esd_ok = (
        isinstance(esd, dict)
        and "error" not in esd
        and all(
            line["trace_between_lands_mm"] <= ESD_LIMIT
            for row in esd.values()
            for line in row.values()
        )
    )
    limit = USB_HS_SKEW.max_value * 1e12
    skew_ok = all(
        row["skew_ps"] is not None and row["skew_ps"] <= limit
        for row in (usb["a_row"], usb["b_row"])
    )
    unsatisfied = [c for c in constraints if not c["satisfied"]]
    pair = copper["clearance"]["pair"]
    mating = _safe(lambda: mating_face(rd, items, board_geom))
    vias = _safe(lambda: via_facts(rd, items))
    mating_ok = isinstance(mating, dict) and mating.get("ok") is True
    in_band = vias["in_band"] if isinstance(vias, dict) and "error" not in vias else None
    counts = {
        "runtime_open_issues": len(open_issues),
        "clearance": copper["clearance"]["count"],
        "holes": copper["hole_clearance"]["count"],
        "hole_spacing": copper["hole_spacing"]["count"],
        "board_edge": len(copper["edge"]["violations"]),
        "via_in_keepout": 0 if in_band is not None else 1,
        "mating_face": 0 if mating_ok else 1,
        "courtyards": len(placement["courtyard_overlaps"]),
        "blocked_routes": len(placement["blocked_routes"]),
        "vias_off_board": len(vias_off),
        "esd_too_far": 0 if esd_ok else 1,
        "floating_pour_pieces": len(copper["pour"]["floating"]),
        "routes_without_a_net": len(planes["unlabelled"]),
    }
    designators = _safe(lambda: designator_facts(parts_table(rd), board_geom))
    gates = {
        "airwires": {
            "ok": planes["airwires"] == 0 and not planes["shorts"],
            "airwires": planes["airwires"],
            "shorts": planes["shorts"],
            "nets": planes["nets"],
            "joined": planes["joined"],
            "split": planes["split"],
            "closed_by_planes_only": sorted(
                split_nets(copper, "routed") - split_nets(copper, "with_planes")
            ),
        },
        "drc": {
            "ok": not any(counts.values()),
            "violations": sum(counts.values()),
            "by_check": counts,
            "routes_without_a_net": planes["unlabelled"],
            "routes_without_a_net_note": (
                "Routes the runtime resolves no net for (the pair's own excepted): the design "
                "changed under the session, as an export does. Restart the session and audit "
                "again; the runtime's issue list is not to be trusted meanwhile."
            ),
            "runtime_open_issues": [
                {**_short(i, ("type", "severity", "text"))} for i in open_issues
            ],
            "runtime_issue_counts": open_summary["counts"],
            "runtime_checks_complete": all_summary["complete"],
            "clearance_rule_mm": DEFAULT_CLEARANCE,
            "clearance_violations": copper["clearance"]["violations"],
            "closest_clearance_mm": copper["clearance"]["closest_nominal_mm"],
            "usb_pair": {
                "spacing_mm": pair["gap_mm"],
                "closest_mm": pair["min_gap_mm"],
                "below_single_ended_rule": pair["count"],
            },
            "hole_rule_mm": check_copper.HOLE_RULE,
            "hole_violations": copper["hole_clearance"]["violations"],
            "holes_checked": copper["hole_clearance"]["holes"],
            "hole_to_hole": {
                "rules_mm": copper["hole_spacing"]["rules_mm"],
                "closest_mm": copper["hole_spacing"]["closest_mm"],
                "violations": copper["hole_spacing"]["violations"],
            },
            "vias_in_via_free_bands": in_band if in_band is not None else {"error": vias},
            "mating_face": mating,
            "edge_rule_mm": EDGE_RULE,
            "closest_copper_to_edge_mm": copper["edge"]["closest_mm"],
            "edge_violations": copper["edge"]["violations"],
            "courtyard_overlaps": placement["courtyard_overlaps"],
            "blocked_routes": placement["blocked_routes"],
            "vias_outside_board": vias_off,
            "esd_near_receptacle": {
                "limit_mm": ESD_LIMIT,
                "ok": esd_ok,
                **(esd if isinstance(esd, dict) else {"error": esd}),
            },
            "pour_pieces": copper["pour"]["pours"],
            "floating_pour_pieces": copper["pour"]["floating"],
        },
        "si": {
            "ok": all_summary["complete"] and not unsatisfied and skew_ok,
            "constraints": constraints,
            "unsatisfied": len(unsatisfied),
            "skew_limit_ps": limit,
            "loss_limit_db": USB_HS_LOSS_DB,
            "skew_within_limit": skew_ok,
        },
        "parts": {
            "ok": not placement["ideal_parts"]
            and not placement["unplaced"]
            and placement["headers_ok"]
            and not placement["off_floorplan"]
            and mating_ok,
            "ideal": placement["ideal_parts"],
            "unplaced": placement["unplaced"],
            "headers_ok": placement["headers_ok"],
            "mating_face": mating,
            "mating_face_ok": mating_ok,
            "off_floorplan": placement["off_floorplan"],
        },
        "designators": {
            "ok": isinstance(designators, dict)
            and "error" not in designators
            and not any(designators[key] for key in ("unnamed", "no_part", "doubled", "off_board")),
            **(designators if isinstance(designators, dict) else {"error": designators}),
        },
    }
    report = {
        "design": rd.name,
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "passed": all(gate["ok"] for gate in gates.values()),
        "gates": gates,
        "board": _safe(lambda: board_facts(rd, items, board_geom)),
        "placement": {k: v for k, v in placement.items() if k != "headers"},
        "headers": placement["headers"],
        "parts": _safe(lambda: parts_table(rd)),
        "vias": {
            "count": len(state["vias"]),
            "definitions": state["via_definitions"],
            "per_net": dict(Counter(v["net"] or "none" for v in state["vias"])),
            "in_pad": vias.get("in_pad") if isinstance(vias, dict) else None,
        },
        "usb": usb,
        "copper": copper["views"],
        "trace_length_mm_by_net_label": copper["trace_length_mm_by_net_label"],
        "net_facts": _safe(lambda: net_facts(rd, items)),
        "pins": _safe(lambda: pin_facts(items)),
        "notes": [
            "Connectivity is solved on copper geometry: pieces on one layer that share area are "
            "one, and the layers of a via or a through-hole pad are one.",
            "closed_by_planes_only names nets whose pads meet through a plane rather than trace "
            "to trace: with the planes they are joined.",
            "trace_length_mm_by_net_label sums centreline lengths under the runtime's trace "
            "labels; inside the USB pair those labels are not reliable (copper.label_mismatch).",
            f"Gaps inside the USB pair under the {DEFAULT_CLEARANCE} mm rule (gates.drc.usb_pair) "
            f"are the pair's own {pair['gap_mm']} mm spacing where it is coupled, and uncoupled "
            "legs the router set 0.19 mm apart.",
            "mcu.module is off the board by design: its antenna area starts 0.3 mm beyond the "
            "left edge (placement.off_board).",
            "gates.drc.esd_near_receptacle is a gate for both rows: the trace between the array's "
            "outgoing lands and each contact, 8 mm at most. The A row's contacts hang on the B "
            "row's through the jumpers on L4, so each of their figures is the B row's plus one "
            "jumper.",
            "placement.off_floorplan compares the board with scripts/layout/floorplan.py, a "
            "reproducibility check: the requirement it once stood in for, the receptacle mating "
            "off the board edge, is gates.parts.mating_face, read from the footprint's frame and "
            "the outline.",
            "gates.designators matches the placed parts with designs/legend.py, where and in "
            "which text the board prints each name; four parts are named on the bottom, where the "
            "top has no silkscreen beside them.",
            "vias.in_pad lists vias in a pad's copper (the module's thermal pad): a plug shell or "
            "a BGA would not care, but JLCPCB treats a via in a soldered pad on four layers as a "
            "via-in-pad job.",
        ],
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    return {
        "written": str(REPORT.relative_to(ROOT)),
        "passed": report["passed"],
        "gates": {name: gate["ok"] for name, gate in gates.items()},
    }

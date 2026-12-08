"""Where a part's reference designator fits as text, read from an exported packet.

    python -I scripts/gerber/place_refdes.py <packet folder> <audit_report.json> [--png=preview.png]

The catalogue land patterns carry no designator text, so the board prints
the names itself (``esp32s3_node/designs/legend.py``). For every part in
the audit report's parts table this looks for a place for its name, as text,
near the part. A name clears every mask opening by JLCPCB's 0.15 mm and a
margin, every legend line already there (outlines, pin names), every part's
courtyard, the board edge, the mounting holes and the names placed before
it; of the places that do, the one nearest the part's centre is taken.

It prints the places it found, in the report's designator order, then the
parts it found nowhere for. Nothing here touches the design: a place goes
into ``legend.py``, the packet is exported again, and ``check_packet.py``
reads what the fab will see (its ``--plan`` reads places against a packet
that does not carry them yet). A part with nowhere as text takes the stroke
alphabet, the bottom side, or a place by hand.
"""

from __future__ import annotations

import json
import math
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_packet as checker
import numpy as np
from shapely import STRtree, contains_xy
from shapely.geometry import Point, box
from shapely.ops import unary_union

from esp32s3_node.designs import legend

TO_MASK = checker.LEGEND_TO_MASK + 0.05
TO_LEGEND = 0.15 + 0.05
TO_COURTYARD = 0.10
TO_NAME = 0.25
TO_EDGE = 0.25
TO_HOLE = 0.5
"""Clearances the placer keeps, mm: the fab's rule plus a margin where it has
one, and what keeps one line of legend readable beside another."""

STEP = 0.2
"""Grid the places are tried on, mm."""


NEAR_OWN = 3.0
"""How far beyond its own courtyard a name is looked for, mm."""

CLEARER_THAN_OTHERS = 0.5
"""How much nearer a name's centre must be to its own part's centre than to
any other part's, mm: a name as close to a neighbour reads as the
neighbour's. Centres, not courtyards: in a row of parts a name below one of
them is as near its neighbours' courtyards as its own."""

BIG_HOLE = 1.0
"""Hole diameter from which a name keeps away (the mounting holes), mm."""


def name_box(name: str, x: float, y: float):
    """The rectangle a name of ``name``'s length covers, centred at x, y."""
    w, h = legend.text_extents(name)
    return box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def read_obstacles(packet: checker.Packet) -> dict:
    """What a name must clear, as one geometry per kind, and the courtyards
    by designator."""
    openings = unary_union([g for _, g in checker._openings(packet.top_mask)]).buffer(TO_MASK)
    legend = unary_union(
        [o.geom for o in packet.top_legend.objects if o.polarity == "D" and not o.geom.is_empty]
    ).buffer(TO_LEGEND)
    # The courtyard is written as an outline: what a name must keep off is
    # the body it encloses.
    courtyards = {
        refdes: unary_union(entry["courtyard"]).convex_hull
        for refdes, entry in packet.components_of().items()
        if entry["courtyard"]
    }
    holes = unary_union(
        [h.geom.buffer(h.diameter / 2) for h in packet.holes if h.diameter >= BIG_HOLE]
    ).buffer(TO_HOLE)
    yards = {refdes: c.buffer(TO_COURTYARD) for refdes, c in courtyards.items()}
    hulls = list(yards.values())
    return {
        "openings": openings,
        "legend": legend,
        "holes": holes,
        "board": packet.board.buffer(-TO_EDGE),
        "courtyards": courtyards,
        "yards": yards,
        "hulls": hulls,
        "yard_tree": STRtree(hulls),
    }


def place(packet: checker.Packet, parts: list[tuple[str, float, float]]) -> tuple:
    """``((refdes, x, y), ...)`` in the order of ``parts``, and the parts with
    nowhere found."""
    ob = read_obstacles(packet)
    taken = []
    table, missed = [], []
    for refdes, x0, y0 in parts:
        yard = ob["courtyards"].get(refdes)
        own = yard.buffer(TO_COURTYARD) if yard is not None else Point(x0, y0).buffer(1.0)
        window = own.buffer(NEAR_OWN).bounds
        tried = []
        x = window[0]
        while x <= window[2]:
            y = window[1]
            while y <= window[3]:
                if not own.intersects(name_box(refdes, x, y)):
                    tried.append((round(math.hypot(x - x0, y - y0), 6), y, x))
                y += STEP
            x += STEP
        found = None
        for distance, y, x in sorted(tried):
            area = name_box(refdes, x, y)
            if (
                not ob["board"].covers(area)
                or area.intersects(ob["openings"])
                or area.intersects(ob["legend"])
                or area.intersects(ob["holes"])
            ):
                continue
            if any(ob["hulls"][i].intersects(area) for i in ob["yard_tree"].query(area)):
                continue
            if distance + CLEARER_THAN_OTHERS > min(
                math.hypot(x - xo, y - yo) for other, xo, yo in parts if other != refdes
            ):
                continue
            if any(area.distance(other) < TO_NAME for other in taken):
                continue
            found = (x, y)
            taken.append(area)
            break
        if found is None:
            missed.append(refdes)
        else:
            table.append((refdes, round(found[0], 2), round(found[1], 2)))
    return tuple(table), missed


def write_png(path: Path, packet: checker.Packet, table: tuple, scale: float = 25.0) -> None:
    """A preview of the packet's top side, the names in yellow."""
    xmin, ymin, xmax, ymax = packet.board.bounds
    width, height = int((xmax - xmin) * scale) + 1, int((ymax - ymin) * scale) + 1
    grid_x, grid_y = np.meshgrid(
        xmin + (np.arange(width) + 0.5) / scale, ymax - (np.arange(height) + 0.5) / scale
    )
    pixels = np.zeros((height, width, 3), dtype=np.uint8)
    layers = [
        (packet.board, (40, 40, 40)),
        (unary_union([g for _, g in checker._openings(packet.top_mask)]), (150, 60, 60)),
        (
            unary_union(
                [
                    o.geom
                    for o in packet.top_legend.objects
                    if o.polarity == "D" and not o.geom.is_empty
                ]
            ),
            (200, 200, 200),
        ),
        (
            unary_union([name_box(n, x, y) for n, x, y in table]) if table else Point(),
            (240, 220, 60),
        ),
    ]
    for geom, colour in layers:
        pixels[contains_xy(geom, grid_x, grid_y)] = colour
    raw = b"".join(b"\x00" + pixels[y].tobytes() for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    png = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--png=")), None)
    if len(args) != 2:
        print(__doc__)
        return 2
    packet = checker.Packet(Path(args[0]))
    report = json.loads(Path(args[1]).read_text(encoding="utf-8"))
    parts = [(row["refdes"], row["at"][0], row["at"][1]) for row in report["parts"]]
    table, missed = place(packet, parts)
    for refdes, x, y in table:
        print(f'    ("{refdes}", {x}, {y}),')
    print(f"-- {len(table)} placed; nowhere found for: {missed or 'none'}")
    if png:
        write_png(Path(png), packet, table)
        print(f"-- preview {png}")
    return 1 if missed else 0


if __name__ == "__main__":
    raise SystemExit(main())

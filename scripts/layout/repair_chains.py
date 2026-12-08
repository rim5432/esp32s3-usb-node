"""Rebuild the broken tails of the header routes. `jitx design exec <design> this [-f spi_cs]`

Each route in ``stage5_periph.ROUTES`` is a chain: its start, its stops (bend
points), its end. This finds the longest prefix of a chain that is still
joined by realized routes from its start, deletes the orphaned bend points of
the rest, one at a time, and draws the tail again as a chain of new bend
points. (A route asked for between two objects that both already exist is
silently not made; one that creates its end point is.)

Run after a capture that found a part out of place, which leaves such routes
blocked. ``main`` repairs every chain with a header pin as its end.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage5_periph as S
from common import TOP, lookup, status
from jitx.circuit import Route
from jitx.controlpoint import ControlPoint
from jitx.landpattern import Pad

CHAINS = (
    "i2c0_sda_hdr",
    "i2c0_sda_pwr",
    "i2c0_scl_hdr",
    "uart_tx",
    "uart_rx",
    "i2c1_sda_hdr",
    "i2c1_sda_pwr",
    "i2c1_scl_hdr",
    "spi_sck",
    "spi_mosi",
    "spi_miso",
    "spi_cs",
)


def _near(a, b, tol=0.06) -> bool:
    return abs(a[0] - b[0]) < tol and abs(a[1] - b[1]) < tol


def _edges(rd) -> set:
    """Ends of every realized route on L1, rounded, both ways."""
    edges = set()
    for trace, route in rd.query(Route):
        if trace.transform is None or rd.layers.normalize(route.layer) != rd.layers.normalize(TOP):
            continue
        if route.status is None or not route.status.routed or not route.traces:
            continue
        s = (round(route.sketch.start.point[0], 1), round(route.sketch.start.point[1], 1))
        e = (round(route.sketch.end.point[0], 1), round(route.sketch.end.point[1], 1))
        edges.add((s, e))
        edges.add((e, s))
    return edges


def _points_at(rd, pos):
    return [
        cp
        for trace, cp in rd.query(ControlPoint)
        if trace.transform is not None and _near(trace.transform * cp.transform * (0.0, 0.0), pos)
    ]


def _pos(rd, obj):
    """A pad's centre on the board."""
    for trace, p in rd.query(Pad):
        if p is obj and trace.transform is not None:
            return trace.transform * p.transform * (0.0, 0.0)
    return None


def repair(rd, name: str) -> dict:
    L = rd.layout
    start, stops, end = S.ROUTES[name]
    if not stops:
        # A straight route, pad to pad: nothing to orphan, so ask for it again.
        tail = L.route(lookup(rd.root, start), lookup(rd.root, end), TOP)
        L.sync(timeout=60)
        return {"redrawn": 0, "removed": 0, "tail": status(tail)}
    edges = _edges(rd)
    ends = {e for edge in edges for e in edge}

    def key(pos):
        return (round(pos[0], 1), round(pos[1], 1))

    # The longest run of stops still joined from the chain's start.
    reached = key(stops[0]) in ends
    joined = 0
    if reached:
        while joined + 1 < len(stops) and (key(stops[joined]), key(stops[joined + 1])) in edges:
            joined += 1
        if (key(stops[joined]), key(_pos(rd, lookup(rd.root, end)))) in edges and joined == len(
            stops
        ) - 1:
            return {"intact": True}
        # The last leg out of a stop that already exists is not made, so the
        # last stop is drawn again too.
        joined -= 1
        if joined < 0:
            reached = False
    current = _points_at(rd, stops[joined])[0] if reached else lookup(rd.root, start)
    rest = stops[joined + 1 :] if reached else stops
    removed = 0
    for pos in rest:
        for cp in _points_at(rd, pos):
            L.delete(cp)
            L.sync(timeout=30)
            removed += 1
    for pos in rest:
        current = L.route_point(current, pos, TOP).control_point
    L.sync(timeout=30)
    tail = L.route(current, lookup(rd.root, end), TOP)
    L.sync(timeout=60)
    return {
        "kept": joined if reached else -1,
        "redrawn": len(rest),
        "removed": removed,
        "tail": status(tail),
    }


def main(rd) -> dict:
    return {name: repair(rd, name) for name in CHAINS}

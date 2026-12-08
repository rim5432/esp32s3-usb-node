"""Stage 2: the USB pair, coupled, module pin to receptacle contact.

`jitx design exec <design> this` draws all of it; `-f module` only the
module-side merge point, `-f array` the coupled run onto the ESD array's west
merge point, `-f connector` the coupled run from the array's east merge point
to the receptacle's. The legs from the pads to each merge point are routed by
the runtime.

Merge points, as (x, y, rotation, invert): a pair insertion is where the
legs from two pads merge into the coupled pair; at rotation 0 the coupled
side points along +x.

``invert`` picks which line is on which side: at rotation 0 it puts p on the
south line, at rotation 180 on the north. The sides have to agree at both
ends of a run, or the pair would have to twist, and the runtime couples two
merge points only when one is inverted and the other not. So a run joins a
rotation-0 point and a rotation-180 point whose flags differ, and p is on the
same side of both.

  I1  module pins 14 (D+) and 13 (D-), side by side along the module's lower
      pad row, D+ the east one: D+ drops to the north line, D- comes down
      past the west of pin 14's land to the south line
  I2  the array's module-side lands, pins 4 (I/O2, D+) and 6 (I/O1, D-):
      D+ on the north, the row it keeps to contact B6
  I3  the array's receptacle-side lands, pins 3 (I/O2) and 1 (I/O1)
  I4  receptacle B6 (D+, north) and B7 (D-, south), facing west

D+ is the north line from the module to its contact, and never changes
side. Two lines cannot change places on one layer: the first board's
receptacle was mounted the wrong way round, which put its A6 contact north
of A7 and so let D+ run north onto the A row; with the receptacle turned
round, A6 lies south of A7 and the B row is the one in the pair's own order.
A pair that has to change order can only do it with one line hooking round
the other's land, and asked for it here the runtime drew D+'s hook round the
merge point and left D- no way in (one leg blocked). So the pair lands on
B6/B7 and the A-row contacts, in the other order, join through the jumpers
on L4 (``stage3_stubs.py``).

I1 stands between the two lands, 0.65 mm below their ends, where the two
legs are the same length to within 0.2 mm: under pin 14's land, where the
first board had it, D-'s leg was 1.1 mm the longer, the whole skew of the
path. Its lines leave 0.2 mm between D-'s and pin 14's land, and the run
stays low until it is past that land.

The coupled runs are each one route, merge point to merge point: 24 mm from
the array down to the module's pad row in two long diagonals, and 0.4 mm
from the array's lands to the receptacle's. The constrained path of the
pair (``node.py``: ``DiffPairConstraint``, module pins to the B-row
contacts) is these two runs and the legs between them, all on L1.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import MADE_IN_SESSION, TOP, lookup
from jitx.controlpoint import ControlPoint
from jitx.proxy import typeof

I1 = (-10.38, -10.15, 0, False)
I2 = (13.9, 0.0, 180, True)
I3 = (19.4, 0.0, 0, False)
I4 = (19.8, 0.0, 180, True)

RUN_TURN = (12.9, -10.0)
"""A turn guide for the run from the array to the module: below the module's
pad row (pad ends at -9.5, the SPI traces from -10.5 down), 2.1 mm west of
the stitch column at x = 15. The router keeps to the row, not to the guide."""


def _ins(L, pair, spec):
    x, y, rot, invert = spec
    return L.pair_insertion(pair, (x, y), rot, TOP, invert=invert)


def _insertion_at(rd, position):
    """The session's pair insertion nearest ``position``."""
    best = None
    for trace, cp in rd.query(ControlPoint):
        if (
            not any(mark in str(trace.path) for mark in MADE_IN_SESSION)
            or typeof(cp).__name__ != "PairInsertion"
            or trace.transform is None
        ):
            continue
        p = trace.transform * cp.transform * (0.0, 0.0)
        d = abs(p[0] - position[0]) + abs(p[1] - position[1])
        if best is None or d < best[0]:
            best = (d, cp)
    return None if best is None else best[1]


def _routed(pending) -> bool:
    route = pending.route
    return route is not None and route.status is not None and route.status.routed


def module(rd) -> dict:
    """The module-side merge point."""
    mod = lookup(rd.root, "mcu.module")
    rd.layout.pair_insertion((mod.USB.p, mod.USB.n), I1[:2], I1[2], TOP, invert=I1[3])
    rd.layout.sync(timeout=60)
    return {"i1": "made"}


def array(rd) -> dict:
    """The coupled run from the module's merge point to the array's west one."""
    L = rd.layout
    es = lookup(rd.root, "esd.esd")
    i1 = _insertion_at(rd, I1[:2])
    i2 = _ins(L, (es.IO2[1], es.IO1[1]), I2)
    L.sync(timeout=60)
    pending = L.route(i1, i2, TOP, turns=[RUN_TURN])
    L.sync(timeout=60)
    return {"i2": "made", "run": _routed(pending)}


def connector(rd) -> dict:
    """The coupled run from the array's east merge point to the receptacle's."""
    L = rd.layout
    es = lookup(rd.root, "esd.esd")
    conn = lookup(rd.root, "usb.conn")
    i3 = _ins(L, (es.IO2[0], es.IO1[0]), I3)
    L.sync(timeout=60)
    i4 = _ins(L, (conn.D1.p, conn.D1.n), I4)
    L.sync(timeout=60)
    pending = L.route(i3, i4, TOP)
    L.sync(timeout=60)
    return {"run": _routed(pending)}


def main(rd) -> dict:
    out = module(rd)
    out.update(array(rd))
    out.update(connector(rd))
    return out

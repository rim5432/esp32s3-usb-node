"""Stage 3: the receptacle's A-row data contacts. `jitx design exec <design> this`

The pair lands on the B-row contacts (``stage2_usb.py``). Each A-row contact
is joined to the B-row contact of its own line, A6 to B6 and A7 to B7, by a
jumper on L4 behind the lands: a via beside each of the two contacts and a
trace between them. The jumpers branch at the B-row lands, which are the
constrained path's ends, so they add no via to that path.

The two jumpers do not cross: each joins two contacts of one net (A6 and B6
are D+, A7 and B7 are D-), so neither has to pass the other. They are two
columns of vias side by side, the D- column the nearer one. (An earlier
jumpering set its four vias so that they did cross, and D- went 9 mm round
D+: 11.1 mm of trace from the ESD array to the A-row contacts, over the
8 mm the brief asks for.)

Lengths, contact to contact: D- 4.29 mm, D+ 4.32 mm. The D- column is the
nearer, so its stubs on L1 are the shorter; its L4 trace makes the difference
up with a pure 45-degree chamfered trapezoid west under the lands
(``DM_STOPS``, 2.069 mm vs 1.000 mm straight on D+). From the ESD array's
outgoing lands the A-row contacts are then about 6.27-6.45 mm of trace away,
against 2.12 mm for the B row.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import BOTTOM, TOP, VIA, endpoint, status

# name: (contact port path, via position)
VIAS = {
    "dm_from_b7": ("usb.conn.D1.n", (22.05, -0.75)),
    "dm_to_a7": ("usb.conn.D0.n", (22.05, 0.25)),
    "dp_from_b6": ("usb.conn.D1.p", (22.6, 0.75)),
    "dp_to_a6": ("usb.conn.D0.p", (22.6, -0.25)),
}
"""A via east of each contact's land (the lands end at x = 21.59), level with
it. The D- column at x = 22.05: 0.35 mm from the corner of the next land.
The D+ column at x = 22.6, 0.29 mm from the nearer D- via's copper, where
each D+ stub on L1 passes a D- via 0.23 mm off."""

DM_STOPS = (
    (21.64, -0.75),
    (21.34, -0.45),
    (21.34, -0.05),
    (21.64, 0.25),
)
"""Pure 45-degree chamfered trapezoid for D-'s L4 jumper between its two vias
(2.069 mm total length against the straight 1.0 mm on D+), matching the A-row
pair to 0.82 ps skew without an acute V-bend."""

USB_WIDTH = 0.09
"""The pair rule's trace width, kept on L4."""


def main(rd) -> dict:
    L = rd.layout
    vias = {}
    for name, (port, pos) in VIAS.items():
        vias[name] = L.via(VIA, endpoint(rd, port), pos, TOP, force=True)
        L.sync(timeout=60)
    out = {
        "vias": {
            k: (None if v.position is None else [round(c, 3) for c in v.position])
            for k, v in vias.items()
        }
    }
    current = vias["dm_from_b7"]
    for stop in DM_STOPS:
        current = L.route_point(current, stop, BOTTOM, width=USB_WIDTH).control_point
        L.sync(timeout=60)
    dm = L.route(current, vias["dm_to_a7"], BOTTOM, width=USB_WIDTH)
    L.sync(timeout=60)
    dp = L.route(vias["dp_from_b6"], vias["dp_to_a6"], BOTTOM, width=USB_WIDTH)
    L.sync(timeout=60)
    out["dm"] = status(dm)
    out["dp"] = status(dp)
    out["stubs"] = {k: status(v.route) for k, v in vias.items()}
    return out

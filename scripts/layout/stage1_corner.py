"""Stage 1: the connector corner. `jitx design exec <design> this`.

The ESD array's ground and VBUS, the two VBUS jumpers on L4, the fuse, the
regulator and its capacitors, the CC pull-downs and the power LED. The pair
itself is stage 2, the receptacle's B-row contacts stage 3.

The receptacle's mating face points off the right edge and its solder lands
face west, so the corner is laid out from the lands inward:

- the array 2 mm from the lands, turned so its D+ row is the south one, the
  row contact A6 is on;
- each VBUS land has a via 0.7 mm west of it, necked to 0.3 mm because its
  land sits 0.35 mm from the CC land beside it; the two vias are joined down
  L4 and one jumper each reaches the array's VBUS pin and the fuse;
- each CC land runs straight west to x = 19.0, 0.65 mm from its VBUS via's
  centre line, then along that line past the via to the pull-down on its own
  side of the array: CC1 (A5, 0.65 mm south of the VBUS land) to the south
  pull-down, CC2 (B5, 0.65 mm north of one) to the north one. No trace
  crosses another.

Chains of route points are drawn one leg at a time (``common.path``): each
leg starts at the point before it, so the route passes every bend exactly.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import BOTTOM, TOP, VIA, lookup, path, settle, try_batch

# name: (origin port path, (x, y), turns for the origin route[, stub width])
VIAS = {
    # The array's GND pin (2) is in its east column, between the two I/O lands
    # the pair's legs leave from. The via stands in the wedge those legs open,
    # 0.09 mm east of the land's end: a leg running straight to the merge
    # point at x = 19.5 would pass it 0.16 mm from its pad, so the router bends
    # both outward there (0.65 mm further east it left them 0.04 mm).
    "gnd_esd": ("esd.esd.GND", (18.6, 0.0), None),
    # VBUS (pin 5) is in its west column: a via between the two columns,
    # under the body, where the GND via stood before the array was turned.
    "vbus_esd": ("esd.esd.VBUS", (16.6, 0.0), None),
    # The fuse's VBUS pad's via, above the array's VBUS capacitor: where the
    # capacitor, the fuse and the L4 jumper from the receptacle meet. Its stub
    # is drawn again through ``HUB_BEND`` (``turns`` is a guide only).
    "vbus_hub": ("usb.fuse.p.0", (17.9, 4.3), None),
    # West of the receptacle's two VBUS lands. Their stubs are 0.3 mm
    # (VBUS_STUB_WIDTH).
    "vbus_n": ("usb.conn.VBUS.1", (19.6, 2.4), None, 0.3),
    "vbus_s": ("usb.conn.VBUS.0", (19.6, -2.4), None, 0.3),
    "gnd_reg": ("usb.reg.GND", (22.2, 7.6), None),
    "gnd_cin": ("usb.c_reg.0.p2", (20.9, 13.35), None),
    "v3v3_vout": ("usb.reg.VOUT", (24.7, 8.35), None),
    "v3v3_cout2": ("usb.c_reg.2.p1", (25.2, 6.65), None),
    "gnd_cout1": ("usb.c_reg.1.p2", (25.2, 11.4), None),
    "gnd_cout2": ("usb.c_reg.2.p2", (26.3, 10.1), None),
    "gnd_cc1": ("usb.cc_rd.0.p2", (18.6, -7.85), None),
    "gnd_cc2": ("usb.cc_rd.1.p2", (18.6, 7.72), None),
    "v3v3_pwrled": ("leds.r_pwr.p1", (21.6, -6.3), None),
}

VBUS_STUB_WIDTH = 0.3
"""The VBUS lands' stubs to their vias. The rule's 0.5 mm would fit (the land
is 0.35 mm from its neighbours) but a wider stub would pull the pour's edge
off the CC land; by IPC-2221B 0.3 mm of 1 oz copper rises 10 C at 1.0 A, and
the module's 355 mA transmit peak raises it about 1 C."""

HUB_BEND = (16.6, 5.6)
"""Where the fuse's VBUS trace turns 45 degrees toward its via (17.9, 4.3).
Down the land's own line first, then 45 degrees south-east: clear of the CC2
pull-down's CC land and its mask opening."""

VIN_FORK = (20.30, 9.00)
"""Balanced Y-splitter bend on VIN east of the fuse pad: branches +45 deg
north-east to C1 and -45 deg south-east to the regulator's VIN pin."""

VIN_REG_STOPS = [(20.75, 8.55)]
VIN_CIN_STOPS = [(20.90, 9.60)]
VOUT_TO_COUT2_STOPS = [(24.70, 7.80), (25.20, 7.30)]
PWRLED_STOPS = [(25.45, -6.30)]
L4_VBUS_ESD_STOPS = [(19.00, -2.40)]
L4_VBUS_HUB_STOPS = [(16.60, 3.00)]

# name: (start path, end path, layer, kwargs)
ROUTES = {
    "vin_fuse_reg": ("usb.fuse.p.1", "usb.reg.VIN", TOP, {}),
    "vin_fuse_cin": ("usb.fuse.p.1", "usb.c_reg.0.p1", TOP, {}),
    "vout_cout1": ("usb.reg.VOUT", "usb.c_reg.1.p1", TOP, {}),
    "cout1_cout2": ("usb.c_reg.1.p1", "usb.c_reg.2.p1", TOP, {}),
    "pwrled": ("leds.r_pwr.p2", "leds.led_pwr.A", TOP, {}),
    "esd_io1": ("esd.esd.IO1.0", "esd.esd.IO1.1", TOP, {"turns": []}),
    "esd_io2": ("esd.esd.IO2.0", "esd.esd.IO2.1", TOP, {"turns": []}),
    "cvbus_hub": ("esd.c_vbus.p1", "@vbus_hub", TOP, {"turns": []}),
}

# L4 jumpers between vias made above: name -> (via, via). All straight: L4
# under the corner holds nothing else but the ground pour.
JUMPERS = {
    "l4_vbus_join": ("vbus_n", "vbus_s"),
    "l4_vbus_esd": ("vbus_s", "vbus_esd"),
    "l4_vbus_hub": ("vbus_esd", "vbus_hub"),
}

CC1_STOPS = [(19.45, -1.25), (19.0, -1.70)]
"""The south CC pull-down's trace, from contact A5: straight west out of the
land row, 45-degree chamfer onto the line x = 19.0, then south to the joint."""

CC2_STOPS = [(19.40, 1.75), (19.0, 2.15)]
"""The north CC pull-down's trace, from contact B5: straight west out of the
land row, 45-degree chamfer onto the line x = 19.0, then north to the joint."""

CC_JOINTS = {"usb.conn.CC1": [(19.0, -4.956)], "usb.conn.CC2": [(19.0, 4.956)]}
"""Where each trace meets its pull-down's 45-degree leg."""

CC_PULLDOWNS = {"usb.conn.CC1": "usb.cc_rd.0.p1", "usb.conn.CC2": "usb.cc_rd.1.p1"}
"""The CC land of the pull-down on each contact."""

EN_TIE = [(20.30, 8.55), (19.95, 8.20), (19.95, 7.00), (20.30, 6.65)]
"""The EN pin's tie to the VIN pin, chamfered at 45 degrees round the west of
the GND pad between them. It carries only the EN pin's current (0.25 mm)."""

VBUS_N_VIA, VBUS_S_VIA = VIAS["vbus_n"][1], VIAS["vbus_s"][1]
"""Beside the receptacle's two VBUS lands: north (B4/A9) and south (A4/B9)."""

VBUS_HUB_VIA, VBUS_ESD_VIA = VIAS["vbus_hub"][1], VIAS["vbus_esd"][1]
"""The fuse's VBUS pad's via, and the array's VBUS pin's."""


def cc_chain(L, contact, stops, pull_down, joint):
    """One CC pull-down's trace, drawn from both ends onto one point.

    The runtime will not end a route on the pull-down's land ("not
    connectable"), so that half starts at the land. The chain from the
    contact ends on a route point asked for where that half ends: asked for
    a point that exists, the runtime joins it. Asked the other way, onto the
    land, the last leg is refused, and a refused route stays in the design as
    an unrealized object whose sketch blocks the next attempt there.
    """
    path(L, pull_down, TOP, *joint)
    L.sync(timeout=60)
    return path(L, contact, TOP, *stops, joint[-1])


def _via_of(rd, position):
    """The via the runtime placed at ``position``."""
    from jitx.via import Via

    for trace, via in rd.query(Via):
        if trace.transform is not None and via.transform is not None:
            here = trace.transform * via.transform * (0.0, 0.0)
            if abs(here[0] - position[0]) < 0.05 and abs(here[1] - position[1]) < 0.05:
                return via
    return None


def main(rd) -> dict:
    L = rd.layout
    root = rd.root
    vias = {}
    routes = {}

    def vias_batch(b):
        for name, spec in VIAS.items():
            origin, pos, turns = spec[:3]
            kwargs = {"force": True}
            if turns is not None:
                kwargs["turns"] = turns
            if len(spec) > 3:
                # Necked down where the land row leaves no room for the rule's
                # 0.5 mm: the receptacle's VBUS lands sit in a 0.5 mm pitch
                # row (VBUS_STUB_WIDTH).
                kwargs["width"] = spec[3]
            vias[name] = b.via(VIA, lookup(root, origin), pos, TOP, **kwargs)

    error = try_batch(rd, vias_batch, "vias")
    if error:
        return {"error": error}

    def local_batch(b):
        for name in ("vout_cout1", "esd_io1", "esd_io2"):
            start, end, layer, kwargs = ROUTES[name]
            routes[name] = b.route(lookup(root, start), lookup(root, end), layer, **kwargs)

    error = try_batch(rd, local_batch, "local")
    if error:
        return {"error": error, **settle(rd, routes, vias)}

    # Chains of route points are drawn one leg at a time: each leg starts at
    # the point before it.
    vin_fork = path(L, lookup(root, "usb.fuse.p.1"), TOP, VIN_FORK)
    L.sync(timeout=60)
    routes["vin_fuse_reg"] = path(L, vin_fork, TOP, *VIN_REG_STOPS, end=lookup(root, "usb.reg.VIN"))
    routes["vin_fuse_cin"] = path(
        L, vin_fork, TOP, *VIN_CIN_STOPS, end=lookup(root, "usb.c_reg.0.p1")
    )
    routes["cout1_cout2"] = path(
        L,
        _via_of(rd, VIAS["v3v3_vout"][1]),
        TOP,
        *VOUT_TO_COUT2_STOPS,
        end=lookup(root, "usb.c_reg.2.p1"),
    )
    routes["pwrled"] = path(
        L, lookup(root, "leds.r_pwr.p2"), TOP, *PWRLED_STOPS, end=lookup(root, "leds.led_pwr.A")
    )
    routes["en_tie"] = path(
        L, lookup(root, "usb.reg.VIN"), TOP, *EN_TIE, end=lookup(root, "usb.reg.EN"), width=0.25
    )
    for contact in CC_JOINTS:
        stops = CC1_STOPS if contact.endswith("CC1") else CC2_STOPS
        routes[contact.split(".")[-1].lower()] = cc_chain(
            L, lookup(root, contact), stops, lookup(root, CC_PULLDOWNS[contact]), CC_JOINTS[contact]
        )
    # The VBUS lands' stubs, 0.3 mm wide: the runtime's own would be 0.5.
    for name, port in (("vbus_n", "usb.conn.VBUS.1"), ("vbus_s", "usb.conn.VBUS.0")):
        if vias[name].route is not None and vias[name].route.done:
            L.delete(vias[name].route.route)
            L.sync(timeout=30)
        routes[f"{name}_stub"] = path(
            L, lookup(root, port), TOP, end=_via_of(rd, VIAS[name][1]), width=VBUS_STUB_WIDTH
        )
        L.sync(timeout=60)
    if vias["vbus_hub"].route is not None and vias["vbus_hub"].route.done:
        L.delete(vias["vbus_hub"].route.route)
        L.sync(timeout=30)
    routes["vbus_hub_stub"] = path(
        L, lookup(root, "usb.fuse.p.0"), TOP, HUB_BEND, end=_via_of(rd, VIAS["vbus_hub"][1])
    )
    L.sync(timeout=60)

    def jumper_batch(b):
        start, _end, layer, kwargs = ROUTES["cvbus_hub"]
        routes["cvbus_hub"] = b.route(lookup(root, start), vias["vbus_hub"], layer, **kwargs)
        routes["l4_vbus_join"] = b.route(vias["vbus_n"], vias["vbus_s"], BOTTOM)

    error = try_batch(rd, jumper_batch, "jumpers")
    L.sync(timeout=60)
    routes["l4_vbus_esd"] = path(
        L, _via_of(rd, VBUS_S_VIA), BOTTOM, *L4_VBUS_ESD_STOPS, end=_via_of(rd, VBUS_ESD_VIA)
    )
    routes["l4_vbus_hub"] = path(
        L, _via_of(rd, VBUS_ESD_VIA), BOTTOM, *L4_VBUS_HUB_STOPS, end=_via_of(rd, VBUS_HUB_VIA)
    )
    L.sync(timeout=60)

    out = settle(rd, routes, vias)
    if error:
        out["error"] = error
    return out

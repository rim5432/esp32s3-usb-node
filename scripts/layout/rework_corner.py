"""Rebuild the connector corner on the saved board.

    jitx design exec <design> scripts/layout/rework_corner.py [-f name]

The first board had the receptacle facing into the board (its footprint frame
was read the wrong way round), no dam between the receptacle's mask openings,
and a stitch via on a shell slot. This turns the receptacle, draws again what
hung on it with the stage scripts, and moves the parts whose outlines printed
over a neighbour's lands. The rest of the board is not touched.

- ``wipe``: every route, via and control point a session made in the corner
  (x >= 13.95), the whole USB pair (stage 2 draws it from the module's pins),
  and the routes of the parts that move.
- ``wipe_pair``: the pair and the jumpers alone (stage 2 and stage 3 draw
  them again): what ``pair`` made, blocked legs included.
- ``place``: the parts whose floorplan position changed.
- ``corner``: stages 1, 2 and 3 on the emptied corner, the pour held off
  meanwhile (the session's router treats filled pour as an obstacle).
- ``pair``: stages 2 and 3 alone, for a corner whose stage 1 is drawn.
- ``wipe_east`` and ``connector``: the half of the pair from the array's east
  lands to the receptacle, alone.
- ``flow``: the array's two flow-through traces.
- ``jumpers``: stage 3 alone for a pair that is already drawn, in place of
  the jumpers there are: everything a session made behind the data lands
  (``JUMPER_BOX``) goes first.
- ``periph``: the dead SCL stub above the module removed; the I2C0 SCL trace
  from its pin to the pull-up's new place and on to the header; the user
  LEDs' routes to their resistors' new places (stage 5's own routes).
- ``periph_rest``: the end of the SCL trace and the LEDs' routes, when
  ``periph`` has stopped at the pull-up's land.
- ``scl_detour``: the SCL trace's long leg through two fixed bends past the
  BOOT key's east land, which the router had hugged.
- ``c2_up``: the regulator's output capacitor 0.3 mm higher, off its top
  pin's mask opening, and its two 3.3 V routes drawn again (its ground via
  follows its land, stub included).
- ``c2_fix``: what ``c2_up`` left: a second ground via beside the capacitor,
  and its route to the next capacitor, which the router draws only while
  that capacitor's land is open (its via is taken out and made again).
- ``vbus_hub``: the fuse's VBUS trace drawn again through a fixed bend, off
  the CC2 pull-down's land's mask opening.
- ``cleanup``: the hold-off regions, should a run stop before removing them.
- ``leftovers``: what a session made in those places, to read after a wipe.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage1_corner
import stage2_usb
import stage3_stubs
import stage5_periph
from common import (
    BOTTOM,
    TOP,
    VIA,
    drop,
    endpoint,
    in_box,
    lookup,
    near,
    path,
    placed,
    route_ends,
    session,
    stable,
    status,
    try_batch,
    via_status,
)
from floorplan import PLACEMENTS
from jitx.circuit import Route
from jitx.controlpoint import ControlPoint
from jitx.feature import KeepOut
from jitx.landpattern import Pad
from jitx.layerindex import LayerSet, Side
from jitx.proxy import typeof
from jitx.shapes.composites import rectangle
from jitx.via import Via

CORNER_X = 13.95
"""West of this the board is not touched: the pair's run from the module ends
at x = 13.82 and its legs to the array start at 13.98."""

HEADER_Y = 14.5
"""Nothing of the corner's reaches this high: the I2C1 header's two routes
cross the corner from their pull-ups at x = 8 and end at y = 15.6, and stay."""

R3_ROUTES = (-5.8, 12.6, 5.9, 13.9)
"""Where the I2C0 SCL chain's old legs run (y = 13.6) and the SCL pull-up's
old SCL land is; the SDA chain beside it runs at y = 14.3."""

LED_ROUTES = (-7.6, -1.3, -4.2, 1.7)
"""The two user LEDs' resistors' old lands and LED2's old bend points."""

R3_OLD_VIA = (1.0, 10.3)
"""Where the SCL pull-up's 3.3 V via stood."""

MOVED = (
    "usb.conn",
    "esd.esd",
    "usb.cc_rd.0",
    "usb.cc_rd.1",
    "usb.fuse",
    "usb.c_reg.0",
    "usb.c_reg.1",
    "leds.r_pwr",
    "leds.led_pwr",
    "leds.r_user.0",
    "leds.r_user.1",
    "i2c_pullups.0.1",
)
"""The parts whose floorplan position changed."""

C2 = "usb.c_reg.1"
C2_ROUTES = (
    ("vout_cout1", "usb.reg.VOUT", (), "usb.c_reg.1.p1"),
    ("cout1_cout2", "usb.c_reg.1.p1", (), "usb.c_reg.2.p1"),
)
"""C2's two 3.3 V routes, as ``stage1_corner.ROUTES`` has them."""

HOLD_OFF_L4 = (15.0, -3.0, 25.5, 5.2)
HOLD_OFF_L1 = (14.0, -9.5, 27.4, 14.0)
HOLD_OFF_PAIR = (-10.0, -10.8, 14.2, 0.8)
FLOW_WINDOW = (14.4, -1.7, 18.8, 1.7)
JUMPER_BOX = (21.65, -2.3, 25.2, 2.3)
HOLD_OFF_PERIPH = (-8.6, -1.6, 6.2, 14.2)
"""Windows, as x0, y0, x1, y1: the first four to hold the pour off while
routes are drawn (the last of them the pair's diagonal from the module's pad
row to the array); ``JUMPER_BOX`` what ``jumpers`` clears first, east of the
receptacle's data lands (they end at x = 21.59) and inside its shell slots
(y = +-4.325)."""

PAIR_PADS = (
    "mcu.module.landpattern.landpattern.p12",
    "mcu.module.landpattern.landpattern.p13",
    *(f"esd.esd.landpattern.landpattern.p{n}" for n in (0, 2, 3, 5)),
    *(f"usb.conn.landpattern.landpattern.p{n}" for n in (2, 3, 4, 5)),
)
"""The lands the pair and its jumpers start or end at: the module's two USB
lands, the array's four I/O lands, the receptacle's four data contacts."""

ARRAY_PADS = PAIR_PADS[2:6]
"""The array's I/O lands, between which the flow-through traces run."""

EAST_PADS = (*ARRAY_PADS[:2], *PAIR_PADS[6:10])
"""The array's east I/O lands (pins 1 and 3) and the receptacle's four data
contacts: what the array-to-receptacle half of the pair starts and ends at."""

OLD_SEATS = ((-9.2, -10.0), (19.5, 0.0), (19.9, 0.0))
"""Where the merge points stood before the pair changed row."""

SCL_DEAD = ((-18.69, 9.9), (-5.6, 9.9))
"""The bends of the I2C0 SCL trace the first board drew above the module from
IO41. With that trace gone the design gave SCL another pin (``stage5_periph``),
so what is left of it hangs on a land that carries no net: it is removed."""


def _touched(ends) -> bool:
    """Whether a route's ends put it among those to wipe or to inspect."""
    known = [end for end in ends if end is not None]
    if not known:
        return False
    return (
        (all(end[0] >= CORNER_X for end in known) and all(end[1] < HEADER_Y for end in known))
        or any(in_box(end, R3_ROUTES) or in_box(end, LED_ROUTES) for end in known)
        or any(
            near(end, point, 0.35)
            for end in known
            for point in (stage2_usb.I1[:2], stage2_usb.I2[:2])
        )
    )


def leftovers(rd) -> dict:
    """What a session made in the wiped places: the header routes that cross
    the corner on their way to I2C1, and nothing else once the wipe is done."""
    rows = []
    for _, _, route in session(rd, Route):
        ends = route_ends(rd, route)
        if _touched(ends):
            rows.append(
                {"route": [[round(c, 2) for c in end] if end is not None else None for end in ends]}
            )
    for kind, trace, obj in session(rd, ControlPoint, Via):
        here = placed(trace, obj)
        if here is not None and (
            here[0] >= CORNER_X or in_box(here, R3_ROUTES) or in_box(here, LED_ROUTES)
        ):
            rows.append({kind.__name__: [round(c, 2) for c in here]})
    return {"count": len(rows), "objects": rows}


def wipe(rd) -> dict:
    """Remove what the corner, the pair and the moved parts hang on."""
    L = rd.layout
    doomed = [route for _, _, route in session(rd, Route) if _touched(route_ends(rd, route))]
    routes = drop(L, doomed)
    ends = set()
    for _, _, route in session(rd, Route):
        ends.update(stable(getattr(route, side)) for side in ("source", "destination"))
    points = []
    for _, trace, cp in session(rd, ControlPoint):
        here = placed(trace, cp)
        if here is None or stable(cp) in ends:
            continue
        pair = typeof(cp).__name__ == "PairInsertion" and any(
            near(here, point, 0.35) for point in (stage2_usb.I1[:2], stage2_usb.I2[:2])
        )
        if pair or here[0] >= CORNER_X or in_box(here, R3_ROUTES) or in_box(here, LED_ROUTES):
            points.append(cp)
    dropped = drop(L, points)
    vias = drop(
        L,
        [
            via
            for _, trace, via in session(rd, Via)
            if (here := placed(trace, via)) is not None
            and (here[0] >= CORNER_X or near(here, R3_OLD_VIA, 0.1))
        ],
    )
    L.sync(timeout=60)
    return {"routes": routes, "points": dropped, "vias": vias}


def _at(pos, targets, tol: float = 0.08) -> bool:
    return pos is not None and any(near(pos, target, tol) for target in targets)


def _pads(rd, suffixes) -> list:
    """Board positions of the lands whose path ends in one of ``suffixes``."""
    found = []
    for trace, pad in rd.query(Pad):
        if (
            trace.transform is None
            or pad.transform is None
            or not any(str(trace.path).endswith(s) for s in suffixes)
        ):
            continue
        found.append(tuple(trace.transform * pad.transform * (0.0, 0.0)))
    return found


def wipe_pair(rd) -> dict:
    """The pair and the jumpers as a session made them: the runs and the legs
    (a blocked leg included), the merge points, the jumpers' vias with their
    stubs. The array's flow-through traces stay: they are stage 1's."""
    L = rd.layout
    seats = [
        spec[:2]
        for spec in (stage2_usb.I1, stage2_usb.I2, stage2_usb.I3, stage2_usb.I4, *OLD_SEATS)
    ]
    marks = [*_pads(rd, PAIR_PADS), *seats]
    array = _pads(rd, ARRAY_PADS)
    jumper_vias = [spec[1] for spec in stage3_stubs.VIAS.values()]

    doomed = []
    for _, _, route in session(rd, Route):
        ends = route_ends(rd, route)
        # A run's sketch ends 0.09 mm short of its merge points' centres.
        if any(_at(end, jumper_vias) for end in ends) or (
            any(_at(end, marks, 0.2) for end in ends)
            and not all(_at(end, array, 0.2) for end in ends)
        ):
            doomed.append(route)
    routes = drop(L, doomed)
    points = drop(
        L,
        [
            cp
            for _, _, cp in session(rd, ControlPoint)
            if typeof(cp).__name__ in ("PairInsertion", "PairPoint")
        ],
    )
    vias = drop(
        L, [via for _, trace, via in session(rd, Via) if _at(placed(trace, via), jumper_vias)]
    )
    L.sync(timeout=60)
    return {"routes": routes, "points": points, "vias": vias}


def wipe_east(rd) -> dict:
    """The half of the pair from the array's east lands to the receptacle:
    both merge points, their legs (blocked ones too) and the run between."""
    L = rd.layout
    seats = [spec[:2] for spec in (stage2_usb.I3, stage2_usb.I4, *OLD_SEATS[1:])]
    marks = [*_pads(rd, EAST_PADS), *seats]
    array = _pads(rd, ARRAY_PADS)
    doomed = []
    for _, _, route in session(rd, Route):
        ends = route_ends(rd, route)
        if any(_at(end, marks, 0.2) for end in ends) and not all(
            _at(end, array, 0.2) for end in ends
        ):
            doomed.append(route)
    routes = drop(L, doomed)
    points = drop(
        L,
        [
            cp
            for _, trace, cp in session(rd, ControlPoint)
            if typeof(cp).__name__ in ("PairInsertion", "PairPoint")
            and _at(placed(trace, cp), seats, 0.2)
        ],
    )
    L.sync(timeout=60)
    return {"routes": routes, "points": points}


def flow(rd) -> dict:
    """The array's two flow-through traces, stage 1's (``esd_io1``, ``esd_io2``):
    each line's two lands joined under the package."""
    L = rd.layout
    top = _hold_off(L, FLOW_WINDOW, TOP)
    L.sync(timeout=90)
    try:
        routes = {}
        error = try_batch(
            rd,
            lambda b: [
                routes.update(
                    {
                        name: b.route(
                            lookup(rd.root, stage1_corner.ROUTES[name][0]),
                            lookup(rd.root, stage1_corner.ROUTES[name][1]),
                            TOP,
                        )
                    }
                )
                for name in ("esd_io1", "esd_io2")
            ],
            "flow",
        )
        L.sync(timeout=60)
        return {
            **{name: status(pending) for name, pending in routes.items()},
            **({"error": error} if error else {}),
        }
    finally:
        _release(L, top)


def connector(rd) -> dict:
    """The pair from the array's east lands to the receptacle, on a board
    whose module half is drawn."""
    L = rd.layout
    top = _hold_off(L, HOLD_OFF_L1, TOP)
    L.sync(timeout=90)
    try:
        return stage2_usb.connector(rd)
    finally:
        _release(L, top)


def place(rd) -> dict:
    """The parts whose floorplan position changed."""
    L = rd.layout
    with L.batch() as b:
        for key in MOVED:
            x, y, rotation = PLACEMENTS[key]
            b.place(lookup(rd.root, key), (x, y), rotation, on=Side.Top)
    L.sync(timeout=60)
    return {"placed": list(MOVED)}


def _hold_off(L, box, layer):
    x0, y0, x1, y1 = box
    return L.region(
        KeepOut(
            rectangle(x1 - x0, y1 - y0).at((x0 + x1) / 2, (y0 + y1) / 2), LayerSet(layer), pour=True
        )
    )


def _release(L, *regions) -> None:
    for region in regions:
        L.delete(region.region)
    L.sync(timeout=90)


def _pair(rd) -> dict:
    """Stages 2 and 3: the pair from the module's pins to the receptacle's
    B-row contacts, and the A-row jumpers."""
    out = {**stage2_usb.module(rd), **stage2_usb.array(rd), **stage2_usb.connector(rd)}
    out["stage3"] = stage3_stubs.main(rd)
    return out


def pair(rd) -> dict:
    """The pair and the A-row jumpers on a corner whose stage 1 is drawn."""
    L = rd.layout
    bottom, top, diagonal = (
        _hold_off(L, HOLD_OFF_L4, BOTTOM),
        _hold_off(L, HOLD_OFF_L1, TOP),
        _hold_off(L, HOLD_OFF_PAIR, TOP),
    )
    L.sync(timeout=90)
    try:
        return _pair(rd)
    finally:
        _release(L, top, bottom, diagonal)


def corner(rd) -> dict:
    """Stages 1, 2 and 3 on the emptied corner, the pour held off meanwhile."""
    L = rd.layout
    bottom, top, diagonal = (
        _hold_off(L, HOLD_OFF_L4, BOTTOM),
        _hold_off(L, HOLD_OFF_L1, TOP),
        _hold_off(L, HOLD_OFF_PAIR, TOP),
    )
    L.sync(timeout=90)
    try:
        out = {"stage1": stage1_corner.main(rd)}
        out.update(_pair(rd))
        return out
    finally:
        _release(L, top, bottom, diagonal)


def jumpers(rd) -> dict:
    """Stage 3 alone for a pair that is already drawn: what a session made in
    ``JUMPER_BOX`` is removed first (routes, then their bends, then the vias)."""
    L = rd.layout
    doomed = []
    for kind in (Route, ControlPoint, Via):
        for _kind, trace, obj in session(rd, kind):
            ends = route_ends(rd, obj) if kind is Route else (placed(trace, obj),)
            if any(end is not None and in_box(end, JUMPER_BOX) for end in ends):
                doomed.append((kind, obj))
    removed = {}
    for kind in (Route, ControlPoint, Via):
        removed[kind.__name__] = drop(L, [obj for k, obj in doomed if k is kind])
    L.sync(timeout=60)
    bottom, top = _hold_off(L, HOLD_OFF_L4, BOTTOM), _hold_off(L, HOLD_OFF_L1, TOP)
    L.sync(timeout=90)
    try:
        return {"removed": removed, **stage3_stubs.main(rd)}
    finally:
        _release(L, top, bottom)


def periph(rd) -> dict:
    """The I2C0 SCL trace at its new pin and pull-up, and the user LEDs'
    routes, at their new places."""
    L = rd.layout
    hold = _hold_off(L, HOLD_OFF_PERIPH, TOP)
    L.sync(timeout=90)
    try:
        dead = drop(
            L,
            [
                route
                for _, _, route in session(rd, Route)
                if any(_at(end, SCL_DEAD, 0.2) for end in route_ends(rd, route))
            ],
        )
        dead += drop(
            L,
            [
                cp
                for _, trace, cp in session(rd, ControlPoint)
                if _at(placed(trace, cp), SCL_DEAD, 0.2)
            ],
        )
        L.sync(timeout=60)
        out = {"dead_scl_removed": dead}
        out.update(
            stage5_periph.run(
                rd,
                "i2c0_scl_mcu",
                "i2c0_scl_hdr",
                "v3v3_i2c0_scl_pull",
                "led1_mcu",
                "led1_res",
                "led2_mcu",
                "led2_res",
            )
        )
        return out
    finally:
        _release(L, hold)


SCL_TAIL = (-4.45, 12.844)
"""The last bend of the I2C0 SCL trace (``stage5_periph.ROUTES``), 0.7 mm
west of its pull-up's SCL land."""

REST = (
    "v3v3_i2c0_scl_pull",
    "i2c0_scl_hdr",
    "led1_mcu",
    "led1_res",
    "led1_gnd",
    "led2_mcu",
    "led2_res",
    "led2_gnd",
)
"""What follows it: the SCL pull-up's 3.3 V stub, the trace on to the header,
and the user LEDs' six routes (their ground side included: the resistors'
move dropped them all)."""


def periph_rest(rd) -> dict:
    """What ``periph`` left once: the SCL trace's last leg from ``SCL_TAIL``
    onto its pull-up's land, then ``REST``. What a route already joins is not
    asked for again: the runtime refuses a second route between two joined
    ends, or drops the request. ``stage5_periph.run`` knows a route's lands;
    a route named by ports it asks for regardless."""
    L = rd.layout
    hold = _hold_off(L, HOLD_OFF_PERIPH, TOP)
    L.sync(timeout=90)
    try:
        out = {}
        # The runtime refuses a route between two joined ends, so the leg is
        # asked for only while no route leaves the bend.
        if not any(
            _at(end, (SCL_TAIL,))
            for _, _, route in session(rd, Route)
            for end in route_ends(rd, route)
        ):
            tail = next(
                cp
                for _, trace, cp in session(rd, ControlPoint)
                if _at(placed(trace, cp), (SCL_TAIL,))
            )
            out["i2c0_scl_mcu"] = status(
                L.route(tail, endpoint(rd, stage5_periph.ROUTES["i2c0_scl_mcu"][2]), TOP)
            )
            L.sync(timeout=60)
        out.update(stage5_periph.run(rd, *REST))
        return out
    finally:
        _release(L, hold)


SCL_FROM = (-4.45, 6.60)
"""Where the I2C0 SCL trace turns north-east of the module (its third bend,
``stage5_periph.ROUTES``); the leg from here to ``SCL_TAIL`` is the long one."""

SCL_BENDS = ((-0.2, 7.5), (-0.2, 9.3))
"""That leg past the BOOT key's east land (x -1.5 to -0.5, y 8.075 to 8.825),
one bend below it and one above. Left to itself the router hugged the land:
0.189 mm from its lower corner, under the 0.2 mm rule. At x = -0.2 the trace
(0.118 mm, the stackup's 50 ohm) is 0.24 mm from the land."""


def scl_detour(rd) -> dict:
    """The SCL trace's long leg redrawn through ``SCL_BENDS``."""
    L = rd.layout
    hold = _hold_off(L, HOLD_OFF_PERIPH, TOP)
    L.sync(timeout=90)
    try:
        points = {}
        legs = []
        for _, trace, cp in session(rd, ControlPoint):
            at = placed(trace, cp)
            for name, pos in (("from", SCL_FROM), ("tail", SCL_TAIL)):
                if _at(at, (pos,)):
                    points.setdefault(name, cp)
        for _, _, route in session(rd, Route):
            ends = [end for end in route_ends(rd, route) if end is not None]
            if any(near(end, SCL_FROM, 0.1) for end in ends) and any(
                near(end, SCL_TAIL, 0.1) for end in ends
            ):
                legs.append(route)
        out = {"removed": drop(L, legs)}
        L.sync(timeout=60)
        current = points["from"]
        for bend in SCL_BENDS:
            current = L.route_point(current, bend, TOP).control_point
            L.sync(timeout=60)
        out["last leg"] = status(L.route(current, points["tail"], TOP))
        L.sync(timeout=60)
        return out
    finally:
        _release(L, hold)


def c2_up(rd) -> dict:
    """C2 at its new place and its three routes drawn again: its lower land
    came 0.074 mm from the regulator's top pin, a mask dam under JLCPCB's
    0.10 mm (``scripts/gerber/check_packet.py``)."""
    L = rd.layout
    lands = _pads(rd, ("usb.c_reg[1].landpattern.p[1]", "usb.c_reg[1].landpattern.p[2]"))
    doomed = [
        route
        for _, _, route in session(rd, Route)
        if any(_at(end, lands, 0.2) for end in route_ends(rd, route))
    ]
    removed = drop(L, doomed)
    L.sync(timeout=60)
    x, y, rotation = PLACEMENTS[C2]
    with L.batch() as b:
        b.place(lookup(rd.root, C2), (x, y), rotation, on=Side.Top)
    L.sync(timeout=60)
    hold = _hold_off(L, HOLD_OFF_L1, TOP)
    L.sync(timeout=90)
    try:
        out = {"removed": removed}
        for name, start, stops, end in C2_ROUTES:
            out[name] = status(path(L, endpoint(rd, start), TOP, *stops, end=endpoint(rd, end)))
            L.sync(timeout=60)
        # The ground via follows its land when the part moves, its stub with it.
        out["gnd_via"] = [
            list(placed(trace, via))
            for _, trace, via in session(rd, Via)
            if _at(placed(trace, via), (stage1_corner.VIAS["gnd_cout1"][1],), 0.06)
        ]
        return out
    finally:
        _release(L, hold)


C2_STRAY_VIA = (25.2, 11.1)
"""Where C2's ground via stood before the part moved: ``c2_up`` as first run
made a second one there, not having found the first (it had moved with its
land)."""

C2_C3_BENDS = ((25.55, 8.35), (25.2, 8.4))
"""Bends through which C2's route to C3 was tried and not made: what those
runs left is cleared."""

C3_VIA = stage1_corner.VIAS["v3v3_cout2"][1]
"""C3's 3.3 V via with its stub from C3's land: taken out while C2's route to
C3 is drawn and made again after it."""


def _joins(ends, a, b, tol: float = 0.2) -> bool:
    """Whether a route's two ends are at ``a`` and at ``b``."""
    return len(ends) == 2 and (
        (_at(ends[0], a, tol) and _at(ends[1], b, tol))
        or (_at(ends[0], b, tol) and _at(ends[1], a, tol))
    )


def c2_fix(rd) -> dict:
    """What ``c2_up`` left: a second ground via beside C2, half-drawn tries at
    C2's route to C3, and that route itself.

    The router draws a connection only while it is open. Once ``vout_cout1``
    joined C2 to the regulator's output, C2 and C3 were joined through the
    3.3 V plane (C3 through its own via), and a route from one to the other
    made nothing ("the request makes 0 routes"): on the first board the
    trace was drawn before the plane existed. So C3's via and its stub go
    first, the trace is drawn into the open land, and the via is made again
    with its stub."""
    L = rd.layout
    out = {
        "via_removed": drop(
            L,
            [
                via
                for _, trace, via in session(rd, Via)
                if _at(placed(trace, via), (C2_STRAY_VIA,), 0.06)
            ],
        )
    }
    lands = (
        _pads(rd, ("usb.c_reg[1].landpattern.p[1]",)),
        _pads(rd, ("usb.c_reg[2].landpattern.p[1]",)),
    )

    def joins(route, a, b) -> bool:
        return _joins([end for end in route_ends(rd, route) if end is not None], a, b)

    out["stale_removed"] = drop(
        L,
        [
            route
            for _, _, route in session(rd, Route)
            if any(_at(end, C2_C3_BENDS, 0.05) for end in route_ends(rd, route) if end is not None)
        ],
    )
    out["stale_removed"] += drop(
        L,
        [
            cp
            for _, trace, cp in session(rd, ControlPoint)
            if _at(placed(trace, cp), C2_C3_BENDS, 0.05)
        ],
    )
    L.sync(timeout=60)
    joined = any(
        joins(route, *lands) and route.status is not None and route.status.routed
        for _, _, route in session(rd, Route)
    )
    if joined:
        out["cout1_cout2"] = "drawn"
        return out
    out["c3_stub_removed"] = drop(
        L, [route for _, _, route in session(rd, Route) if joins(route, lands[1], (C3_VIA,))]
    )
    out["c3_via_removed"] = drop(
        L, [via for _, trace, via in session(rd, Via) if _at(placed(trace, via), (C3_VIA,), 0.06)]
    )
    hold = _hold_off(L, HOLD_OFF_L1, TOP)
    L.sync(timeout=90)
    try:
        out["cout1_cout2"] = status(
            path(L, endpoint(rd, "usb.c_reg.1.p1"), TOP, end=endpoint(rd, "usb.c_reg.2.p1"))
        )
        L.sync(timeout=60)
        out["c3_via"] = via_status(
            L.via(VIA, endpoint(rd, "usb.c_reg.2.p1"), C3_VIA, TOP, force=True)
        )
        L.sync(timeout=60)
        return out
    finally:
        _release(L, hold)


HUB_VIA = stage1_corner.VIAS["vbus_hub"][1]
HUB_BEND = stage1_corner.HUB_BEND
FUSE_LAND = (16.6, 9.0)
"""The hub via, the bend its stub from the fuse is drawn through, and the
centre of the fuse's VBUS land (``stage1_corner.HUB_BEND``)."""


def vbus_hub(rd) -> dict:
    """The fuse's VBUS trace to the hub via drawn again through ``HUB_BEND``.

    ``turns`` is a guide only: the router drew one straight diagonal from the
    fuse's land to the via. Its edge passed the CC2 pull-down's CC land at the
    copper rule's 0.2 mm, which left 0.074 mm of mask to the land's opening
    (JLCPCB's rule: 0.10 mm). The via stays where it is; only the trace goes."""
    L = rd.layout
    hub = stage1_corner._via_of(rd, HUB_VIA)
    if hub is None:
        return {"error": f"no via at {HUB_VIA}"}

    def is_stub(route) -> bool:
        return _joins(
            [end for end in route_ends(rd, route) if end is not None], (FUSE_LAND,), (HUB_VIA,), 0.3
        )

    out = {"removed": drop(L, [route for _, _, route in session(rd, Route) if is_stub(route)])}
    L.sync(timeout=60)
    hold = _hold_off(L, HOLD_OFF_L1, TOP)
    L.sync(timeout=90)
    try:
        out["stub"] = status(path(L, endpoint(rd, "usb.fuse.p.0"), TOP, HUB_BEND, end=hub))
        L.sync(timeout=60)
        return out
    finally:
        _release(L, hold)


def cleanup(rd) -> dict:
    """Any hold-off region a stopped run left."""
    L = rd.layout
    doomed = [
        region
        for trace, region in rd.query(KeepOut)
        if trace.transform is not None and "session" in str(trace.path).lower()
    ]
    gone = drop(L, doomed)
    L.sync(timeout=60)
    return {"removed": gone}


def main(rd) -> dict:
    out = {"wipe": wipe(rd)}
    out["leftovers"] = leftovers(rd)
    out.update(place(rd))
    out["corner"] = corner(rd)
    out["periph"] = periph(rd)
    return out

"""Stage 5: the peripheral headers and the user LEDs.

`jitx design exec <design> scripts/layout/stage5_periph.py [-f name]`

The module's pins are chosen by where the route starts (the pin assignment
locks to the routed pad), so each net starts at the pad nearest its target:

- above the module: three parallel runs at 0.4 mm pitch, innermost first:
  I2C0 SDA (10.3), UART RX (10.7), UART TX (11.1), each turning north in the
  same order, so nothing crosses. I2C0 SCL is on pin 25 (IO48), on the
  module's east side: it leaves eastward under the BOOT key and climbs west
  of the SCL pull-up. (The first board had it on IO41, above the module: a
  pin locks to the pad its route starts at, and the lock went with the
  route.)
- east of the module: I2C1 SDA and SCL run north, SDA west of SCL;
- below the module: SPI runs under the USB pair, CS innermost (IO18 is the
  nearest pin) and SCK outermost, each dropping to its header pin in order.

Bends are route points (exact positions); ``turns`` are only a guide.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import TOP, VIA, endpoint, land, near, path, route_ends, session, status
from jitx.circuit import Route
from jitx.run.layout import RequestRejected
from jitx.via import Via

HDR = "headers."
I2C_HDR = "landpattern.landpattern."
PULL = "i2c_pullups."

# name: (origin, (x, y))
VIAS = {
    # Below the pull-up, clear of the BOOT key's outline (silk over a tented
    # via is nothing, a via under a key's hand-soldered lands is).
    "v3v3_i2c0_scl_pull": (PULL + "0.1.landpattern.p[2]", (-3.75, 9.75)),
    "v3v3_i2c1_scl_pull": (PULL + "1.1.p2", (8.0, 8.2)),
    "gnd_leds": ("leds.led_user[0].landpattern.landpattern.p0", (-1.2, 0.3)),
}

# name: (start, stops, end); a None end leaves the last route point open
ROUTES = {
    # I2C0
    "i2c0_sda_mcu": (
        "mcu.module.IO42",
        [(-19.96, 9.70), (-19.36, 10.30), (-6.80, 10.30), (-6.20, 10.90), (-6.20, 13.656)],
        PULL + "0.0.p1",
    ),
    "i2c0_sda_hdr": (
        PULL + "0.0.p1",
        [(-4.644, 14.30), (2.47, 14.30), (3.07, 14.90)],
        HDR + "i2c_hdr.0." + I2C_HDR + "p2",
    ),
    "i2c0_sda_pwr": (
        PULL + "0.0.p2",
        [(-3.854, 16.444), (-3.01, 15.60)],
        HDR + "i2c_hdr.0." + I2C_HDR + "p0",
    ),
    # SCL runs through its pull-up's SCL pad with pure 45-degree bends past
    # the BOOT key's east land (-0.05) and straight northwest onto R3.p1,
    # then north and 45-degree east parallel to I2C0_SDA at y = 13.85.
    "i2c0_scl_mcu": (
        "mcu.module.IO48",
        [(-7.55, 5.715), (-6.665, 6.60), (-0.85, 6.60), (-0.05, 7.40), (-0.05, 9.144)],
        PULL + "0.1.p1",
    ),
    "i2c0_scl_hdr": (
        PULL + "0.1.landpattern.p[1]",
        [(-3.75, 13.45), (-3.35, 13.85), (4.91, 13.85), (5.61, 14.55)],
        HDR + "i2c_hdr.0." + I2C_HDR + "p3",
    ),
    # UART: the module's own UART0 pins (concentric 45-degree bus with I2C0_SDA)
    "uart_tx": (
        "mcu.module.TXD0",
        [(-22.50, 10.10), (-21.50, 11.10), (-11.53, 11.10), (-10.73, 11.90)],
        HDR + "uart_hdr." + I2C_HDR + "p2",
    ),
    "uart_rx": (
        "mcu.module.RXD0",
        [(-21.23, 9.90), (-20.43, 10.70), (-8.99, 10.70), (-8.19, 11.50)],
        HDR + "uart_hdr." + I2C_HDR + "p3",
    ),
    # I2C1 (concentric 45-degree bends)
    "i2c1_sda_mcu": (
        "mcu.module.IO11",
        [(5.20, -1.905), (6.00, -1.105), (6.00, 11.556), (6.80, 12.356)],
        PULL + "1.0.p1",
    ),
    "i2c1_sda_hdr": (
        PULL + "1.0.p1",
        [(14.87, 12.356), (15.67, 13.156)],
        HDR + "i2c_hdr.1." + I2C_HDR + "p2",
    ),
    "i2c1_sda_pwr": (
        PULL + "1.0.p2",
        [(9.034, 14.044)],
        HDR + "i2c_hdr.1." + I2C_HDR + "p0",
    ),
    "i2c1_scl_mcu": (
        "mcu.module.IO10",
        [(5.20, -3.175), (6.60, -1.775), (6.60, 10.044), (7.40, 10.844)],
        PULL + "1.1.p1",
    ),
    "i2c1_scl_hdr": (
        PULL + "1.1.p1",
        [(17.41, 10.844), (18.21, 11.644)],
        HDR + "i2c_hdr.1." + I2C_HDR + "p3",
    ),
    # SPI (concentric 45-degree waterfall at 0.40 mm bus pitch)
    "spi_sck": (
        "mcu.module.IO15",
        [(-17.42, -10.65), (-16.12, -11.95), (-7.57, -11.95), (-6.77, -12.75)],
        HDR + "spi_hdr." + I2C_HDR + "p2",
    ),
    "spi_mosi": (
        "mcu.module.IO16",
        [(-16.15, -10.45), (-15.05, -11.55), (-5.03, -11.55), (-4.23, -12.35)],
        HDR + "spi_hdr." + I2C_HDR + "p3",
    ),
    "spi_miso": (
        "mcu.module.IO17",
        [(-14.88, -10.25), (-13.98, -11.15), (-2.49, -11.15), (-1.69, -11.95)],
        HDR + "spi_hdr." + I2C_HDR + "p4",
    ),
    "spi_cs": (
        "mcu.module.IO18",
        [(-13.61, -10.05), (-12.91, -10.75), (0.05, -10.75), (0.85, -11.55)],
        HDR + "spi_hdr." + I2C_HDR + "p5",
    ),
    # user LEDs, land to land. Which form of endpoint the runtime has an ID
    # for changed from one capture to the next while the design was walked by
    # attribute (``common.lookup``); the same lands from ``common.endpoint``
    # have one. Lands are named so that a route can be recognised as drawn
    # (``drawn``): the MCU's pin for a net is wherever its route starts.
    "led1_mcu": (
        "mcu.module.landpattern.landpattern.p20",
        [(-7.70, 0.635), (-7.135, 1.20)],
        "leds.r_user[0].landpattern.p[1]",
    ),  # pin 21, IO13
    "led1_res": (
        "leds.r_user[0].landpattern.p[2]",
        [],
        "leds.led_user[0].landpattern.landpattern.p1",
    ),
    "led1_gnd": ("leds.led_user[0].landpattern.landpattern.p0", [], "@gnd_leds"),
    # LED2 on the pin below IO13, so its trace stays south of LED1's.
    "led2_mcu": (
        "mcu.module.landpattern.landpattern.p19",
        [],
        "leds.r_user[1].landpattern.p[1]",
    ),  # pin 20, IO12
    "led2_res": (
        "leds.r_user[1].landpattern.p[2]",
        [],
        "leds.led_user[1].landpattern.landpattern.p1",
    ),
    "led2_gnd": ("leds.led_user[1].landpattern.landpattern.p0", [], "@gnd_leds"),
}

GROUPS = {
    "i2c0": (
        "v3v3_i2c0_scl_pull",
        "i2c0_sda_mcu",
        "i2c0_sda_hdr",
        "i2c0_sda_pwr",
        "i2c0_scl_mcu",
        "i2c0_scl_hdr",
    ),
    "uart": ("uart_tx", "uart_rx"),
    "i2c1": (
        "v3v3_i2c1_scl_pull",
        "i2c1_sda_mcu",
        "i2c1_sda_hdr",
        "i2c1_sda_pwr",
        "i2c1_scl_mcu",
        "i2c1_scl_hdr",
    ),
    "spi": ("spi_sck", "spi_mosi", "spi_miso", "spi_cs"),
    "leds": ("gnd_leds", "led1_mcu", "led1_res", "led1_gnd", "led2_mcu", "led2_res", "led2_gnd"),
}


class _FoundVia:
    """A routing via made by an earlier run, standing in for a pending one."""

    def __init__(self, via, position):
        self.via = via
        self.position = position
        self.route = None


def existing_via(rd, pos, tol=0.05):
    """A routing via already at ``pos``, so a re-run reuses it, not doubles it."""
    for trace, via in rd.query(Via):
        if trace.transform is None:
            continue
        at = trace.transform * via.transform * (0.0, 0.0)
        if abs(at[0] - pos[0]) < tol and abs(at[1] - pos[1]) < tol and "link" in str(trace.path):
            return _FoundVia(via, pos)
    return None


def drawn(rd, start, target, tol: float = 0.15) -> bool:
    """Whether a route already runs from ``start`` to ``target``, two places
    on the board: the first leg of a route asked for again. The runtime
    refuses a second route between two joined ends, or drops the request."""
    if start is None or target is None:
        return False
    for _, _, route in session(rd, Route):
        ends = [end for end in route_ends(rd, route) if end is not None]
        if (
            sum(near(end, start, tol) for end in ends) == 1
            and sum(near(end, target, tol) for end in ends) == 1
        ):
            return True
    return False


def run(rd, *names) -> dict:
    L = rd.layout
    vias = {}
    routes = {}
    for name in names:
        if name in VIAS:
            origin, pos = VIAS[name]
            vias[name] = existing_via(rd, pos)
            if vias[name] is None:
                vias[name] = L.via(VIA, endpoint(rd, origin), pos, TOP, force=True)
            elif not drawn(rd, land(rd, origin), pos):
                # Left by a run that stopped before the stub from the pad was
                # drawn (the SCL pull-up takes its 3.3 V through this via).
                vias[name].route = L.route(endpoint(rd, origin), vias[name].via, TOP)
            L.sync(timeout=60)
            continue
        start, stops, end = ROUTES[name]
        target = stops[0] if stops else None
        if end and end.startswith("@"):
            # A via this route ends on: made above, found from an earlier run,
            # or made now.
            ref = end[1:]
            if ref not in vias:
                origin, pos = VIAS[ref]
                vias[ref] = existing_via(rd, pos) or L.via(
                    VIA, endpoint(rd, origin), pos, TOP, force=True
                )
                L.sync(timeout=60)
            end = vias[ref].via
            target = target or vias[ref].position
        elif end:
            target = target or land(rd, end)
            end = endpoint(rd, end)
        if drawn(rd, land(rd, start), target):
            routes[name] = "drawn"
            continue
        try:
            routes[name] = path(L, endpoint(rd, start), TOP, *stops, end=end)
        except RequestRejected as e:
            # The refusal is this route's result; the rest are still asked for.
            routes[name] = f"rejected: {e.message}"[:200]
        L.sync(timeout=60)
    out = {
        "routes": {
            k: (v if isinstance(v, str) else status(v) if hasattr(v, "route") else "point")
            for k, v in routes.items()
        }
    }
    out["routes"].update(
        {f"{k}!stub": status(v.route) for k, v in vias.items() if v.route is not None}
    )
    out["vias"] = {k: [round(c, 3) for c in v.position] for k, v in vias.items()}
    return out


def i2c0(rd) -> dict:
    return run(rd, *GROUPS["i2c0"])


def uart(rd) -> dict:
    return run(rd, *GROUPS["uart"])


def i2c1(rd) -> dict:
    return run(rd, *GROUPS["i2c1"])


def spi(rd) -> dict:
    return run(rd, *GROUPS["spi"])


def leds(rd) -> dict:
    return run(rd, *GROUPS["leds"])


def leds2(rd) -> dict:
    """Only LED2's three connections, for a board that already has LED1's."""
    return run(rd, "led2_mcu", "led2_res", "led2_gnd")


def main(rd) -> dict:
    out = {}
    for group in GROUPS.values():
        out.update(run(rd, *group))
    return out

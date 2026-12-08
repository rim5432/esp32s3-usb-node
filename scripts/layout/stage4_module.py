"""Stage 4: the module's support circuit and the two switches.

`jitx design exec <design> scripts/layout/stage4_module.py [-f name]`

- ``reseat``: the support row and the I2C0 pull-ups at their floorplan
  positions (the row is spaced so a via fits between neighbouring 0603 pads).
- ``power``: 3V3 and EN for the module, GND for the support parts.
- ``switches``: RST on EN, BOOT on IO0, with their GND sides tied.

All on L1. The module's GND pins 1 and 40 sit in the L1 ground pour under the
module; the headers' 3V3 and GND pins are through-hole and sit in the L3 and
L2/L4 planes.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import TOP, VIA, lookup, path, status
from floorplan import PLACEMENTS
from jitx.layerindex import Side

MODULE = "mcu.module.landpattern.landpattern."
SWITCH = "mcu.rst_sw.landpattern.landpattern."
BOOT = "mcu.boot_sw.landpattern.landpattern."

# name: (origin port/pad, (x, y))
VIAS = {
    # 3V3: one via between the two VCC capacitors, one under the module above
    # pin 2, one below the EN pull-up.
    "v3v3_caps": ("mcu.c_vcc.0.p1", (-25.7, -10.156)),
    "v3v3_pin2": ("mcu.module.VCC", (-25.04, -7.2)),
    "v3v3_r_en": ("mcu.r_en.p2", (-21.25, -12.9)),
    # GND: between the capacitors and between the first capacitor and the EN
    # capacitor; the mounting-hole keepout leaves no room below the row.
    "gnd_caps": ("mcu.c_vcc.1.p2", (-25.7, -11.3)),
    "gnd_cen": ("mcu.c_vcc.0.p2", (-23.85, -11.6)),
    "gnd_rst": (SWITCH + "p2", (-17.0, -16.45)),
}

# name: (start, stops, end); all on L1
ROUTES = {
    "vcc_pin": ("mcu.module.VCC", (), "mcu.c_vcc.0.p1"),
    "vcc_caps": ("mcu.c_vcc.1.p1", (), "@v3v3_caps"),
    "gnd_caps": ("@gnd_caps", (), "mcu.c_vcc.0.p2"),
    "gnd_cen": ("@gnd_cen", ((-24.094, -11.844),), "mcu.c_vcc.0.p2"),
    "en_pin": ("mcu.module.EN", ((-23.77, -9.65), (-23.264, -10.156)), "mcu.c_en.p1"),
    "en_pull": ("mcu.c_en.p1", (), "mcu.r_en.p1"),
    "en_rst": ("mcu.r_en.p1", ((-20.0, -11.406),), SWITCH + "p0"),
    "rst_tie": (SWITCH + "p0", (), SWITCH + "p1"),
    "rst_gnd": ("@gnd_rst", (), SWITCH + "p3"),
    "io0_boot": ("mcu.module.IO0", ((-8.5, 8.75), (-8.2, 8.45)), BOOT + "p0"),
    "boot_tie": (BOOT + "p0", (), BOOT + "p1"),
    "boot_gnd": (BOOT + "p2", (), BOOT + "p3"),
}

RESEATED = ("mcu.c_vcc.0", "mcu.c_en", "mcu.r_en", "i2c_pullups.0.0", "i2c_pullups.0.1")


def endpoint(rd, ref, vias):
    """Resolve a path, or ``@via`` to a via created in this run."""
    return vias[ref[1:]].via if ref.startswith("@") else lookup(rd.root, ref)


def reseat(rd) -> dict:
    L = rd.layout
    with L.batch() as b:
        for key in RESEATED:
            x, y, rot = PLACEMENTS[key]
            b.place(lookup(rd.root, key), (x, y), rot, on=Side.Top)
    L.sync(timeout=60)
    return {"reseated": list(RESEATED)}


def make_vias(rd, names) -> dict:
    L = rd.layout
    vias = {}
    for name in names:
        origin, pos = VIAS[name]
        vias[name] = L.via(VIA, lookup(rd.root, origin), pos, TOP, force=True)
    L.sync(timeout=60)
    return vias


def make_routes(rd, names, vias) -> dict:
    L = rd.layout
    routes = {}
    for name in names:
        start, stops, end = ROUTES[name]
        routes[name] = path(L, endpoint(rd, start, vias), TOP, *stops, end=endpoint(rd, end, vias))
    L.sync(timeout=60)
    return routes


def power(rd) -> dict:
    vias = make_vias(rd, ("v3v3_caps", "v3v3_pin2", "v3v3_r_en", "gnd_caps", "gnd_cen"))
    routes = make_routes(
        rd, ("vcc_pin", "vcc_caps", "gnd_caps", "gnd_cen", "en_pin", "en_pull", "en_rst"), vias
    )
    return {
        "routes": {k: status(v) for k, v in routes.items()},
        "vias": {k: [round(c, 3) for c in v.position] for k, v in vias.items()},
    }


def switches(rd) -> dict:
    vias = make_vias(rd, ("gnd_rst",))
    routes = make_routes(rd, ("rst_tie", "rst_gnd", "io0_boot", "boot_tie", "boot_gnd"), vias)
    return {
        "routes": {k: status(v) for k, v in routes.items()},
        "vias": {k: [round(c, 3) for c in v.position] for k, v in vias.items()},
    }


def main(rd) -> dict:
    reseat(rd)
    out = power(rd)
    out.update(switches(rd))
    return out

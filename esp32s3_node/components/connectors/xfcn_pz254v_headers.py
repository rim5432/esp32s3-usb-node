"""XFCN PZ254V-11-04P and PZ254V-11-06P: 2.54 mm pitch vertical pin headers.

Source: the LCSC catalogue rows for C492403 and C492405 and their EasyEDA
symbols (read at build time; see ``datasheets/sourcing/``): 1 x 4P and 1 x 6P,
2.54 mm pitch, through-hole, square pad 1 at the left of the row in the
catalogue footprint.

The land patterns are the LCSC catalogue footprints (recorded in
``lcsc.lock.json``): 1.7 mm pads on a 2.54 mm pitch, drill radius 0.55 mm.
"""

from jitx.component import Component
from jitx.net import Port
from jitxlib.jlcpcb import LCSCLandpattern, LCSCPart
from jitxlib.symbols.box import BoxSymbol


class Pz254v1104p(Component):
    """PZ254V-11-04P: 1 x 4 pin header, 2.54 mm pitch."""

    manufacturer = "XFCN"
    mpn = "PZ254V-11-04P"
    reference_designator_prefix = "J"
    lcsc = LCSCPart("C492403")

    p = [Port() for _ in range(4)]
    """Pins 1 to 4, left to right in the catalogue footprint."""

    landpattern = LCSCLandpattern(ports={"1": p[0], "2": p[1], "3": p[2], "4": p[3]})
    symbol = BoxSymbol()


class Pz254v1106p(Component):
    """PZ254V-11-06P: 1 x 6 pin header, 2.54 mm pitch."""

    manufacturer = "XFCN"
    mpn = "PZ254V-11-06P"
    reference_designator_prefix = "J"
    lcsc = LCSCPart("C492405")

    p = [Port() for _ in range(6)]
    """Pins 1 to 6, left to right in the catalogue footprint."""

    landpattern = LCSCLandpattern(
        ports={"1": p[0], "2": p[1], "3": p[2], "4": p[3], "5": p[4], "6": p[5]}
    )
    symbol = BoxSymbol()


Device: type[Pz254v1104p] = Pz254v1104p

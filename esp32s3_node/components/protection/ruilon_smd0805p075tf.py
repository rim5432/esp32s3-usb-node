"""RUILON SMD0805P075TF: 0805 resettable PTC fuse, 750 mA hold, 1.5 A trip, 6 V.

Source: the LCSC catalogue row for C20979 and its EasyEDA symbol (read at build
time; see ``datasheets/sourcing/SMD0805P075TF-lcsc.txt``): hold current 750 mA,
trip current 1.5 A, 6 V, resistance 70 mOhm min to 385 mOhm max, 0805, two
terminals.

The hold current sits above the ESP32-S3-WROOM-1's peak transmit current
(355 mA on the C2913202 catalogue row) with room for the peripherals, and its
0.385 Ohm maximum drops under 0.15 V at that current, which keeps the regulator
input above 4.5 V from a 5 V bus.

The land pattern is the LCSC catalogue footprint of C20979 (recorded in
``lcsc.lock.json``): 0805, two 1.0 x 1.5 mm pads.
"""

from jitx.component import Component
from jitx.net import Port
from jitxlib.jlcpcb import LCSCLandpattern, LCSCPart
from jitxlib.symbols.box import BoxSymbol


class Smd0805p075tf(Component):
    """SMD0805P075TF: resettable fuse, 0.75 A hold."""

    manufacturer = "RUILON (Shenzhen Ruilon)"
    mpn = "SMD0805P075TF"
    reference_designator_prefix = "F"
    lcsc = LCSCPart("C20979")

    p = [Port() for _ in range(2)]
    """The fuse's two terminals: catalogue pads 1 and 2."""

    landpattern = LCSCLandpattern(ports={"1": p[0], "2": p[1]})
    symbol = BoxSymbol()


Device: type[Smd0805p075tf] = Smd0805p075tf

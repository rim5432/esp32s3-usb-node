"""Hubei KENTO KT-0603R: SMD LED, red 0603.

Source: the LCSC catalogue row for C2286 and its EasyEDA symbol (read at build
time; see ``datasheets/sourcing/``). The symbol names pin 1 "A" (anode) and
pin 2 "K" (cathode), and in the catalogue footprint pad 1 is at +x and pad 2
at -x.

Forward voltage 1.8 to 2.4 V, 20 mA maximum, 300 mcd.

The land pattern is the LCSC catalogue footprint (recorded in
``lcsc.lock.json``).
"""

from jitx.component import Component
from jitx.net import Port
from jitxlib.jlcpcb import LCSCLandpattern, LCSCPart
from jitxlib.symbols.diode.led import LEDSymbol


class Kt0603r(Component):
    """KT-0603R: red LED, 0603."""

    manufacturer = "Hubei KENTO Elec"
    mpn = "KT-0603R"
    reference_designator_prefix = "D"
    lcsc = LCSCPart("C2286")

    A = Port()
    """Anode: catalogue pad 1."""
    K = Port()
    """Cathode: catalogue pad 2."""

    landpattern = LCSCLandpattern(ports={"1": A, "2": K})
    symbol = LEDSymbol()


Device: type[Kt0603r] = Kt0603r

"""Hubei KENTO KT-0805G: SMD LED, green 0805.

Source: the LCSC catalogue row for C2297 and its EasyEDA symbol (read at build
time; see ``datasheets/sourcing/``). The symbol names pin 1 "A" (anode) and
pin 2 "K" (cathode), and in the catalogue footprint pad 1 is at +x and pad 2
at -x.

Forward voltage 2.6 to 3.1 V, 5 mA maximum, 430 mcd.

The land pattern is the LCSC catalogue footprint (recorded in
``lcsc.lock.json``).
"""

from jitx.component import Component
from jitx.net import Port
from jitxlib.jlcpcb import LCSCLandpattern, LCSCPart
from jitxlib.symbols.diode.led import LEDSymbol


class Kt0805g(Component):
    """KT-0805G: green LED, 0805."""

    manufacturer = "Hubei KENTO Elec"
    mpn = "KT-0805G"
    reference_designator_prefix = "D"
    lcsc = LCSCPart("C2297")

    A = Port()
    """Anode: catalogue pad 1."""
    K = Port()
    """Cathode: catalogue pad 2."""

    landpattern = LCSCLandpattern(ports={"1": A, "2": K})
    symbol = LEDSymbol()


Device: type[Kt0805g] = Kt0805g

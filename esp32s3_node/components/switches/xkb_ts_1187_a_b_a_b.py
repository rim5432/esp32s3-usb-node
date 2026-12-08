"""XKB Connection TS-1187A-B-A-B: SPST tactile switch, SMD, 5.1 x 5.1 mm.

Source: the LCSC catalogue row for C318884 and its EasyEDA symbol (read at build
time; see ``datasheets/sourcing/TS-1187A-B-A-B-lcsc.txt``). The symbol draws one
throw between pins 1 and 2 and the other between pins 3 and 4, so pins 1 and 2
are one terminal and pins 3 and 4 the other.

The land pattern is the LCSC catalogue footprint of C318884 (recorded in
``lcsc.lock.json``): pins 1 and 2 on the row at y = +1.85, pins 3 and 4 on the
row at y = -1.85, 1.0 x 0.75 mm pads.
"""

from jitx.component import Component
from jitx.net import Port
from jitxlib.jlcpcb import LCSCLandpattern, LCSCPart
from jitxlib.symbols.box import BoxSymbol, PinGroup, Row


class Ts1187abab(Component):
    """TS-1187A-B-A-B: push to close A to B."""

    manufacturer = "XKB Connection"
    mpn = "TS-1187A-B-A-B"
    reference_designator_prefix = "SW"
    lcsc = LCSCPart("C318884")

    A = Port()
    """One terminal: catalogue pads 1 and 2."""
    B = Port()
    """The other terminal: catalogue pads 3 and 4."""

    landpattern = LCSCLandpattern(ports={"1": A, "2": A, "3": B, "4": B})

    def __init__(self) -> None:
        self.symbol = BoxSymbol(rows=[Row(left=[PinGroup([self.A])], right=[PinGroup([self.B])])])


Device: type[Ts1187abab] = Ts1187abab

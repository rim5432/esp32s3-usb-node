"""HRO (Korean Hroparts Elec) TYPE-C-31-M-12: 16-pin USB Type-C receptacle.

Source: HRO, "TYPE-C-31-M-12" drawing no. 2020-12-08, sheet 1 of 1
(``docs/HRO_TYPE-C-31-M-12_C165948.pdf``):

- Pin table, bottom right: A1 GND, A2 VBUS, A3 VBUS, A4 VBUS, A5 CC1, A6 DP1,
  A7 DN1, A8 SBU1, A9 VBUS, A12 GND; B1 GND, B4 VBUS, B5 CC2, B6 DP2, B7 DN2,
  B8 SBU2, B9 VBUS, B12 GND.
- "RECOMMEND P.C.B LAYOUT (COMPONENT SIDE)": 12 signal contacts on a 0.5 mm
  pitch, order along the row B8 A5 B7 A6 A7 B6 A8 B5, with the wide GND and
  VBUS pads at each end, and four shell tabs.

The land pattern is the LCSC catalogue footprint of C165948 (recorded in
``lcsc.lock.json``). The catalogue merges the paired contacts into one land each:
A1 with B12, B1 with A12, A4 with B9 and B4 with A9. The shell tabs are numbered
1 to 4. Contacts on one land share one port.

Footprint frame (``lcsc.lock.json``, the same view as the drawing's
"RECOMMEND P.C.B LAYOUT (COMPONENT SIDE)"): the solder tails are at the back of
the body, y = +2.474; the body runs from y = +2.256 to its front at y = -5.094;
the plug enters at the front, so the mating face is the -y side. The drawing
puts the PCB EDGE 5.79 mm behind the rear shell slots (slot centres at
y = +1.706), which leaves the front tabs 1.6 mm on the board and the receptacle
standing 1.01 mm past the edge: the plug's overmould needs that overhang.
The first board built on this footprint had it the other way round, pads at
the edge and the face 8.6 mm inside the board, and could not be plugged into.
"""

from jitx.component import Component
from jitx.net import DiffPair, Port
from jitxlib.jlcpcb import LCSCLandpattern, LCSCPart
from jitxlib.symbols.box import BoxSymbol, PinGroup, Row

MATING_FACE_Y = -5.094
"""Connector-frame y of the mating face: the front line of the catalogue body
outline (its layer 99 region spans y = -5.094 to +2.256). A design places the
receptacle so that this line, not the pad row, is at the board edge."""

PCB_EDGE_Y = -4.084
"""Connector-frame y of the PCB edge in the drawing's recommended layout: the
rear shell slots' centre (y = +1.706) less the drawing's 5.79 mm. Placing the
origin at ``board edge - PCB_EDGE_Y`` along the way the face points puts the
face ``MATING_FACE_Y - PCB_EDGE_Y`` = 1.01 mm past the edge."""


class TypeC31M12(Component):
    """USB Type-C receptacle, 16 signal pins and the shell, SMD."""

    manufacturer = "Korean Hroparts Elec (HRO)"
    mpn = "TYPE-C-31-M-12"
    datasheet = (
        "https://www.lcsc.com/datasheet/lcsc_datasheet_2205251630_"
        "Korean-Hroparts-Elec-TYPE-C-31-M-12_C165948.pdf"
    )
    reference_designator_prefix = "J"
    lcsc = LCSCPart("C165948")

    GND = [Port() for _ in range(2)]
    """GND[0]: land A1/B12. GND[1]: land B1/A12."""
    VBUS = [Port() for _ in range(2)]
    """VBUS[0]: land A4/B9. VBUS[1]: land B4/A9."""
    CC1 = Port()
    """Contact A5."""
    CC2 = Port()
    """Contact B5."""
    D0 = DiffPair()
    """The A-row data contacts: ``D0.p`` is A6 (DP1), ``D0.n`` is A7 (DN1)."""
    D1 = DiffPair()
    """The B-row data contacts: ``D1.p`` is B6 (DP2), ``D1.n`` is B7 (DN2)."""
    SBU1 = Port()
    """Contact A8: sideband use, no function on a USB 2.0-only device."""
    SBU2 = Port()
    """Contact B8: sideband use, no function on a USB 2.0-only device."""
    SHIELD = Port()
    """The connector shell, on its four through-hole tabs (catalogue pads 1-4)."""

    landpattern = LCSCLandpattern(
        ports={
            "A1B12": GND[0],
            "B1A12": GND[1],
            "A4B9": VBUS[0],
            "B4A9": VBUS[1],
            "A5": CC1,
            "B5": CC2,
            "A6": D0.p,
            "A7": D0.n,
            "B6": D1.p,
            "B7": D1.n,
            "A8": SBU1,
            "B8": SBU2,
            "1": SHIELD,
            "2": SHIELD,
            "3": SHIELD,
            "4": SHIELD,
        }
    )

    def __init__(self) -> None:
        self.symbol = BoxSymbol(
            rows=[
                Row(left=[PinGroup(self.VBUS)], right=[PinGroup(self.GND)]),
                Row(
                    left=[
                        PinGroup([self.D0.p, self.D0.n]),
                        PinGroup([self.D1.p, self.D1.n]),
                        PinGroup([self.CC1, self.CC2]),
                    ],
                    right=[PinGroup([self.SBU1, self.SBU2, self.SHIELD])],
                ),
            ]
        )


Device: type[TypeC31M12] = TypeC31M12

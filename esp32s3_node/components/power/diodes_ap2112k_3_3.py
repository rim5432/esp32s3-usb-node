"""Diodes Incorporated AP2112K-3.3TRG1: 600 mA low-dropout linear regulator, 3.3 V
fixed output, SOT-25.

Source: Diodes Incorporated, "AP2112: 600mA Low Dropout Linear Regulator",
DS39724 Rev. 4-1, June 2017 (``docs/AP2112_DS39724.pdf``):

- "Pin Descriptions" table, SOT25 column: 1 VIN, 2 GND, 3 EN, 4 NC, 5 VOUT.
- "Typical Applications Circuit", Note 4: use X7R or X5R dielectric for the
  input and output capacitors.
- Features: 250 mV dropout at 600 mA; the block diagram shows the 3 MOhm
  pull-down on EN, so EN tied to VIN keeps the regulator on.

The land pattern is the LCSC catalogue footprint of C51118 (recorded in
``lcsc.lock.json``): SOT-25-5, 0.95 mm pitch.
"""

from jitx.component import Component
from jitx.net import Port
from jitxlib.jlcpcb import LCSCLandpattern, LCSCPart
from jitxlib.symbols.box import BoxSymbol, PinGroup, Row


class Ap2112k33(Component):
    """AP2112K-3.3TRG1: 3.3 V, 600 mA LDO."""

    manufacturer = "Diodes Incorporated"
    mpn = "AP2112K-3.3TRG1"
    datasheet = "https://www.diodes.com/assets/Datasheets/AP2112.pdf"
    reference_designator_prefix = "U"
    lcsc = LCSCPart("C51118")

    VIN = Port()
    """Pin 1: input voltage."""
    GND = Port()
    """Pin 2."""
    EN = Port()
    """Pin 3: chip enable, H = on."""
    NC = Port()
    """Pin 4: no connection."""
    VOUT = Port()
    """Pin 5: 3.3 V output."""

    landpattern = LCSCLandpattern(ports={"1": VIN, "2": GND, "3": EN, "4": NC, "5": VOUT})

    def __init__(self) -> None:
        self.symbol = BoxSymbol(
            rows=[
                Row(
                    left=[PinGroup([self.VIN, self.EN])],
                    right=[PinGroup([self.VOUT, self.NC, self.GND])],
                )
            ]
        )


Device: type[Ap2112k33] = Ap2112k33

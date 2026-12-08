"""STMicroelectronics USBLC6-2SC6: 2-line USB 2.0 ESD protection, SOT-23-6L.

Source: STMicroelectronics, "USBLC6-2: Very low capacitance ESD protection for
USB 2.0 high speed and Ethernet links", Doc ID 11265 Rev 5
(``docs/usblc6-2.pdf``):

- Front-page pinout: "1 I/O1, 6 I/O1, 2 GND, 5 VBUS, 3 I/O2, 4 I/O2". Pin 1 and
  pin 6 are the same line, I/O1, on opposite sides of the package; pin 3 and
  pin 4 are I/O2.
- Section "How to ensure a good ESD protection": the lines run to the I/O pins,
  the VBUS pin and the GND plane by tracks "as short as possible"; the flow
  through routing runs each protected line straight under the package between
  its two pins.

The land pattern is the LCSC catalogue footprint of C7519 (recorded in
``lcsc.lock.json``): SOT-23-6L, 0.95 mm pitch, pins 1-3 at y = -1.149 and pins
6-4 at y = +1.149, so pin 6 sits opposite pin 1 and pin 4 opposite pin 3.
"""

from jitx.component import Component
from jitx.net import Port
from jitxlib.jlcpcb import LCSCLandpattern, LCSCPart
from jitxlib.symbols.box import BoxSymbol, PinGroup, Row


class UsbLc62Sc6(Component):
    """USBLC6-2SC6: two flow-through ESD channels and a VBUS clamp."""

    manufacturer = "STMicroelectronics"
    mpn = "USBLC6-2SC6"
    datasheet = "https://www.st.com/resource/en/datasheet/usblc6-2.pdf"
    reference_designator_prefix = "U"
    lcsc = LCSCPart("C7519")

    IO1 = [Port() for _ in range(2)]
    """Line I/O1: ``IO1[0]`` is pin 1, ``IO1[1]`` is pin 6 opposite it."""
    GND = Port()
    """Pin 2."""
    IO2 = [Port() for _ in range(2)]
    """Line I/O2: ``IO2[0]`` is pin 3, ``IO2[1]`` is pin 4 opposite it."""
    VBUS = Port()
    """Pin 5: protects VBUS."""

    landpattern = LCSCLandpattern(
        ports={
            "1": IO1[0],
            "2": GND,
            "3": IO2[0],
            "4": IO2[1],
            "5": VBUS,
            "6": IO1[1],
        }
    )

    def __init__(self) -> None:
        self.symbol = BoxSymbol(
            rows=[
                Row(
                    left=[PinGroup([self.IO1[0], self.IO2[0]])],
                    right=[PinGroup([self.IO1[1], self.IO2[1]])],
                ),
                Row(left=[PinGroup([self.VBUS])], right=[PinGroup([self.GND])]),
            ]
        )


Device: type[UsbLc62Sc6] = UsbLc62Sc6

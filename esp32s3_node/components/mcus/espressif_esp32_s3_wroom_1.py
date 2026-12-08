"""Espressif ESP32-S3-WROOM-1-N16R8: ESP32-S3 module with 16 MB flash, 8 MB octal
PSRAM and an on-board PCB antenna.

Source: Espressif Systems, "ESP32-S3-WROOM-1 & ESP32-S3-WROOM-1U Datasheet", v1.8
(``docs/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf``):

- Table 3-1 "Pin Definitions" (section 3.2): every pin number and name used here.
- Figure 3-1 "Pin Layout (Top View)": pin 1 top-left, 1-14 down the left edge,
  15-26 along the bottom edge, 27-40 up the right edge, antenna at the top.
- Figure 11-1 "ESP32-S3-WROOM-1 Recommended PCB Land Pattern": pads 1.5 x 0.9 mm
  on a 1.27 mm pitch, pad centres at x = +-8.75, and a 3 x 3 grid of 0.9 mm
  thermal lands on a 1.4 mm pitch, each with one via.
- Note b under Table 3-1: on modules with Octal SPI PSRAM (the ``R8`` suffix) pins
  IO35, IO36 and IO37 are connected to the PSRAM and are not available.

The land pattern is the LCSC catalogue footprint of C2913202 (recorded in
``lcsc.lock.json``), which matches Figure 11-1 dimension for dimension.

Footprint frame, shared by Figure 11-1 and the catalogue: the origin is the
centre of the pad ring. The module body spans x from -9 to +9 and y from
-9.115 to +16.385; the antenna area is the top 6 mm, y from +10.385 to +16.385
("6" and "7.49" in Figure 11-1).
"""

from jitx.component import Component
from jitx.feature import KeepOut
from jitx.landpattern import Landpattern
from jitx.layerindex import LayerSet
from jitx.net import DiffPair, Port
from jitx.shapes.composites import rectangle
from jitxlib.jlcpcb import LCSCLandpattern, LCSCPart
from jitxlib.symbols.box import BoxSymbol, PinGroup, Row

ANTENNA_AREA_DEPTH = 6.0
"""Figure 11-1: the antenna area is 6 mm deep (dim "6")."""

ANTENNA_BOUNDARY_Y = 10.385
"""Figure 11-1: 7.49 from the body's top edge to pad 1's centre (y = 8.895)."""

MODULE_WIDTH = 18.0
"""Figure 10-1 "ESP32-S3-WROOM-1 Physical Dimensions": 18 +-0.2 mm."""

ANTENNA_KEEPOUT_MARGIN = 0.5
"""Keepout margin around the antenna area, in mm. Espressif Systems, "ESP32-S3
Hardware Design Guidelines", section "Module Placement": no copper, routing or
vias under the antenna on any layer; 0.5 mm covers the body's +-0.2 mm tolerance
and the placement tolerance."""


class AntennaKeepout(Landpattern):
    """The antenna keepout, in the module's own frame so it travels with the part.

    Espressif Systems, "ESP32-S3 Hardware Design Guidelines", section "Module
    Placement" and its Figure "Keepout Zone for ESP32-S3 Module's Antenna": no
    copper on any layer under the PCB antenna. The keepout covers the antenna
    area plus a margin, on every copper layer, for pours, vias and routes.
    """

    def __init__(self) -> None:
        margin = ANTENNA_KEEPOUT_MARGIN
        self.antenna_keepout = KeepOut(
            rectangle(MODULE_WIDTH + 2 * margin, ANTENNA_AREA_DEPTH + 2 * margin).at(
                0.0, ANTENNA_BOUNDARY_Y + ANTENNA_AREA_DEPTH / 2
            ),
            layers=LayerSet.all(),
            pour=True,
            via=True,
            route=True,
        )


class Esp32S3Wroom1Module(Component):
    """ESP32-S3-WROOM-1-N16R8, 41 pins: 40 castellated pads and the thermal pad."""

    manufacturer = "Espressif Systems"
    mpn = "ESP32-S3-WROOM-1-N16R8"
    datasheet = (
        "https://www.espressif.com/sites/default/files/documentation/"
        "esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf"
    )
    reference_designator_prefix = "U"
    lcsc = LCSCPart("C2913202")

    # Pin order and names from Table 3-1.
    GND = [Port() for _ in range(2)]
    """Pins 1 (GND[0]) and 40 (GND[1])."""
    VCC = Port()
    """Pin 2, "3V3": power supply, 3.0 to 3.6 V."""
    EN = Port()
    """Pin 3: chip enable, high = on."""
    IO4 = Port()
    """Pin 4."""
    IO5 = Port()
    """Pin 5."""
    IO6 = Port()
    """Pin 6."""
    IO7 = Port()
    """Pin 7."""
    IO15 = Port()
    """Pin 8."""
    IO16 = Port()
    """Pin 9."""
    IO17 = Port()
    """Pin 10."""
    IO18 = Port()
    """Pin 11."""
    IO8 = Port()
    """Pin 12."""
    USB = DiffPair()
    """USB data: ``USB.p`` is pin 14 (IO20, USB_D+) and ``USB.n`` is pin 13 (IO19,
    USB_D-), the default functions in Table 3-1."""
    IO3 = Port()
    """Pin 15: strapping pin (JTAG signal source)."""
    IO46 = Port()
    """Pin 16: strapping pin (boot mode, ROM message printing)."""
    IO9 = Port()
    """Pin 17."""
    IO10 = Port()
    """Pin 18."""
    IO11 = Port()
    """Pin 19."""
    IO12 = Port()
    """Pin 20."""
    IO13 = Port()
    """Pin 21."""
    IO14 = Port()
    """Pin 22."""
    IO21 = Port()
    """Pin 23."""
    IO47 = Port()
    """Pin 24."""
    IO48 = Port()
    """Pin 25."""
    IO45 = Port()
    """Pin 26: strapping pin (VDD_SPI voltage)."""
    IO0 = Port()
    """Pin 27: strapping pin (boot mode)."""
    IO35 = Port()
    """Pin 28: Octal SPI PSRAM on the -R8 module (Table 3-1, note b)."""
    IO36 = Port()
    """Pin 29: Octal SPI PSRAM on the -R8 module (Table 3-1, note b)."""
    IO37 = Port()
    """Pin 30: Octal SPI PSRAM on the -R8 module (Table 3-1, note b)."""
    IO38 = Port()
    """Pin 31."""
    IO39 = Port()
    """Pin 32."""
    IO40 = Port()
    """Pin 33."""
    IO41 = Port()
    """Pin 34."""
    IO42 = Port()
    """Pin 35."""
    RXD0 = Port()
    """Pin 36, "RXD0": U0RXD, GPIO44."""
    TXD0 = Port()
    """Pin 37, "TXD0": U0TXD, GPIO43."""
    IO2 = Port()
    """Pin 38."""
    IO1 = Port()
    """Pin 39."""
    EPAD = Port()
    """Pin 41: the thermal pad, nine lands (Figure 11-1)."""

    landpattern = LCSCLandpattern(
        ports={
            "1": GND[0],
            "2": VCC,
            "3": EN,
            "4": IO4,
            "5": IO5,
            "6": IO6,
            "7": IO7,
            "8": IO15,
            "9": IO16,
            "10": IO17,
            "11": IO18,
            "12": IO8,
            "13": USB.n,
            "14": USB.p,
            "15": IO3,
            "16": IO46,
            "17": IO9,
            "18": IO10,
            "19": IO11,
            "20": IO12,
            "21": IO13,
            "22": IO14,
            "23": IO21,
            "24": IO47,
            "25": IO48,
            "26": IO45,
            "27": IO0,
            "28": IO35,
            "29": IO36,
            "30": IO37,
            "31": IO38,
            "32": IO39,
            "33": IO40,
            "34": IO41,
            "35": IO42,
            "36": RXD0,
            "37": TXD0,
            "38": IO2,
            "39": IO1,
            "40": GND[1],
            "41": EPAD,
        }
    )
    antenna = AntennaKeepout()

    def __init__(self) -> None:
        # Two boxes: power, control, USB and reserved pins; then the pins any
        # GPIO-matrix function can use.
        self.symbol_control = BoxSymbol(
            rows=[
                Row(
                    left=[PinGroup([self.VCC, self.EN]), PinGroup(self.GND), PinGroup([self.EPAD])],
                    right=[
                        PinGroup([self.USB.p, self.USB.n]),
                        PinGroup([self.IO0, self.IO3, self.IO45, self.IO46]),
                        PinGroup([self.IO35, self.IO36, self.IO37]),
                    ],
                )
            ]
        )
        self.symbol_gpio = BoxSymbol(
            rows=[
                Row(
                    left=[
                        PinGroup(
                            [
                                self.IO1,
                                self.IO2,
                                self.IO4,
                                self.IO5,
                                self.IO6,
                                self.IO7,
                                self.IO8,
                                self.IO9,
                                self.IO10,
                                self.IO11,
                                self.IO12,
                                self.IO13,
                                self.IO14,
                            ]
                        )
                    ],
                    right=[
                        PinGroup(
                            [
                                self.IO15,
                                self.IO16,
                                self.IO17,
                                self.IO18,
                                self.IO21,
                                self.IO38,
                                self.IO39,
                                self.IO40,
                                self.IO41,
                                self.IO42,
                                self.TXD0,
                                self.RXD0,
                                self.IO47,
                                self.IO48,
                            ]
                        )
                    ],
                )
            ]
        )

    def gpio_pool(self) -> list[Port]:
        """Pins a peripheral may be routed to through the GPIO matrix, in pin order.

        The ESP32-S3 GPIO matrix can place I2C, SPI and UART signals on any of
        these. Left out: IO35-IO37 (Octal SPI PSRAM on the -R8 module, Table 3-1
        note b); the strapping pins IO0, IO3, IO45 and IO46 (section 4 "Boot
        Configurations"); and IO19/IO20, the dedicated USB pins.
        """
        return [
            self.IO1,
            self.IO2,
            self.IO4,
            self.IO5,
            self.IO6,
            self.IO7,
            self.IO8,
            self.IO9,
            self.IO10,
            self.IO11,
            self.IO12,
            self.IO13,
            self.IO14,
            self.IO15,
            self.IO16,
            self.IO17,
            self.IO18,
            self.IO21,
            self.IO38,
            self.IO39,
            self.IO40,
            self.IO41,
            self.IO42,
            self.TXD0,
            self.RXD0,
            self.IO47,
            self.IO48,
        ]


Device: type[Esp32S3Wroom1Module] = Esp32S3Wroom1Module

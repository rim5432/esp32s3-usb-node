"""ESP32-S3-WROOM-1 with its reset, boot and decoupling parts, offering its
GPIO-matrix pins to pin assignment.

Supporting circuitry, Espressif Systems, "ESP32-S3 Hardware Design Guidelines"
(``docs/esp32-s3_hardware_design_guidelines_en.pdf`), "Schematic Checklist" and
"Power Supply": the EN pin's RC delay of a 10 kOhm pull-up and a 1 uF capacitor,
and decoupling at the module's 3V3 pin.

Pin freedom: the ESP32-S3 GPIO matrix can route I2C, SPI and UART signals to
any free GPIO, so each peripheral is composed from single GPIO requirements
rather than from fixed pin groups. ``@provide(GPIO)`` offers every pin as its
own choice, so the two I2C buses, the SPI port, the UART and the LEDs never
share a pin, whichever the routes settle on.
"""

from jitx.circuit import Circuit
from jitx.common import GPIO, Power
from jitx.inspect import Trace, visit
from jitx.landpattern import Pad
from jitx.net import Net, Port, ShortTrace, provide
from jitx.units import V, kohm, nF, uF
from jitxlib.jlcpcb import JLC04161H_1080
from jitxlib.parts import AtLeast, AtMost, Capacitor, OneOf, Resistor
from jitxlib.protocols.serial import I2C, SPI, UART
from jitxlib.protocols.usb import USB2

from ..components.mcus.espressif_esp32_s3_wroom_1 import Esp32S3Wroom1Module
from ..components.switches.xkb_ts_1187_a_b_a_b import Ts1187abab
from ..constraints.rules import GroundTag, PowerTag, SignalTag

EN_PULLUP = 10 * kohm
"""Hardware Design Guidelines, "Schematic Checklist": 10 kOhm pull-up on EN."""

EN_DELAY = 1 * uF
"""Hardware Design Guidelines, "Schematic Checklist": 1 uF capacitor on EN."""

VCC_CAPACITANCE = (10 * uF, 100 * nF)
"""Bulk and high-frequency decoupling for the module's 3V3 pin."""

CAP_RATING = AtLeast(10 * V)
"""10 V parts: derated for DC bias on the 3.3 V rail."""

CAP_DIELECTRIC = OneOf(("X7R", "X5R"))
"""Stable dielectrics only; Y5V or Z5U lose most of their capacitance biased."""


def _centre(trace: Trace, pad: Pad) -> tuple[float, float]:
    """A pad's centre in this circuit's frame: the transforms on the way down
    to the pad, composed. A pad's own transform is only local to its land
    pattern, which here is one level below the module, inside the module."""
    assert trace.transform is not None and pad.transform is not None
    x, y = trace.transform * pad.transform * (0.0, 0.0)
    return (x, y)


class Esp32S3Wroom1(Circuit):
    """The module, its keys and decoupling, and its pins offered by function."""

    power = Power()
    """3.3 V supply for the module."""
    usb = USB2()
    """USB 2.0 data, on pins 13 (D-) and 14 (D+)."""

    def __init__(self) -> None:
        self.module = Esp32S3Wroom1Module()
        module = self.module

        # Reset: RC delay on EN, and the RST key pulling EN to ground.
        self.r_en = Resistor(resistance=EN_PULLUP, tolerance=AtMost(0.01))
        self.c_en = Capacitor(
            capacitance=EN_DELAY,
            rated_voltage_dc=CAP_RATING,
            temperature_coefficient_code=CAP_DIELECTRIC,
        )
        self.rst_sw = Ts1187abab()
        self.EN = module.EN + self.r_en.p1 + self.c_en.p1 + self.rst_sw.A

        # Boot: the BOOT key pulling IO0 to ground.
        self.boot_sw = Ts1187abab()
        self.IO0 = module.IO0 + self.boot_sw.A

        # 3V3 at pin 2, the EN pull-up, and decoupling right at that pin.
        self.V3V3 = self.power.Vp + module.VCC + self.r_en.p2
        self.c_vcc = [
            Capacitor(
                capacitance=value,
                rated_voltage_dc=CAP_RATING,
                temperature_coefficient_code=CAP_DIELECTRIC,
            )
            for value in VCC_CAPACITANCE
        ]
        self.c_vcc_st = [ShortTrace(cap.p1, module.VCC) for cap in self.c_vcc]

        # Ground: pins 1, 40 and the thermal pad, the EN capacitor, both keys
        # and the decoupling.
        self.GND = Net(
            [
                self.power.Vn,
                *module.GND,
                module.EPAD,
                self.c_en.p2,
                self.rst_sw.B,
                self.boot_sw.B,
                *(cap.p2 for cap in self.c_vcc),
            ],
            name="GND",
        )

        # The thermal pad's nine lands to the ground plane: one via each, on the
        # land's centre (Figure 11-1, "Via for thermal pad").
        epads = module.landpattern.mapping[module.EPAD]
        assert not isinstance(epads, Pad)
        self.epad_vias = [
            JLC04161H_1080.StdViaTentedFilled().at(*_centre(trace, pad))
            for trace, pad in visit(module, Pad)
            if pad in epads
        ]
        assert len(self.epad_vias) == len(epads)
        self.GND += Net(self.epad_vias)

        # Not usable on this board: the remaining strapping pins, and the Octal
        # SPI PSRAM lines of the -R8 module.
        for pin in (module.IO3, module.IO45, module.IO46, module.IO35, module.IO36, module.IO37):
            pin.no_connect()

        # USB data straight off the module's dedicated pins.
        self.USB_P = self.usb.data.p + module.USB.p
        self.USB_N = self.usb.data.n + module.USB.n

        GroundTag().assign(self.GND)
        PowerTag().assign(self.V3V3)
        SignalTag().assign(self.EN, self.IO0)

    @provide(GPIO)
    def gpio(self, g: GPIO) -> list[dict[Port, Port]]:
        """Every GPIO-matrix pin, each offered once."""
        return [{g.gpio: pin} for pin in self.module.gpio_pool()]

    def _bus_pin(self) -> GPIO:
        """One GPIO-matrix pin, taken from this module's GPIO offer."""
        return self.require(GPIO)

    @provide(I2C)
    def i2c_a(self, bus: I2C) -> list[dict[Port, Port]]:
        """The first I2C bus: SDA and SCL each on any free pin."""
        sda = self._bus_pin()
        scl = self._bus_pin()
        return [{bus.sda: sda.gpio, bus.scl: scl.gpio}]

    @provide(I2C)
    def i2c_b(self, bus: I2C) -> list[dict[Port, Port]]:
        """The second I2C bus: SDA and SCL each on any other free pin."""
        sda = self._bus_pin()
        scl = self._bus_pin()
        return [{bus.sda: sda.gpio, bus.scl: scl.gpio}]

    @provide(SPI(cs=True))
    def spi(self, bus: SPI) -> list[dict[Port, Port]]:
        """The SPI port: SCK, COPI, CIPO and CS each on any free pin."""
        assert bus.cs and bus.copi and bus.cipo
        sck = self._bus_pin()
        copi = self._bus_pin()
        cipo = self._bus_pin()
        cs = self._bus_pin()
        return [{bus.sck: sck.gpio, bus.copi: copi.gpio, bus.cipo: cipo.gpio, bus.cs: cs.gpio}]

    @provide(UART)
    def uart(self, bus: UART) -> list[dict[Port, Port]]:
        """The UART: TX and RX each on any free pin."""
        assert bus.tx and bus.rx
        tx = self._bus_pin()
        rx = self._bus_pin()
        return [{bus.tx: tx.gpio, bus.rx: rx.gpio}]


Device: type[Esp32S3Wroom1] = Esp32S3Wroom1

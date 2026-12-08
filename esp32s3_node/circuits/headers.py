"""The four peripheral headers: two I2C, one SPI and one UART, on 2.54 mm pins.

Pin order on every header, silkscreened on the board: 3V3, GND, then the
signals. I2C: 3V3 / GND / SDA / SCL. UART: 3V3 / GND / TX / RX. SPI: 3V3 / GND /
SCK / MOSI / MISO / CS.

The I2C pull-ups are not here: they belong to the circuit that composes each
bus, the top-level design.
"""

from jitx.circuit import Circuit
from jitx.common import Power
from jitxlib.protocols.serial import I2C, SPI, UART

from ..components.connectors.xfcn_pz254v_headers import Pz254v1104p, Pz254v1106p
from ..constraints.rules import GroundTag, HandSolderReliefTag, PowerTag, SignalTag

PIN_3V3 = 0
PIN_GND = 1
"""Pin indexes, zero-based, on every header."""


class PeripheralHeaders(Circuit):
    """Two 1 x 4 I2C headers, a 1 x 4 UART header and a 1 x 6 SPI header."""

    power = Power()
    """3.3 V and ground to pin 1 and pin 2 of every header."""
    i2c = [I2C(), I2C()]
    """I2C0 on the first 1 x 4 header, I2C1 on the second."""
    spi = SPI(cs=True)
    """The 1 x 6 header."""
    uart = UART()
    """The third 1 x 4 header."""

    def __init__(self) -> None:
        self.i2c_hdr = [Pz254v1104p() for _ in range(2)]
        self.uart_hdr = Pz254v1104p()
        self.spi_hdr = Pz254v1106p()

        headers = [*self.i2c_hdr, self.uart_hdr, self.spi_hdr]
        self.V3V3 = sum((hdr.p[PIN_3V3] for hdr in headers), start=self.power.Vp)
        self.GND = sum((hdr.p[PIN_GND] for hdr in headers), start=self.power.Vn)

        self.I2C_SDA = [bus.sda + hdr.p[2] for bus, hdr in zip(self.i2c, self.i2c_hdr, strict=True)]
        self.I2C_SCL = [bus.scl + hdr.p[3] for bus, hdr in zip(self.i2c, self.i2c_hdr, strict=True)]

        assert self.uart.tx and self.uart.rx
        self.UART_TX = self.uart.tx + self.uart_hdr.p[2]
        self.UART_RX = self.uart.rx + self.uart_hdr.p[3]

        assert self.spi.sck and self.spi.copi and self.spi.cipo and self.spi.cs
        self.SPI_SCK = self.spi.sck + self.spi_hdr.p[2]
        self.SPI_MOSI = self.spi.copi + self.spi_hdr.p[3]
        self.SPI_MISO = self.spi.cipo + self.spi_hdr.p[4]
        self.SPI_CS = self.spi.cs + self.spi_hdr.p[5]

        # The headers are the one part of the board soldered by hand.
        HandSolderReliefTag().assign(*headers)
        GroundTag().assign(self.GND)
        PowerTag().assign(self.V3V3)
        SignalTag().assign(
            *self.I2C_SDA,
            *self.I2C_SCL,
            self.UART_TX,
            self.UART_RX,
            self.SPI_SCK,
            self.SPI_MOSI,
            self.SPI_MISO,
            self.SPI_CS,
        )


Device: type[PeripheralHeaders] = PeripheralHeaders

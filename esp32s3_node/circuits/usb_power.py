"""USB-C device port: the receptacle, its CC pull-downs, the input protection and
the 3.3 V regulator.

Sources:

- CC pull-downs: Microchip AN1953, "Introduction to USB Type-C", DS00001953A,
  2015, sections 1.3.1, 3.2 and Table 7: a device (UFP) pulls CC1 and CC2 down
  with 5.1 kOhm each, never shared, and the A6/A7 and B6/B7 data contacts are
  shorted on the board for reversible insertion.
- Regulator and its capacitors: Diodes Incorporated, "AP2112", DS39724 Rev. 4-1
  (``docs/AP2112_DS39724.pdf``), "Typical Applications Circuit" and Note 4
  (X7R or X5R dielectric); EN tied to VIN.
- Fuse: RUILON SMD0805P075TF (``datasheets/sourcing/SMD0805P075TF-lcsc.txt``).
"""

from jitx.circuit import Circuit
from jitx.common import Power
from jitx.net import Net, Port, ShortTrace
from jitx.units import V, kohm, uF
from jitxlib.parts import AtLeast, AtMost, Capacitor, OneOf, Resistor
from jitxlib.protocols.usb import USB2

from ..components.connectors.hro_type_c_31_m_12 import TypeC31M12
from ..components.power.diodes_ap2112k_3_3 import Ap2112k33
from ..components.protection.ruilon_smd0805p075tf import Smd0805p075tf
from ..constraints.rules import GroundTag, PowerTag

CC_PULLDOWN = 5.1 * kohm
"""AN1953 Table 7: Rd = 5.1 kOhm to GND on each CC pin of a device."""

CC_PULLDOWN_TOLERANCE = 0.01
"""The 1 % grade, well inside AN1953 Table 7's +-10 % window."""

REGULATOR_CAPACITANCE = (10 * uF, 10 * uF, 22 * uF)
"""Input, then the two output capacitors (AP2112 typical application)."""

CAP_RATING = AtLeast(10 * V)
"""10 V parts: twice the 5 V bus, and derated for DC bias on the 3.3 V rail."""

CAP_DIELECTRIC = OneOf(("X7R", "X5R"))
"""AP2112 Note 4: X7R or X5R only."""


class UsbPowerPort(Circuit):
    """USB-C device port with ESD-ready VBUS and a 3.3 V, 600 mA regulator."""

    power = Power()
    """Regulated 3.3 V, and ground."""
    usb = USB2()
    """USB 2.0 data: both the A-row and the B-row contacts of each line."""
    vbus = Port()
    """VBUS at the connector, before the fuse, for the ESD array."""

    def __init__(self) -> None:
        self.conn = TypeC31M12()
        conn = self.conn

        self.GND = Net([self.power.Vn, *conn.GND, conn.SHIELD], name="GND")

        # A device on a USB-C host: 5.1 kOhm from each CC line to ground.
        self.cc_rd = [
            Resistor(resistance=CC_PULLDOWN, tolerance=AtMost(CC_PULLDOWN_TOLERANCE))
            for _ in range(2)
        ]
        self.CC1 = conn.CC1 + self.cc_rd[0].p1
        self.CC2 = conn.CC2 + self.cc_rd[1].p1
        self.GND += Net([rd.p2 for rd in self.cc_rd])

        # SBU has no function on a USB 2.0-only device.
        conn.SBU1.no_connect()
        conn.SBU2.no_connect()

        # Both contact sets of each line on one net, for either way round,
        # behind the transport pair.
        self.DP = self.usb.data.p + conn.D0.p + conn.D1.p
        self.DM = self.usb.data.n + conn.D0.n + conn.D1.n

        # VBUS in, through the resettable fuse, to the regulator.
        self.fuse = Smd0805p075tf()
        self.VBUS = Net([*conn.VBUS, self.vbus, self.fuse.p[0]])

        self.reg = Ap2112k33()
        reg = self.reg
        reg.NC.no_connect()
        self.c_reg = [
            Capacitor(
                capacitance=value,
                rated_voltage_dc=CAP_RATING,
                temperature_coefficient_code=CAP_DIELECTRIC,
            )
            for value in REGULATOR_CAPACITANCE
        ]
        (c_in, *c_out) = self.c_reg
        self.VIN = Net([self.fuse.p[1], reg.VIN, reg.EN])
        self.c_reg_st = [
            ShortTrace(c_in.p1, reg.VIN),
            *[ShortTrace(cap.p1, reg.VOUT) for cap in c_out],
        ]
        self.V3V3 = self.power.Vp + reg.VOUT
        self.GND += Net([reg.GND, *(cap.p2 for cap in self.c_reg)])

        GroundTag().assign(self.GND)
        PowerTag().assign(self.VBUS, self.VIN, self.V3V3)


Device: type[UsbPowerPort] = UsbPowerPort

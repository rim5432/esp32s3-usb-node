"""USBLC6-2SC6 as a provider of one protected USB pair.

What is free, and what the datasheet lets be free:

- Which channel carries D+ and which carries D-. STMicroelectronics, "USBLC6-2"
  (Doc ID 11265 Rev 5, ``docs/usblc6-2.pdf``), front page and "How to ensure a
  good ESD protection": I/O1 and I/O2 are two identical lines, each entering
  the package at one pin and leaving at the pin opposite it, with the protected
  trace running straight under the package between them. Neither line is
  assigned a polarity, so either can carry either USB line.

For USB 2.0 "P" is D+ and "N" is D-: polarity is fixed end to end, so what
swaps is which ESD channel carries each line, never a P/N swap of the bus.

Each line's two pins are one net, joined by board copper: the trace under the
package is the signal path, so the part needs no pin model and a route that
fails to join the two lands shows up as an open line.

The layout decides which: with the array turned as it is, I/O2 is the north
row on both sides of the package, the row that keeps D+ on the north line of
the pair from the module's pin 14 to the receptacle's contact B6, so the two
lines never have to cross (``designs/node.py``: ``ESD_ROTATION``). The choice
is the layout's, so the circuit offers that one only.
"""

from jitx.circuit import Circuit
from jitx.net import DiffPair, Port, ShortTrace, provide
from jitx.units import V, nF
from jitxlib.parts import AtLeast, Capacitor, OneOf

from ..components.protection.st_usblc6_2sc6 import UsbLc62Sc6
from ..constraints.rules import GroundTag, PowerTag

VBUS_CAPACITANCE = 100 * nF
"""Decoupling at the ESD array's VBUS pin."""

VBUS_CAP_RATING = AtLeast(10 * V)
"""10 V part on the 5 V bus: twice the working voltage."""

CAP_DIELECTRIC = OneOf(("X7R", "X5R"))
"""Stable dielectrics only."""


class ProtectedPair(Circuit):
    """One USBLC6-2SC6 offering one protected USB pair on either channel."""

    gnd = Port()
    """Ground, for the GND pin (pin 2) and the VBUS decoupling."""
    vbus = Port()
    """VBUS at the connector, for the array's VBUS pin (pin 5)."""

    def __init__(self) -> None:
        self.esd = UsbLc62Sc6()
        esd = self.esd

        self.gnd_net = self.gnd + esd.GND

        # The VBUS clamp and its local decoupling.
        self.c_vbus = Capacitor(
            capacitance=VBUS_CAPACITANCE,
            rated_voltage_dc=VBUS_CAP_RATING,
            temperature_coefficient_code=CAP_DIELECTRIC,
        )
        self.c_vbus_st = ShortTrace(self.c_vbus.p1, esd.VBUS)
        self.vbus_net = self.vbus + esd.VBUS
        self.gnd_net += self.c_vbus.p2

        # Each line is one net: the trace runs under the package between the
        # line's two pins.
        self.IO1 = esd.IO1[0] + esd.IO1[1]
        self.IO2 = esd.IO2[0] + esd.IO2[1]

        GroundTag().assign(self.gnd_net)
        PowerTag().assign(self.vbus_net)

    @provide.one_of(DiffPair)
    def pair(self, dp: DiffPair) -> list[dict[Port, Port]]:
        """I/O2 on D+ and I/O1 on D-: the order the pair is routed in."""
        esd = self.esd
        return [{dp.p: esd.IO2[0], dp.n: esd.IO1[0]}]


Device: type[ProtectedPair] = ProtectedPair

"""Two user LEDs and the 3.3 V power LED.

Each user LED hangs off one GPIO through a 1 kOhm series resistor, anode to
the resistor and cathode to ground, so the LED lights while its pin drives
high and stays dark while the pin is low or floating at reset.

- KT-0603R (C2286): forward voltage 1.8 to 2.4 V, 20 mA maximum. At 3.3 V
  through 1 kOhm it carries (3.3 - 2.1) / 1 kOhm = 1.2 mA typical.
- KT-0805G (C2297): forward voltage 2.6 to 3.1 V, 5 mA maximum. The power LED
  takes 220 Ohm, so it carries (3.3 - 2.85) / 220 = 2 mA typical and at worst
  (3.3 - 2.6) / 220 = 3.2 mA, inside the 5 mA rating.
"""

from jitx.circuit import Circuit
from jitx.common import Power
from jitx.net import Net, Port
from jitx.units import kohm, ohm
from jitxlib.parts import AtMost, Resistor

from ..components.leds.kento_kt_0603r import Kt0603r
from ..components.leds.kento_kt_0805g import Kt0805g
from ..constraints.rules import GroundTag, PowerTag, SignalTag

USER_LED_RESISTOR = 1 * kohm
"""Series resistor for each user LED."""

POWER_LED_RESISTOR = 220 * ohm
"""Series resistor for the 3.3 V power LED."""

RESISTOR_TOLERANCE = 0.01
"""The 1 % grade."""


class Indicators(Circuit):
    """LED1 and LED2 on GPIOs, and PWR on the 3.3 V rail."""

    power = Power()
    """3.3 V for the power LED, and ground for all three."""
    user = [Port() for _ in range(2)]
    """The GPIO-side end of each user LED's resistor."""

    def __init__(self) -> None:
        self.led_user = [Kt0603r() for _ in range(2)]
        self.r_user = [
            Resistor(resistance=USER_LED_RESISTOR, tolerance=AtMost(RESISTOR_TOLERANCE))
            for _ in range(2)
        ]
        self.USER_IN = [drive + res.p1 for drive, res in zip(self.user, self.r_user, strict=True)]
        self.USER_A = [res.p2 + led.A for res, led in zip(self.r_user, self.led_user, strict=True)]

        self.led_pwr = Kt0805g()
        self.r_pwr = Resistor(resistance=POWER_LED_RESISTOR, tolerance=AtMost(RESISTOR_TOLERANCE))
        self.PWR_IN = self.power.Vp + self.r_pwr.p1
        self.PWR_A = self.r_pwr.p2 + self.led_pwr.A

        self.GND = Net(
            [self.power.Vn, *(led.K for led in self.led_user), self.led_pwr.K],
            name="GND",
        )

        GroundTag().assign(self.GND)
        PowerTag().assign(self.PWR_IN)
        SignalTag().assign(*self.USER_IN)


Device: type[Indicators] = Indicators

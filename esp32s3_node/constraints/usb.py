"""USB 2.0 high-speed pair limits for this board.

Sources:

- Skew and impedance: Espressif Systems, "ESP32-S3 Hardware Design Guidelines"
  (``docs/esp32-s3_hardware_design_guidelines_en.pdf``), section "USB": route
  the pair in parallel at equal lengths, 90 ohm differential with a +-10 %
  tolerance, over a continuous ground layer, with as few vias as possible. The
  10 ps intra-pair skew budget is the design requirement this board is built to.
- Insertion loss: ``jitxlib.protocols.usb.USBStandard.loss`` (12 dB), the
  generic figure jitxlib-standard carries for USB 2.0; a 45 mm path on FR4 at
  the 240 MHz Nyquist frequency of high-speed USB loses well under 2 dB.
"""

from jitx.toleranced import Toleranced

USB_HS_SKEW = Toleranced(0, 10e-12)
"""Intra-pair skew window: 0 +- 10 ps."""

USB_HS_LOSS_DB = 12.0
"""Insertion-loss ceiling per leg, in dB."""

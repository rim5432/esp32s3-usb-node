"""Floorplan of the node: where every part stands, in board millimetres.

Read by the session scripts (``jitx design exec``); pure data, no jitx imports.
Coordinates are board-absolute: the board is centred on the origin, x to the
right toward the USB-C receptacle, y up.

Blocks:

- Module: the antenna overhangs the left edge. Decoupling, the EN RC network
  and the RST key hang below the module's pin 1-14 row; BOOT sits east of the
  module's top corner, next to IO0.
- USB-C: the right edge, its mating face 1.01 mm past it. The ESD array in
  line with the data contacts, 2 mm from them; its VBUS capacitor behind it;
  one CC pull-down on each side of the array, so each CC trace is a short run
  to the contact on its own side; fuse, regulator and its capacitors north of
  the receptacle; the power LED south of it.
- Headers: UART, I2C0 and I2C1 along the top edge, SPI along the bottom edge,
  each with its pull-ups beside it. The USB pair crosses the board below the
  module's pin row, so nothing from that row has to cross it. The four header
  rows are the design's ``HEADER_POSITIONS`` (``designs/node.py``): the board
  prints the pin names from that table, and ``scripts/audit_board.py`` fails
  if a header is not placed where it says.

A table of positions is also a table of what the audit will believe, so it
proves nothing about a part: ``scripts/gerber/check_packet.py`` reads the
exported packet for what the fab will make of it.
"""

USB_ORIGIN = (23.416, 0.0)
"""Receptacle origin: the drawing's PCB edge (connector-frame y = -4.084,
``PCB_EDGE_Y`` in the component module) on the board's right edge, x = 27.5.
At rotation 90 the footprint's -y points east, so the mating face (y = -5.094)
is 1.01 mm past the edge and the solder lands 6.56 mm inside it."""

MODULE_ORIGIN_X = -17.415
"""Module origin: antenna area 0.3 mm past the left edge (x = -27.5)."""

HEADER_Y = 15.6
"""Header pin row, from the board centre; the pins sit 1.05 mm inside the edge."""

# key: dotted path from the design's circuit -> (x, y, rotation in degrees).
PLACEMENTS: dict[str, tuple[float, float, float]] = {
    # Module and its support.
    "mcu.module": (MODULE_ORIGIN_X, 0.0, 90),
    "mcu.c_vcc.0": (-24.75, -11.0, 0),
    "mcu.c_vcc.1": (-26.65, -11.0, 0),
    "mcu.c_en": (-22.95, -11.0, 0),
    "mcu.r_en": (-21.25, -11.0, 0),
    "mcu.rst_sw": (-17.0, -14.6, 0),
    "mcu.boot_sw": (-4.0, 6.6, 0),
    # USB-C, ESD and power. The array is turned so that D+ (its I/O2) is
    # the north row on both sides of it: the pair keeps D+ on the north line
    # from the module to contacts B6/B7 and never crosses. Each CC pull-down
    # sits on the side of its own contact: CC1 is A5, south of the data
    # contacts; CC2 is B5, north.
    "usb.conn": (USB_ORIGIN[0], USB_ORIGIN[1], 90),
    "esd.esd": (16.6, 0.0, 90),
    "esd.c_vbus": (17.0, 2.9, -90),
    "usb.cc_rd.0": (18.6, -6.2, 0),
    "usb.cc_rd.1": (18.6, 6.2, 180),
    # The fuse 0.5 mm west of the array's line, so its outline clears the
    # regulator's lands; the input capacitor beside the I2C1 header's last
    # pin name, not under it. The output capacitor's lower land 0.37 mm
    # above the regulator's top pin's mask opening: at 10.3 it was 0.074 mm
    # from it, a mask dam under JLCPCB's 0.10 mm.
    "usb.fuse": (17.7, 9.0, 0),
    "usb.reg": (22.2, 7.6, -90),
    "usb.c_reg.0": (20.9, 11.65, 180),
    "usb.c_reg.1": (24.35, 10.6, 180),
    "usb.c_reg.2": (26.3, 8.3, 180),
    # Headers.
    "headers.uart_hdr": (-12.0, HEADER_Y, 0),
    "headers.i2c_hdr.0": (1.8, HEADER_Y, 0),
    "headers.i2c_hdr.1": (14.4, HEADER_Y, 0),
    "headers.spi_hdr": (-5.5, -HEADER_Y, 0),
    "i2c_pullups.0.0": (-5.1, 15.6, 180),
    # On the I2C0 SCL trace's line (y = 13.06), west of the pin names: under
    # the header it printed through them.
    "i2c_pullups.0.1": (-3.75, 12.0, 0),
    "i2c_pullups.1.0": (8.0, 13.2, 180),
    "i2c_pullups.1.1": (8.0, 10.0, 0),
    # LEDs. The user LEDs' outlines run 0.45 mm past their west land, and the
    # module's pad row ends at x = -7.77: their resistors stand between the
    # two, 0.35 mm from the row (at -6.4 it was 0.15 mm, under the 0.2 rule)
    # and their east land's opening 0.26 mm from the outline (at -5.6 the
    # outline printed over that land). The power LED's outline runs 1.27 mm
    # past its lands on each side: 1.6 mm from the right edge, and 2.8 mm
    # from its resistor.
    "leds.r_user.0": (-6.2, 1.2, 90),
    "leds.led_user.0": (-3.0, 1.2, 180),
    "leds.r_user.1": (-6.2, -0.6, 90),
    "leds.led_user.1": (-3.0, -0.6, 180),
    "leds.r_pwr": (23.1, -6.3, 90),
    "leds.led_pwr": (25.9, -7.8, 90),
}

OVERHANG = {
    "mcu.module": "antenna past the left board edge",
    "usb.conn": "mating face 1.01 mm past the right board edge",
}
"""Parts meant to leave the board, by key."""

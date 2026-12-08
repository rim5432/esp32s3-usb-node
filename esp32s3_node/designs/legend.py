"""The names of the parts, printed on the board.

The catalogue land patterns carry no designator, so the board prints them
itself. Most are ordinary text (``TEXT_LABELS``). Where the top has no room
for it the name is drawn with a one-millimetre stroke alphabet, ``GLYPHS``
(``SMALL_LABELS``): the exporter strokes text at a tenth of its height, so
text smaller than 1.5 mm would fall under JLCPCB's 0.15 mm line, while a
polyline carries its own width. Four parts are named on the bottom
(``SMALL_LABELS_BOTTOM``).

Positions are board millimetres, the centre of the name. ``scripts/audit_board.py``
matches the placed parts with these tables (``gates.designators``), and the
``refdes`` check of ``scripts/gerber/check_packet.py`` reads them against an
exported packet.
"""

from __future__ import annotations

TEXT_SIZE = 1.5
"""Height of the text names, ``designs/node.py``'s ``PIN_LABEL_SIZE``."""

TEXT_WIDTH = 0.65
TEXT_PITCH = 0.9
"""What the exporter draws for text of that size (read off a packet): a
glyph with its stroke is ``TEXT_WIDTH`` wide, the pen advances
``TEXT_PITCH``, and the ink is the size plus one stroke (a tenth of it)
tall."""

# name, x, y: the centre of the name, on the top side
TEXT_LABELS = (
    ("C1", 21.0, 14.9),
    ("C2", 26.3, 11.3),
    ("C4", 16.67, 4.73),
    ("D1", -1.35, 3.25),
    ("D2", -2.95, -2.55),
    ("D3", 23.73, -9.55),
    ("F1", 14.5, 8.3),
    ("J1", -18.1, 15.6),
    ("J2", 1.8, 10.0),
    ("J3", 12.6, 10.0),
    ("J5", 3.25, -15.6),
    ("R10", -19.03, -10.73),
    ("R2", 8.03, 15.87),
    ("R3", -5.52, 11.7),
    ("R4", 6.23, 10.07),
    ("R5", 16.82, 6.68),
    ("R6", -6.73, 3.03),
    ("R7", -6.13, -2.57),
    ("R8", 16.82, -6.13),
    ("R9", 21.77, -8.28),
    ("SW1", 0.3, 6.7),
    ("SW2", -16.3, -10.7),
    ("U1", 22.63, 10.15),
    ("U2", -18.0, 10.7),
    ("U3", 13.84, -0.01),
)
"""Each on a free line of silkscreen beside its part, clear of every mask
opening by JLCPCB's 0.15 mm, of the pin names and outlines already there,
and of every other part's outline. A header's name sits level with it,
outside it: between the header's pin names it would read as one more pin
name, and under them is where J2's and J3's are, past the names."""

SMALL_HEIGHT = 1.0
SMALL_WIDTH = 0.5
SMALL_PITCH = 0.6
SMALL_STROKE = 0.15
"""The stroke alphabet's cell, in mm: glyph height (JLCPCB's legend minimum),
glyph width, pen advance and line width (JLCPCB's minimum)."""

GLYPHS = {
    "C": (((0.5, 1.0), (0.0, 1.0), (0.0, 0.0), (0.5, 0.0)),),
    "J": (((0.5, 1.0), (0.5, 0.15), (0.35, 0.0), (0.15, 0.0), (0.0, 0.15)),),
    "R": (
        ((0.0, 0.0), (0.0, 1.0), (0.5, 1.0), (0.5, 0.55), (0.0, 0.55)),
        ((0.22, 0.55), (0.5, 0.0)),
    ),
    "1": (((0.1, 0.78), (0.3, 1.0), (0.3, 0.0)),),
    "3": (((0.05, 1.0), (0.5, 1.0), (0.5, 0.0), (0.05, 0.0)), ((0.15, 0.5), (0.5, 0.5))),
    "4": (((0.38, 0.0), (0.38, 1.0), (0.0, 0.3), (0.5, 0.3)),),
    "5": (((0.5, 1.0), (0.0, 1.0), (0.0, 0.5), (0.5, 0.5), (0.5, 0.0), (0.0, 0.0)),),
    "6": (((0.5, 1.0), (0.0, 1.0), (0.0, 0.0), (0.5, 0.0), (0.5, 0.5), (0.0, 0.5)),),
    "7": (((0.0, 1.0), (0.5, 1.0), (0.22, 0.0)),),
}
"""Polylines in the cell, x from 0 to the width and y from 0 to the height,
drawn with ``SMALL_STROKE``. Only the letters and digits the small names
use."""

# name, x, y: the centre of the name
SMALL_LABELS = (
    ("C3", 26.3, 5.75),
    ("R1", -5.2, 13.4),
)
"""C3: a strip of silkscreen 1.2 mm tall, under the capacitor and over the
receptacle's shell slot. R1: the 0.6 mm between its lower land and the
pull-up R3's, where a text name would sit over R3's land."""

SMALL_LABELS_BOTTOM = (
    ("C5", -26.65, -10.3),
    ("C6", -24.75, -10.3),
    ("C7", -22.95, -10.3),
    ("J4", 23.8, 0.0),
)
"""On the bottom, each under its part and mirrored about the vertical, as
bottom-side legend is. (``Text`` is not used there: the exporter writes it
on the bottom as on the top, unmirrored.) C5, C6 and C7 sit in a row between
the module's lands and a mounting hole, 1.7 mm apart: on top there is no
silkscreen at all beside them. The receptacle's four sides on top are the
pair's vias, two pull-downs, the regulator, a resistor and the power LED,
each within 1.2 mm, and the board edge."""


def text_extents(name: str) -> tuple[float, float]:
    """Width and height of the ink of a text ``name``, stroke included."""
    return TEXT_WIDTH + TEXT_PITCH * (len(name) - 1), TEXT_SIZE * 1.1


def small_extents(name: str) -> tuple[float, float]:
    """Width and height of the ink of a small ``name``, stroke included."""
    return SMALL_WIDTH + SMALL_PITCH * (len(name) - 1) + SMALL_STROKE, SMALL_HEIGHT + SMALL_STROKE


def small_strokes(
    name: str, x: float, y: float, mirror: bool = False
) -> list[list[tuple[float, float]]]:
    """The polylines that draw ``name`` centred at x, y, in board mm, to be
    drawn ``SMALL_STROKE`` wide.

    ``mirror`` flips them about the vertical line through the name, as
    bottom-side legend is, so the name reads right from that side.
    """
    width, height = small_extents(name)
    left, bottom = x - width / 2 + SMALL_STROKE / 2, y - height / 2 + SMALL_STROKE / 2
    out = []
    for index, char in enumerate(name):
        for polyline in GLYPHS[char]:
            points = [(left + index * SMALL_PITCH + px, bottom + py) for px, py in polyline]
            out.append([(2 * x - px, py) for px, py in points] if mirror else points)
    return out

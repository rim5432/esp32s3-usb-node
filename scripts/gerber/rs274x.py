"""Read the Gerber (RS-274X) and Excellon files of an exported packet as geometry.

Not a CAM tool: it reads what ``jitxlib-gerber`` writes, which is linear and
circular draws (``D01``), flashes (``D03``), regions (``G36``/``G37``), the
standard ``C``, ``R``, ``O`` and ``P`` apertures and macros made of the
circle and outline primitives. Every object keeps its Gerber X2 attributes
(``C`` the component, ``N`` the net, ``P`` the pin), its polarity and, for a
stroke, its width.

    image = Gerber(path).objects     # every graphical object, in file order
    paint = Gerber(path).paint()     # dark less clear, one geometry

A drill file gives ``Hole`` objects: round ones, and slots with their end.

``python -I rs274x.py <file> [-v]`` prints what a file holds.
"""

from __future__ import annotations

import math
import re
import sys
from dataclasses import dataclass, field

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

ARC_STEP = math.radians(4.0)
"""Angle between the chords of an arc."""

_BLOCK = re.compile(r"[GXYIJD]([+-]?\d+)")
"""A coordinate, code or offset field of a function word."""

_ARITHMETIC = re.compile(r"^[\d.\s+\-*/()]+$")


def _blocks(text: str):
    """The file as ``("ext", fields)`` and ``("word", text)`` blocks."""
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c == "%":
            j = text.index("%", i + 1)
            yield "ext", [f.strip() for f in text[i + 1 : j].split("*") if f.strip()]
            i = j + 1
        elif c == "*":
            i += 1
        else:
            j = text.index("*", i)
            yield "word", text[i:j].strip()
            i = j + 1


@dataclass
class Macro:
    """An ``%AM`` macro: primitives evaluated with each flash's parameters."""

    name: str
    primitives: list[str]

    @staticmethod
    def _value(expression: str, params: list[float]) -> float:
        text = re.sub(r"\$(\d+)", lambda m: repr(params[int(m.group(1)) - 1]), expression)
        text = re.sub(r"(?<=[\d.)])\s*x\s*(?=[(\d.])", "*", text, flags=re.IGNORECASE)
        if not _ARITHMETIC.match(text):
            raise ValueError(f"macro expression {expression!r} is not arithmetic")
        return float(eval(text, {"__builtins__": {}}, {}))

    def at(self, x: float, y: float, params: list[float]):
        dark, clear = [], []
        for primitive in self.primitives:
            fields = primitive.split(",")
            words = fields[0].split()
            code = words[0] if words else ""
            if code == "0":
                continue  # a comment
            values = [self._value(f, params) for f in fields[1:]]
            on = dark if values[0] >= 1 else clear
            if code == "1":
                on.append(Point(x + values[2], y + values[3]).buffer(values[1] / 2, quad_segs=24))
            elif code == "4":
                count = int(values[1])
                points = [(x + values[2 + 2 * k], y + values[3 + 2 * k]) for k in range(count + 1)]
                on.append(Polygon(points).buffer(0))
            elif code == "5":
                count = int(values[1])
                radius = values[4] / 2 * math.cos(math.pi / count)
                turn = math.radians(values[5]) if len(values) > 5 else 0.0
                points = [
                    (
                        x + values[2] + radius * math.cos(turn + 2 * math.pi * k / count),
                        y + values[3] + radius * math.sin(turn + 2 * math.pi * k / count),
                    )
                    for k in range(count)
                ]
                on.append(Polygon(points))
            else:
                raise NotImplementedError(f"macro primitive {code} is not read")
        shape = unary_union(dark)
        return shape.difference(unary_union(clear)) if clear else shape


@dataclass
class Aperture:
    """One ``%ADD`` definition: a standard template, or a macro."""

    template: str
    params: list[float]
    macro: Macro | None = None
    attrs: dict[str, str] = field(default_factory=dict)

    def at(self, x: float, y: float):
        """The aperture's shape flashed at a point."""
        t, p = self.template, self.params
        if t == "C":
            return Point(x, y).buffer(p[0] / 2, quad_segs=24) if p[0] > 0 else Point(x, y)
        if t == "R":
            return box(x - p[0] / 2, y - p[1] / 2, x + p[0] / 2, y + p[1] / 2)
        if t == "O":
            w, h = p[0], p[1]
            if w >= h:
                line = LineString([(x - (w - h) / 2, y), (x + (w - h) / 2, y)])
                return line.buffer(h / 2, quad_segs=24)
            line = LineString([(x, y - (h - w) / 2), (x, y + (h - w) / 2)])
            return line.buffer(w / 2, quad_segs=24)
        if t == "P":
            sides = max(3, round(360.0 / p[1]))
            radius = p[0] / 2 * math.cos(math.pi / sides)
            turn = math.radians(p[2]) if len(p) > 2 else 0.0
            points = [
                (
                    x + radius * math.cos(turn + 2 * math.pi * k / sides),
                    y + radius * math.sin(turn + 2 * math.pi * k / sides),
                )
                for k in range(sides)
            ]
            return Polygon(points)
        if self.macro is not None:
            return self.macro.at(x, y, p)
        raise ValueError(f"aperture template {t!r} is not read")


def _arc(start, end, centre, clockwise: bool) -> list[tuple[float, float]]:
    """The chords of a circular arc from ``start`` to ``end`` about ``centre``."""
    radius = math.hypot(start[0] - centre[0], start[1] - centre[1])
    a0 = math.atan2(start[1] - centre[1], start[0] - centre[0])
    a1 = math.atan2(end[1] - centre[1], end[0] - centre[0])
    sweep = (a0 - a1) % (2 * math.pi) if clockwise else (a1 - a0) % (2 * math.pi)
    if sweep < 1e-9:
        sweep = 2 * math.pi
    steps = max(2, math.ceil(sweep / ARC_STEP))
    direction = -1.0 if clockwise else 1.0
    return [
        (
            centre[0] + radius * math.cos(a0 + direction * sweep * k / steps),
            centre[1] + radius * math.sin(a0 + direction * sweep * k / steps),
        )
        for k in range(steps + 1)
    ]


@dataclass
class Object:
    """One graphical object: its geometry and what the file says about it."""

    geom: object
    kind: str
    """``flash``, ``draw`` or ``region``."""
    polarity: str
    """``D`` dark or ``C`` clear."""
    aperture: Aperture | None
    attrs: dict[str, str]
    path: object | None = None
    """The centre line of a stroke."""

    @property
    def width(self) -> float | None:
        """Stroke width of a draw, mm."""
        return (
            self.aperture.params[0] if self.kind == "draw" and self.aperture is not None else None
        )

    @property
    def component(self) -> str | None:
        return self.attrs.get("C")

    @property
    def net(self) -> str | None:
        return self.attrs.get("N") or None

    def __str__(self) -> str:
        x0, y0, x1, y1 = self.geom.bounds
        return (
            f"{self.kind} {self.polarity} {self.component or '-'} {self.net or '-'}"
            f" x[{x0:.3f}, {x1:.3f}] y[{y0:.3f}, {y1:.3f}] area {self.geom.area:.4f}"
        )


class Gerber:
    """A Gerber file read into geometry."""

    def __init__(self, path: str):
        self.path = path
        self.format = (6, 6)
        self.apertures: dict[int, Aperture] = {}
        self.objects: list[Object] = []
        self.units = "MM"
        self._read(open(path, encoding="utf-8").read())

    def _read(self, text: str) -> None:
        scale = 1e-6
        macros: dict[str, Macro] = {}
        aperture = None
        aperture_attrs: dict[str, str] = {}
        attrs: dict[str, str] = {}
        mode = "linear"
        point = (0.0, 0.0)
        polarity = "D"
        in_region = False
        contours: list[list[tuple[float, float]]] = []
        contour: list[tuple[float, float]] = []

        for kind, block in _blocks(text):
            if kind == "ext":
                if block[0].startswith("AM"):
                    name = block[0][2:]
                    macros[name] = Macro(name, block[1:])
                    continue
                for statement in block:
                    code, rest = statement[:2], statement[2:]
                    if code == "FS":
                        m = re.match(r"LAX(\d)(\d)Y(\d)(\d)", rest)
                        assert m, statement
                        self.format = (int(m.group(1)), int(m.group(2)))
                        scale = 0.1 ** self.format[1]
                    elif code == "MO":
                        self.units = rest
                        assert self.units == "MM", self.units
                    elif code == "AD":
                        m = re.match(r"D(\d+)([A-Z_][$\w]*)(?:,(.*))?$", rest)
                        assert m, statement
                        params = [] if not m.group(3) else [float(p) for p in m.group(3).split("X")]
                        template = m.group(2)
                        self.apertures[int(m.group(1))] = Aperture(
                            template, params, macros.get(template), dict(aperture_attrs)
                        )
                    elif code == "LP":
                        polarity = rest[:1]
                    elif code in ("TA", "TO"):
                        name, _, value = rest.lstrip(".").partition(",")
                        (aperture_attrs if code == "TA" else attrs)[name] = value
                    elif code == "TD":
                        if rest.strip("."):
                            (aperture_attrs if rest.strip(".") == "AperFunction" else attrs).pop(
                                rest.strip("."), None
                            )
                        else:
                            attrs.clear()
                    elif code == "SR":
                        raise NotImplementedError("step and repeat is not read")
                continue
            fields = {m.group(0)[0]: m.group(1) for m in _BLOCK.finditer(block)}
            if "G" in fields:
                g = int(fields["G"])
                if g == 1:
                    mode = "linear"
                elif g in (2, 3):
                    mode = "cw" if g == 2 else "ccw"
                elif g == 36:
                    in_region, contours, contour = True, [], []
                elif g == 37:
                    if len(contour) >= 3:
                        contours.append(contour)
                    shapes = [p.buffer(0) for p in (Polygon(c) for c in contours) if not p.is_empty]
                    if shapes:
                        whole = shapes[0]
                        for other in shapes[1:]:
                            whole = whole.symmetric_difference(other)
                        self.objects.append(Object(whole, "region", polarity, None, dict(attrs)))
                    in_region, contours, contour = False, [], []
                elif g not in (0, 4, 54, 70, 71, 74, 75, 90, 91):
                    raise ValueError(f"G{g} is not read")
            x = point[0] if "X" not in fields else int(fields["X"]) * scale
            y = point[1] if "Y" not in fields else int(fields["Y"]) * scale
            d = None if "D" not in fields else int(fields["D"])
            if d is None:
                continue
            if d >= 10:
                aperture = self.apertures[d]
            elif d == 2:
                if in_region:
                    if len(contour) >= 3:
                        contours.append(contour)
                    contour = [(x, y)]
                point = (x, y)
            elif d == 3:
                assert aperture is not None, "flash before an aperture was chosen"
                self.objects.append(
                    Object(aperture.at(x, y), "flash", polarity, aperture, dict(attrs))
                )
                point = (x, y)
            elif d == 1:
                assert aperture is not None, "draw before an aperture was chosen"
                if mode == "linear":
                    points = [point, (x, y)]
                else:
                    points = _arc(
                        point,
                        (x, y),
                        (
                            point[0] + int(fields.get("I", "0")) * scale,
                            point[1] + int(fields.get("J", "0")) * scale,
                        ),
                        mode == "cw",
                    )
                if in_region:
                    contour.extend(
                        points[1:]
                        if contour and math.dist(contour[-1], points[0]) < 1e-9
                        else points
                    )
                else:
                    self.objects.append(
                        Object(
                            LineString(points).buffer(aperture.params[0] / 2, quad_segs=24),
                            "draw",
                            polarity,
                            aperture,
                            dict(attrs),
                            LineString(points),
                        )
                    )
                point = (x, y)
            else:
                raise ValueError(f"D{d} is not read")

    def paint(self):
        """Dark less clear, as one geometry."""
        dark = [o.geom for o in self.objects if o.polarity == "D" and not o.geom.is_empty]
        clear = [o.geom for o in self.objects if o.polarity == "C" and not o.geom.is_empty]
        shape = unary_union(dark)
        return shape.difference(unary_union(clear)) if clear else shape

    def strokes(self) -> list[Object]:
        return [o for o in self.objects if o.kind == "draw"]

    def by_function(self, *names: str) -> list[Object]:
        """The objects drawn with an aperture whose function is one of ``names``."""
        return [
            o
            for o in self.objects
            if o.aperture is not None and o.aperture.attrs.get("AperFunction") in names
        ]


@dataclass
class Hole:
    """A drilled hole: round, or a slot from (x, y) to ``end``."""

    x: float
    y: float
    diameter: float
    tool: int
    end: tuple[float, float] | None = None
    plated: bool = True
    function: str = ""
    """The drill file's own name for the tool: ``ViaDrill``, ``ComponentDrill``
    or ``MechanicalDrill``."""

    @property
    def geom(self):
        if self.end is None:
            return Point(self.x, self.y).buffer(self.diameter / 2, quad_segs=24)
        return LineString([(self.x, self.y), self.end]).buffer(self.diameter / 2, quad_segs=24)

    @property
    def length(self) -> float:
        """End to end: the diameter for a round hole."""
        return (
            self.diameter
            if self.end is None
            else math.hypot(self.end[0] - self.x, self.end[1] - self.y) + self.diameter
        )

    @property
    def centre(self) -> tuple[float, float]:
        if self.end is None:
            return (self.x, self.y)
        return ((self.x + self.end[0]) / 2, (self.y + self.end[1]) / 2)

    def __str__(self) -> str:
        shape = (
            f"diameter {self.diameter:.2f}"
            if self.end is None
            else f"slot {self.length:.2f} x {self.diameter:.2f}"
        )
        plated = "" if self.plated else " (not plated)"
        return f"({self.centre[0]:.3f}, {self.centre[1]:.3f}) {shape} tool T{self.tool:02d}{plated}"


def read_drill(path: str, plated: bool = True) -> list[Hole]:
    """The holes of an Excellon file, as the exporter writes them: a bare
    coordinate is a round hole; ``G00`` moves the tool to where a slot starts,
    ``M15`` puts it down, the next ``G01`` is the slot's end and ``M16``
    lifts the tool."""
    tools: dict[int, float] = {}
    functions: dict[int, str] = {}
    holes: list[Hole] = []
    tool = None
    here = (0.0, 0.0)
    slot_start = None
    tool_down = False
    header = True
    function = ""
    for raw in open(path, encoding="utf-8"):
        line = raw.strip()
        if not line:
            continue
        if line.startswith(";"):
            # The tool table's attributes ride on comment lines.
            m = re.search(r"TA\.AperFunction,(\w+)", line)
            if m:
                function = m.group(1)
            continue
        if line == "%":
            header = False
            continue
        if header:
            m = re.match(r"T(\d+)C([\d.]+)", line)
            if m:
                tools[int(m.group(1))] = float(m.group(2))
                functions[int(m.group(1))] = function
            continue
        m = re.fullmatch(r"T(\d+)", line)
        if m:
            tool = int(m.group(1))
            continue
        m = re.fullmatch(r"(G0[01])?X(-?[\d.]+)Y(-?[\d.]+)", line)
        if m:
            here = (float(m.group(2)), float(m.group(3)))
            if m.group(1) == "G00":
                slot_start = here
            elif tool_down and slot_start is not None:
                holes.append(
                    Hole(
                        slot_start[0],
                        slot_start[1],
                        tools[tool],
                        tool,
                        here,
                        plated,
                        functions.get(tool, ""),
                    )
                )
                tool_down, slot_start = False, None
            elif tool is not None:
                holes.append(
                    Hole(here[0], here[1], tools[tool], tool, None, plated, functions.get(tool, ""))
                )
            continue
        if line == "M15":
            tool_down = True
        elif line == "M16":
            tool_down, slot_start = False, None
        elif line in ("M30", "M00"):
            break
    return holes


def main() -> None:
    path = sys.argv[1]
    if path.upper().endswith(".XLN"):
        plated = "NPTH" not in path.upper()
        holes = read_drill(path, plated)
        print(f"{len(holes)} holes ({'plated' if plated else 'not plated'})")
        for hole in holes:
            print(" ", hole)
        return
    image = Gerber(path)
    kinds: dict[str, int] = {}
    for o in image.objects:
        kinds[o.kind] = kinds.get(o.kind, 0) + 1
    print(
        f"{len(image.objects)} objects {kinds}, {len(image.apertures)} apertures,"
        f" format {image.format}, {image.units}"
    )
    print(" stroke widths:", sorted({round(o.width, 4) for o in image.strokes()}))
    print(" components:", sorted({o.component for o in image.objects if o.component}))
    if "-v" in sys.argv:
        for o in image.objects:
            print(" ", o)


if __name__ == "__main__":
    main()

"""ESP32-S3 USB-C multi-protocol node: the top-level design.

Board: 55 x 35 mm, R2.0 mm corners, four M2.5 mounting holes, on JLCPCB's
JLC04161H_1080 4-layer 1.6 mm controlled-impedance stackup.

Layer use: L1 parts and primary routing; L2 a solid ground plane; L3 the 3.3 V
plane; L4 secondary routing and ground pour.
"""

from jitx.board import Board
from jitx.circuit import Circuit
from jitx.common import GPIO
from jitx.copper import Pour
from jitx.design import Design
from jitx.feature import Cutout, KeepOut, Silkscreen
from jitx.landpattern import Pad
from jitx.layerindex import LayerSet, Side
from jitx.net import DiffPair, Net
from jitx.shapes.composites import Arc, ArcPolygon, Circle, rectangle
from jitx.shapes.primitive import Polyline, Text
from jitx.si import DiffPairConstraint, ReferencePlanes
from jitx.units import kohm
from jitxlib.jlcpcb import JLC04161H_1080
from jitxlib.landpatterns import SoldermaskRegistrationContext
from jitxlib.parts import (
    AtMost,
    CapacitorQuery,
    Minimize,
    Resistor,
    ResistorQuery,
)
from jitxlib.protocols.serial import I2C, SPI, UART
from jitxlib.symbols.net_symbols import GroundSymbol, PowerSymbol

from ..circuits.headers import PeripheralHeaders
from ..circuits.indicators import Indicators
from ..circuits.mcu import Esp32S3Wroom1
from ..circuits.usb_esd import ProtectedPair
from ..circuits.usb_power import UsbPowerPort
from ..components.connectors.hro_type_c_31_m_12 import PCB_EDGE_Y
from ..components.mcus.espressif_esp32_s3_wroom_1 import ANTENNA_BOUNDARY_Y
from ..constraints.rules import (
    GroundTag,
    PowerTag,
    SignalTag,
    StitchedPourTag,
    board_rules,
)
from ..constraints.usb import USB_HS_LOSS_DB, USB_HS_SKEW
from .legend import (
    SMALL_LABELS,
    SMALL_LABELS_BOTTOM,
    SMALL_STROKE,
    TEXT_LABELS,
    TEXT_SIZE,
    small_strokes,
)

BOARD_WIDTH = 55.0
BOARD_HEIGHT = 35.0
BOARD_CORNER_RADIUS = 2.0

MOUNT_HOLE_DIAMETER = 2.7
"""M2.5 screw: 2.7 mm is the medium-fit clearance hole."""

MOUNT_HOLE_POSITIONS = ((-24.0, -14.0), (-24.0, 14.0), (24.0, 14.0), (24.0, -14.0))
"""Centres 3.5 mm from both edges, each clear of the module and of the USB pair."""

MOUNT_HOLE_COPPER_RADIUS = 2.1
"""No copper within 2.1 mm of a mounting-hole centre: 0.75 mm of board around the
hole rim, inside an M2.5 screw head's footprint."""

ANTENNA_OVERHANG = 0.3
"""How far the antenna area starts beyond the board's left edge, so the antenna
is clear of the base board (Hardware Design Guidelines, "Module Placement":
antenna outside the base board, feed point at the edge). Set so the module's
pad row ends 0.44 mm inside the edge, past JLCPCB's 0.3 mm copper-to-edge
minimum."""

USB_ROTATION = 90
"""How the receptacle's frame is turned: its mating face (the footprint's -y)
points off the right edge, and the PCB edge sits where the drawing puts it in
the connector's frame (``PCB_EDGE_Y``), 1.01 mm behind the face."""

ESD_ROTATION = 90
"""The ESD array turned so that each channel runs straight under the package
and I/O2, the channel on D+, is the north row on both sides of it. The pair
is D+ on the north line end to end: at the module, pin 14 (D+) is the east of
the two USB lands; at the receptacle, contact B6 (D+) is north of B7 (D-).
Two lines cannot change places on one layer, so that is the only order the
pair can keep without one of them hooking round the other's land. The A-row
contacts lie the other way round (A6 south of A7) and join through jumpers
on L4 (``scripts/layout/stage3_stubs.py``)."""

ESD_ORIGIN = (16.6, 0.0)
"""The ESD array's origin, in line with the connector's data pads: 2.0 mm from
its connector-side lands to the lands of the contacts. The board's budget is
8 mm of trace between the two (the build brief's figure), and
``scripts/audit_board.py`` measures it on the routed traces, both rows."""

I2C_PULLUP = 4.7 * kohm
"""Pull-up on each I2C line, to 3.3 V."""

RESISTOR_TOLERANCE = 0.01
"""The 1 % grade."""

GND_PLANE_LAYER = 1
"""L2: the ground plane every signal on L1 is referenced to."""

V3V3_PLANE_LAYER = 2
"""L3: the 3.3 V plane."""

GND_POUR_LAYERS = (0, GND_PLANE_LAYER, -1)
"""Ground on L2 as the plane, and poured on L1 and L4 around the parts and
routes. The L1 pour carries the stitch grid: its sites are dropped wherever
L1 copper is in the way, so no stitch lands on a part or a route."""

HEADER_BAND = 1.4
"""Half-height of the band over a header's pin row: its pads reach 0.85 mm
from the row and the stitch via's pad 0.225 mm."""

VIA_FREE_CHANNELS: tuple[tuple[float, float, float, float], ...] = (
    (-22.0, 9.4, -9.3, 10.6),
    (-19.2, -10.6, -9.3, -9.4),
    (-11.2, -10.7, 14.2, -9.3),
    (19.3, -1.5, 20.3, 1.5),
    (-17.3, 15.6 - HEADER_BAND, 19.6, 15.6 + HEADER_BAND),
    (-13.3, -15.6 - HEADER_BAND, 2.3, -15.6 + HEADER_BAND),
    (19.5, 9.5, 20.5, 10.5),
    (20.3, -5.75, 27.5, -1.5),
    (20.3, 1.5, 27.5, 5.75),
)
"""Bands, as x0, y0, x1, y1, that no via may sit in. The first two lie beside
the module's top and bottom pad rows, where those pins fan out; the next is
the USB pair's run below that row; the next is the lattice site between the
ESD array's east lands and the receptacle's, where the pair merges; the next
two are the header pin rows; the next is the site the input capacitor's trace
crosses; the last two are the receptacle either side of its contact row,
whose four shell slots a stitch has to keep JLCPCB's 0.45 mm hole-to-hole
from (the stitch rule tests copper, not holes, and set one 0.22 mm from a
slot). The vias the B-row jumpers branch through stand in the gap between
those two, within 1.1 mm of the contact row, and the array's ground via west
of the third band. The stitch grid is an absolute 5 mm lattice, and a site in
any of these bands would put a via's antipad in a trace channel, a via on a
header pad or a via on a slot."""

HEADER_POSITIONS = (
    # name, centre x, pin row y, pin names from left to right
    ("UART", -12.0, 15.6, ("3V3", "GND", "TX", "RX")),
    ("I2C0", 1.8, 15.6, ("3V3", "GND", "SDA0", "SCL0")),
    ("I2C1", 14.4, 15.6, ("3V3", "GND", "SDA1", "SCL1")),
    ("SPI", -5.5, -15.6, ("3V3", "GND", "SCK", "MOSI", "MISO", "CS")),
)
"""The four headers in the board's frame: each one's centre and pin row, and
the name of every pin from left to right (pin 1 is the leftmost land). The
layout session places the headers from this table, the board prints the pin
names from it, and the design checks the footprints against it, so a header
moves in one place. The order is the headers circuit's: UART, I2C0, I2C1,
SPI. The I2C lines carry their bus number: at the text size the legend needs
(``PIN_LABEL_SIZE``) a header title fits nowhere beside them."""

HEADER_PITCH = 2.54
"""Pin pitch of the PZ254V headers, from their catalogue footprints."""

PIN_LABEL_SIZE = TEXT_SIZE
"""Text size of everything the board prints (``legend.TEXT_SIZE``). JLCPCB's
legend minimums are a 1.0 mm text height and a 0.15 mm line width, and the
Gerber exporter strokes text at a tenth of its size, so 1.5 mm is the smallest
text that meets the width (0.7 mm text came out in 0.07 mm strokes). A pin
name is then up to 3.3 mm wide, more than the 2.54 mm pin pitch, which is why
the names sit on two rows."""

LABEL_ROWS: tuple[float, float] = (1.9, 3.65)
"""How far inside the board from its pin row the near and the far row of pin
names sit, each centred on that line. A row is PIN_LABEL_SIZE tall and the
rows are 0.25 mm apart; the near row ends 0.25 mm below the header's mask
openings (pads to 0.855 mm from the row), clear of JLCPCB's 0.15 mm."""

LABEL_SHIFTS = {("I2C0", 0): 0.45, ("I2C0", 3): -0.25}
"""Pin names moved along their row, in mm, by header and pin index: I2C0's 3V3
name would otherwise print over the SCL pull-up beside the header, and its
SCL0 name ended 0.14 mm from the I2C1 pull-ups (the legend keeps 0.15 mm
from a mask opening)."""

KEY_LABELS = (("BOOT", -4.0, 2.98), ("RST", -17.0, -12.9))
"""The two keys, named beside their outlines: BOOT in the 1.9 mm between the
key's and LED1's outlines, RST over its key, 0.2 mm clear of both."""

POUR_KEEPOUTS: tuple[tuple[float, float, float, float], ...] = (
    # Bounding boxes of the top-layer ground pour's slivers, as x0, y0, x1, y1.
    (-22.27, -9.89, -21.93, -9.69),
    (19.27, -0.14, 19.63, 0.14),
    (-19.69, 9.62, -18.95, 10.03),
    (-20.96, 9.62, -20.22, 10.43),
    (-14.61, -10.73, -13.87, -9.62),
    (-22.23, 9.62, -21.49, 10.83),
    (-15.88, -11.13, -15.14, -9.62),
    (-17.15, -11.53, -16.41, -9.62),
    (-13.34, -10.33, -9.76, -9.62),
    (-7.65, -2.91, 6.33, -1.99),
    # The USB corner: between the CC1 trace's bend and the VBUS stub, and
    # between the stitch column and the pair's turn.
    (19.26, -2.09, 20.16, -1.51),
    (14.28, -0.26, 14.76, 0.26),
    # East of the module, between the I2C0 SCL trace and the BOOT key's IO0
    # trace, and below the module between its support parts' traces: both
    # drained through passages the 0.25 mm pour-to-pad clearance closed.
    (-9.30, 6.10, -0.40, 8.45),
    (-20.60, -12.55, -14.55, -9.60),
)
"""Pockets the top-layer ground pour fills but cannot reach: each is enclosed
by signal traces and by module pins that carry no net, so the copper in it
would float. The pour has no island removal of its own, so each pocket is
kept out. The boxes come from the routed board (``scripts/layout``), where the
traces around them are fixed by their bend points: a route moved there can
leave a pocket this table does not know. ``scripts/audit_board.py`` fails on
a pour piece that reaches no pad or via; list the pour's pieces then and add
the pocket here."""

POUR_KEEPOUTS_BOTTOM: tuple[tuple[float, float, float, float], ...] = (
    # Under the receptacle's data lands, inside the V of D-'s jumper
    # (``scripts/layout/stage3_stubs.py``): D+'s nearest via closes its mouth.
    (21.65, -0.45, 22.25, -0.05),
)
"""The same for the bottom-layer ground pour."""


def _band(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    *,
    layers: LayerSet,
    pour: bool,
    via: bool,
    route: bool,
) -> KeepOut:
    """A rectangular region of the board, from its corners, kept out on
    ``layers`` of what its flags name."""
    return KeepOut(
        rectangle(x1 - x0, y1 - y0).at((x0 + x1) / 2, (y0 + y1) / 2),
        layers=layers,
        pour=pour,
        via=via,
        route=route,
    )


def _pin_x(centre: float, count: int, index: int) -> float:
    """x of one pin of a header: its pins are centred on it."""
    return centre + (index - (count - 1) / 2) * HEADER_PITCH


def label_rows(y: float) -> tuple[float, float]:
    """Where the near and the far row of pin names sit for a pin row at ``y``:
    inside the board from it."""
    near, far = LABEL_ROWS
    return (y - near, y - far) if y > 0 else (y + near, y + far)


def _header_labels() -> list[tuple[float, float, str]]:
    """x, y and text of every header pin's name: pin 1, 3, ... on the near
    row and pin 2, 4, ... on the far one, so two names 2.54 mm apart never
    share a line. ``LABEL_SHIFTS`` names a header and a pin of
    ``HEADER_POSITIONS`` or the design does not build."""
    pins_of = {header: names for header, _, _, names in HEADER_POSITIONS}
    for header, index in LABEL_SHIFTS:
        assert header in pins_of and index < len(pins_of[header]), (
            f"LABEL_SHIFTS names pin {index + 1} of {header}, which HEADER_POSITIONS has not"
        )
    return [
        (
            _pin_x(x, len(names), index) + LABEL_SHIFTS.get((header, index), 0.0),
            label_rows(y)[index % 2],
            name,
        )
        for header, x, y, names in HEADER_POSITIONS
        for index, name in enumerate(names)
    ]


def _outline() -> ArcPolygon:
    """The board outline: BOARD_WIDTH x BOARD_HEIGHT, centred, R2.0 corners."""
    half_w, half_h = BOARD_WIDTH / 2, BOARD_HEIGHT / 2
    r = BOARD_CORNER_RADIUS
    x, y = half_w - r, half_h - r
    return ArcPolygon(
        [
            Arc((x, -y), r, 270, 90),
            Arc((x, y), r, 0, 90),
            Arc((-x, y), r, 90, 90),
            Arc((-x, -y), r, 180, 90),
        ]
    )


class NodeBoard(Board):
    """55 x 35 mm with R2.0 corners and four M2.5 mounting holes."""

    shape = _outline()

    def __init__(self) -> None:
        super().__init__()
        self.mount_holes = [
            Cutout(Circle(radius=MOUNT_HOLE_DIAMETER / 2).at(x, y))
            for (x, y) in MOUNT_HOLE_POSITIONS
        ]
        self.mount_keepouts = [
            KeepOut(
                Circle(radius=MOUNT_HOLE_COPPER_RADIUS).at(x, y),
                layers=LayerSet.all(),
                pour=True,
                via=True,
                route=True,
            )
            for (x, y) in MOUNT_HOLE_POSITIONS
        ]
        self.via_free_channels = [
            _band(*band, layers=LayerSet.all(), pour=False, via=True, route=False)
            for band in VIA_FREE_CHANNELS
        ]
        self.pour_keepouts = [
            _band(*box, layers=LayerSet(0), pour=True, via=False, route=False)
            for box in POUR_KEEPOUTS
        ] + [
            _band(*box, layers=LayerSet(-1), pour=True, via=False, route=False)
            for box in POUR_KEEPOUTS_BOTTOM
        ]
        self.labels = [
            Silkscreen(Text(name, PIN_LABEL_SIZE).at((x, y))) for x, y, name in _header_labels()
        ]
        self.labels += [
            Silkscreen(Text(name, PIN_LABEL_SIZE).at((x, y))) for name, x, y in KEY_LABELS
        ]
        # The parts' names (``legend``): text where the top has a line of
        # silkscreen free, the stroke alphabet where it has 1.2 mm, the bottom
        # where it has nothing beside the part.
        self.labels += [
            Silkscreen(Text(name, PIN_LABEL_SIZE).at((x, y))) for name, x, y in TEXT_LABELS
        ]
        self.labels += [
            Silkscreen(Polyline(SMALL_STROKE, points))
            for name, x, y in SMALL_LABELS
            for points in small_strokes(name, x, y)
        ]
        self.labels += [
            Silkscreen(Polyline(SMALL_STROKE, points), side=Side.Bottom)
            for name, x, y in SMALL_LABELS_BOTTOM
            for points in small_strokes(name, x, y, mirror=True)
        ]


class NodeCircuit(Circuit):
    """The whole board: USB-C port, ESD, regulator, module, headers and LEDs."""

    def __init__(self) -> None:
        # Blocks at their floorplan origins. The module's frame is turned so
        # its own y axis (toward the antenna) points off the board's left edge.
        self.mcu = Esp32S3Wroom1().at(
            -(BOARD_WIDTH / 2) - ANTENNA_OVERHANG + ANTENNA_BOUNDARY_Y, 0.0, rotate=90
        )
        # The connector's frame is turned so its mating face points off the
        # right edge, the PCB edge where the drawing puts it in that frame.
        self.usb = UsbPowerPort().at(BOARD_WIDTH / 2 + PCB_EDGE_Y, 0.0, rotate=USB_ROTATION)
        self.esd = ProtectedPair().at(*ESD_ORIGIN, rotate=ESD_ROTATION)
        self.headers = PeripheralHeaders().at(0.0, 0.0)
        self.leds = Indicators().at(0.0, 0.0)

        usb, mcu, headers, leds, esd = (
            self.usb,
            self.mcu,
            self.headers,
            self.leds,
            self.esd,
        )

        # Rails.
        self.P3V3 = Net(
            [usb.power.Vp, mcu.power.Vp, headers.power.Vp, leds.power.Vp],
            symbol=PowerSymbol(),
        )
        self.GND = Net(
            [usb.power.Vn, mcu.power.Vn, headers.power.Vn, leds.power.Vn, esd.gnd],
            symbol=GroundSymbol(),
        )
        self.VBUS = usb.vbus + esd.vbus

        # USB 2.0: module pins 13/14, through the ESD array, to the connector.
        # The pair is pin-assigned: keep it local, store the nets. The array
        # offers D+ its I/O2 channel, the row the layout is drawn for
        # (``circuits/usb_esd.py``).
        pair = esd.require(DiffPair)
        self.USB_DP = Net([mcu.usb.data.p, usb.usb.data.p, pair.p])
        self.USB_DM = Net([mcu.usb.data.n, usb.usb.data.n, pair.n])

        # Peripherals on pins the routes will choose. Each bus is likewise
        # pin-assigned, so its bundle stays local and its lines are the members.
        i2c0 = mcu.require(I2C)
        i2c1 = mcu.require(I2C)
        spi = mcu.require(SPI(cs=True))
        uart = mcu.require(UART)
        h_i2c0, h_i2c1 = headers.i2c
        h_spi = headers.spi
        h_uart = headers.uart
        assert spi.sck and spi.copi and spi.cipo and spi.cs
        assert uart.tx and uart.rx
        assert h_spi.sck and h_spi.copi and h_spi.cipo and h_spi.cs
        assert h_uart.tx and h_uart.rx

        self.i2c_pullups = [
            [
                Resistor(resistance=I2C_PULLUP, tolerance=AtMost(RESISTOR_TOLERANCE))
                for _ in range(2)
            ]
            for _ in range(2)
        ]
        self.I2C0_SDA = i2c0.sda + h_i2c0.sda + self.i2c_pullups[0][0].p1
        self.I2C0_SCL = i2c0.scl + h_i2c0.scl + self.i2c_pullups[0][1].p1
        self.I2C1_SDA = i2c1.sda + h_i2c1.sda + self.i2c_pullups[1][0].p1
        self.I2C1_SCL = i2c1.scl + h_i2c1.scl + self.i2c_pullups[1][1].p1
        self.P3V3 += Net([res.p2 for bus in self.i2c_pullups for res in bus])

        self.SPI_SCK = spi.sck + h_spi.sck
        self.SPI_MOSI = spi.copi + h_spi.copi
        self.SPI_MISO = spi.cipo + h_spi.cipo
        self.SPI_CS = spi.cs + h_spi.cs

        self.UART_TX = uart.tx + h_uart.tx
        self.UART_RX = uart.rx + h_uart.rx

        led1 = mcu.require(GPIO)
        led2 = mcu.require(GPIO)
        self.LED1 = led1.gpio + leds.user[0]
        self.LED2 = led2.gpio + leds.user[1]

        # The USB pair: 90 ohm over the ground plane, matched to within 10 ps,
        # measured module pin to connector contact. The constrained path is
        # the coupled run, which ends at the B-row contacts; the A-row
        # contacts hang on it through the L4 jumpers, matched in
        # ``stage3_stubs.py`` and measured for both rows by the audit.
        self.usb_constraint = DiffPairConstraint(
            skew=USB_HS_SKEW,
            loss=USB_HS_LOSS_DB,
            structure=JLC04161H_1080.DRS_90,
        )
        with ReferencePlanes(self.GND):
            self.usb_constraint.constrain(self.mcu.module.USB, self.usb.conn.D1)

        # Rule tags on the rails and on the single-ended signals.
        GroundTag().assign(self.GND)
        PowerTag().assign(self.P3V3, self.VBUS)
        SignalTag().assign(
            self.I2C0_SDA,
            self.I2C0_SCL,
            self.I2C1_SDA,
            self.I2C1_SCL,
            self.SPI_SCK,
            self.SPI_MOSI,
            self.SPI_MISO,
            self.SPI_CS,
            self.UART_TX,
            self.UART_RX,
            self.LED1,
            self.LED2,
        )

        # The planes: ground on L2, 3.3 V on L3, each the whole board. The
        # antenna keepout in the module's land pattern reaches every layer, so
        # both planes stop where the antenna starts.
        self.gnd_pours = [Pour(_outline(), layer=layer) for layer in GND_POUR_LAYERS]
        StitchedPourTag().assign(self.gnd_pours[0])
        self.GND += Net(self.gnd_pours)
        self.v3v3_plane = Pour(_outline(), layer=V3V3_PLANE_LAYER)
        self.P3V3 += self.v3v3_plane


def _check_header_pins(circuit: NodeCircuit) -> None:
    """Fail the build if a header's lands are not where HEADER_POSITIONS
    assumes: its pins centred on it, left to right on HEADER_PITCH, in the
    order of the table's names. The headers are placed in the layout session,
    from that table (``scripts/layout/floorplan.py``), and the board prints
    the pin names from it; the lands are the only part the source can see."""
    headers = (
        circuit.headers.uart_hdr,
        *circuit.headers.i2c_hdr,
        circuit.headers.spi_hdr,
    )
    for names, header in zip((names for _, _, _, names in HEADER_POSITIONS), headers, strict=True):
        for index, pin in enumerate(header.p):
            pad = header.landpattern.mapping[pin]
            assert isinstance(pad, Pad), "one land per header pin"
            assert pad.transform is not None
            px, py = pad.transform * (0.0, 0.0)
            assert abs(px - _pin_x(0.0, len(names), index)) < 0.01 and abs(py) < 0.01, (
                f"{header.mpn} pin {index + 1} is at ({px:.3f}, {py:.3f}) mm in its land "
                "pattern, not centred on HEADER_PITCH as HEADER_POSITIONS assumes"
            )


class Esp32S3Node(Design):
    """The shipping design. Placement and routes are made in the board layout."""

    soldermask = SoldermaskRegistrationContext(0.04)
    """Mask opening past a catalogue land pattern's copper, each side. The
    receptacle's lands are 0.3 mm wide on a 0.5 mm pitch, so at the library's
    default 0.10 mm the openings met and left no dam between adjacent
    contacts; at 0.04 mm the dam is 0.12 mm, past JLCPCB's 0.10 mm minimum,
    and every other catalogue land keeps more than that. JLCPCB's expansion
    is 1:1, so a smaller opening is in their process. It does not reach the
    passives: read off an exported packet, their library land patterns keep
    0.10 mm, which is what ``POUR_TO_PAD`` in the rules is sized for."""

    board = NodeBoard()
    substrate = JLC04161H_1080()
    circuit = NodeCircuit()
    resistor_defaults = ResistorQuery(
        case=["0603", "0805", "1206"], rank=[Minimize("library"), Minimize("case")]
    )
    capacitor_defaults = CapacitorQuery(
        case=["0603", "0805", "1206"], rank=[Minimize("library"), Minimize("case")]
    )

    def __init__(self) -> None:
        super().__init__()
        circuit = self.circuit
        assert isinstance(circuit, NodeCircuit)
        _check_header_pins(circuit)
        self.rules = board_rules(self.substrate.constraints, circuit.GND)

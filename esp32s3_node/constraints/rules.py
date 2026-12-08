"""Board layout rules for the node, and the tags that carry them.

Rule levels follow ``jitxexamples.patterns.layout_default_rules``:

1. Fab floors live on the substrate (``JLCPCBRules``).
2. Board defaults: every trace 0.2 mm, 0.2 mm between any two copper objects,
   and 0.25 mm between a pour and a pad.
3. Tag rules above them: single-ended signals on the stackup's 50 ohm routing
   structure, wider power and ground traces, a thermal relief only on the
   hand-soldered headers, and a via grid stitching the ground planes together.

Power keeps the default clearance on purpose: the USB-C footprint's VBUS pads
sit 0.2 mm from their neighbours.

What fails on this board without each rule:

- 0.2 mm default width: a decoupling or power route at the 0.09 mm fab floor
  etches erratically and drops voltage across the board.
- 0.2 mm default clearance: copper nearer than that risks solder bridging
  between fine-pitch pads.
- 0.25 mm from a pour to a pad: at 0.2 mm the mask dam between a library
  passive's land and the pour is 0.06 mm at each corner of the land, under
  JLCPCB's 0.10 mm minimum for a mask bridge (``POUR_TO_PAD``).
- ``SignalTag`` on the stackup's ``RS_50``: without a routing structure the
  peripheral routes come out at the default width and impedance, uncontrolled.
- ``PowerTag`` width: a 0.2 mm VBUS trace carrying the module's peak current
  runs hot.
- ``HandSolderReliefTag``: a header's ground pin welded solid to three ground
  planes cannot be hand-soldered or reworked.
- ``StitchedPourTag``: without stitching vias, the top and bottom ground pours
  hang off the through-hole pads alone, and the USB pair's return path detours.
"""

from jitx.constraints import (
    DesignConstraint,
    IsCopper,
    IsPad,
    IsPour,
    IsTrace,
    Tag,
    design_constraint,
)
from jitx.net import Net
from jitx.substrate import FabricationConstraints
from jitx.units import ohm
from jitxexamples.patterns.layout_default_rules import check_against_fab
from jitxexamples.patterns.layout_stitched_pour import (
    StitchedPourTag,
    checked_stitch_grid,
)
from jitxlib.jlcpcb import JLC04161H_1080

SINGLE_ENDED_IMPEDANCE = 50 * ohm
"""Single-ended routing impedance, for every peripheral signal."""

DEFAULT_TRACE_WIDTH = 0.2
"""Trace width where no tag rule says otherwise, mm."""

DEFAULT_CLEARANCE = 0.2
"""Clearance between any two copper objects, mm."""

POUR_TO_PAD = 0.25
"""Clearance between a pour and a pad of another net, mm. The pour keeps its
clearance with 45-degree corners where a land has square ones, and the
library passives' mask openings (the 0603 and 0805 land patterns of
``jitxlib-parts``) are 0.1 mm larger than their lands on every side: at a
corner of an 0603 land the mask left between the opening and the pour is this
less 0.14 mm. At the default 0.2 mm that is 0.06 mm, under JLCPCB's 0.10 mm
minimum for a mask bridge; at 0.25 mm it is 0.11 mm. The catalogue land
patterns take the design's 0.04 mm registration instead
(``designs/node.py``, ``Esp32S3Node.soldermask``), so this rule is more than
they need."""

POWER_TRACE_WIDTH = 0.5
"""Trace width on power and ground nets, mm. Sized by IPC-2221B's external
layer formula, I = 0.048 * dT^0.44 * A^0.725 with A in mil^2: 0.5 mm of 1 oz
copper (0.035 mm) is 27 mil^2 and rises 10 C at 1.45 A. The 5 V path carries
the module's 355 mA transmit peak, which raises it under 0.5 C."""

RELIEF_GAP = 0.3
"""Gap between a header pad and its pour, mm."""

RELIEF_SPOKE = 0.3
"""Width of each thermal spoke, mm: a 1.7 mm header pad takes four."""

RELIEF_SPOKES = 4
"""Spokes per pad."""

STITCH_VIA = JLC04161H_1080.StdViaPreferred
"""The ground stitch via: 0.45 mm pad on a 0.3 mm drill, JLCPCB's preferred
standard via at no extra cost."""

STITCH_PITCH = 5.0
"""Centre-to-centre spacing of the ground stitch grid, mm. Coarse on purpose:
every stitch is a through via and takes a 0.85 mm antipad out of the 3.3 V
plane on L3, and a 5 mm grid leaves that plane 98 % solid."""

STITCH_INSET = 0.5
"""Via pad edge to the pour boundary, mm: keeps the outer ring of stitches off
the 0.3 mm copper-to-edge band."""


class PowerTag(Tag):
    """Power nets: the 5 V bus before and after the fuse, and 3.3 V."""


class GroundTag(Tag):
    """Ground nets."""


class SignalTag(Tag):
    """Single-ended peripheral signals: routed on the stackup's RS_50."""


class HandSolderReliefTag(Tag):
    """Pads that will be soldered by hand: the through-hole headers."""


def board_rules(fab: FabricationConstraints, ref_net: Net) -> list[DesignConstraint]:
    """The board's layout rules, checked against the substrate's fab floors.

    ``ref_net`` is the ground net the single-ended signals are routed over.
    """
    rules = [
        design_constraint(IsTrace).trace_width(DEFAULT_TRACE_WIDTH),
        design_constraint(IsCopper, IsCopper).clearance(DEFAULT_CLEARANCE),
        design_constraint(IsPour, IsPad, priority=2).clearance(POUR_TO_PAD),
        design_constraint(SignalTag(), priority=2).routing_structure(
            JLC04161H_1080.RS_50, ref_net=ref_net
        ),
        design_constraint(PowerTag() | GroundTag(), priority=2).trace_width(POWER_TRACE_WIDTH),
        design_constraint(HandSolderReliefTag(), priority=3).thermal_relief(
            RELIEF_GAP, RELIEF_SPOKE, RELIEF_SPOKES
        ),
        design_constraint(StitchedPourTag()).stitch_via(
            STITCH_VIA,
            checked_stitch_grid(STITCH_VIA, fab, STITCH_PITCH, STITCH_INSET),
        ),
    ]
    return check_against_fab(rules, fab)

# Completion record

ESP32-S3 USB-C multi-protocol node, `esp32s3_node.designs.node.Esp32S3Node`,
JITX 4.6. Board: `ARCHITECTURE.md`. Measurements:
`reports/audit_report.json` (all five gates pass, 2026-12-08) and
`reports/gerber_report.json` (all seven checks pass on the exported packet).
Nothing has been uploaded or ordered.

This is the second board. The first was delivered on 2026-12-08 and failed an
independent review (one physical blocker, three high DFM issues); it is kept
in `.backup-2026-12-08-rejected-v1/`, and its Gerber report is
`reports/gerber_report_rejected_v1.json`. What the review found and what was
done is the second table below.

## JLCPCB check

```
Opt-in: the build brief names JLCPCB SMT assembly and fixes the LCSC C-numbers; footprints: catalogue (LCSCLandpattern, frozen in lcsc.lock.json); jitxlib-jlcpcb>=4,<5, chain ["jlcpcb"] with no ideal
Substrate: JLC04161H_1080 for 4 layers, 90 ohm differential (USB pair) and 50 ohm single-ended | custom: none
Parts: tier ranked (rank=Minimize("library") on the passives: 9 part numbers, basic); 10 LCSCPart components named by C-number (3 basic, 7 extended: J1-J5, F1, J4, U1, U2, U3); IDEAL- MPNs: none
Sources: C165948, C2913202, C7519, C51118, C20979, C2286, C2297, C492403, C492405, C318884: datasheets/sourcing/<MPN>-lcsc.txt
Catalogue footprints: J1, J2, J3, J4, J5, D1, D2, D3, F1, SW1, SW2, U1, U2, U3; polarized in pad order: D1, D2, D3 (anode on catalogue pad 1; confirm in the placement preview); footprint warnings: none; blocked: none
Packet: esp32s3_node_designs_node_Esp32S3Node-gerber.zip, -bom.csv, -cpl.csv, -order.md in production/; BOM rows without a C-number: none (19 of 19); orderable: exported with the audit and the packet check clean
Approval: MPNs and C-numbers awaiting the user
```

Checks behind the block:

- `jitx build esp32s3_node.designs.node.Esp32S3Node`: status ok, and the
  saved layout reopens intact after it.
- `jitx design export parts-check esp32s3_node.designs.node.Esp32S3Node --fail all`: passes.
- `scripts/audit_board.py`: airwires 0, DRC 0, SI satisfied, parts clean,
  designators complete.
- `scripts/gerber/check_packet.py`: 0 violations in 7 checks.
- The packet in `production/` was exported after the last build; the audit
  and the packet check were both run once more on that state. A repeat
  export matched the earlier one in every file except the date stamps.
- Order sheet: 4 layers; 1.55 mm modelled (order 1.6 mm); 31 placements
  (26 SMT, 5 through-hole); 19 BOM lines, 19 with an LCSC part number.

## Independent review of the first board, and what was done

Each finding was re-measured on the first board's own files before it was
acted on. All four are now read from the exported packet by
`scripts/gerber/check_packet.py`, which did not exist for the first board.

| # | Finding | Verified | Fix | Result |
|---|---|---|---|---|
| B1 | `J4`, the USB-C receptacle, mounted 180 degrees round: it opened into the board | Confirmed: its footprint's frame was read the wrong way round, and the audit took the mating face from the floorplan table, which carried the same error | Receptacle turned; the audit's `mating_face` now reads the face from the footprint's own frame and the board outline; the packet's `mating` check reads it from the Gerbers | Face 1.01 mm past the right edge (1.06 mm in the Gerbers), every land on the board |
| H1 | No soldermask dam between `J4`'s 12 lands | Confirmed: the neighbouring openings of `J4`'s lands touch or leave 0.025 mm, and 14 more pairs on the board, between neighbouring parts, are under 0.10 mm apart | The design's mask registration is 0.04 mm for the catalogue land patterns (the passives keep 0.10 mm) | 0.12 mm dams; `mask_dams` 0 violations over every pair of openings |
| H2 | A stitch via 0.2255 mm from a `J4` shell slot (limit 0.45 mm) | Confirmed: 0.2254 mm | Via-free bands extended over the receptacle; the via moved | `hole_spacing` 0 violations: the closest via to any pad's hole, slot or cutout is 0.90 mm and the closest holes of two pads 0.73 mm |
| H3 | Silkscreen over the lands of `D1`/`R6`, `D2`/`R7`, `D3`/`R9` and `F1`/`C1`/`U1`; `D3`'s outline off the board; no reference designators | Confirmed: 13 legend lines over mask openings, 4 off the board. The board's text was 0.7 and 0.8 mm as well, in 0.07 and 0.08 mm strokes, under JLCPCB's minimums | LED resistors and the regulator's capacitors moved apart; the power LED moved in from the edge; all text 1.5 mm on two rows; every part named (`designs/legend.py`): 27 on top, 4 on the bottom | `legend` and `refdes` checks clean; 31 of 31 names printed, the nearest other legend 0.198 mm away |

The same review's medium items:

| Item | Disposition |
|---|---|
| AP2112K in SOT-25 at 184 C/W | Not changed: it carries the module's 0.5 A transmit peak at room temperature and 0.35 A sustained at 60 C ambient. The limit is stated in `ARCHITECTURE.md` section 9 |
| Via-in-pad is an extra-cost process | Not changed: nine vias in the module's thermal pad. The order notes (`production/placement-review.md`) name the option |
| USB at full speed only | Not a defect: the ESP32-S3's native USB is 12 Mbit/s; the pair is 90 ohm because the brief asks for it |
| IO0 has only the internal pull-up | Not changed: Espressif's reference circuit boots from the key on it |
| The audit was circular (mating face read from the table it checked); `closed_by_planes_only` was always empty | Both fixed: the face is read from the footprint, and the field now lists `GND` and `P3V3` |

## What the rework found and fixed

Found by the audit, the copper check and the packet check while the review's
findings were being fixed; all closed before the final export.

| # | Finding | Fix | Result |
|---|---|---|---|
| R1 | The receptacle's two data rows hung on crossed jumpers: D- went 11 mm round, 11.09 mm from the ESD array against the 8 mm budget | The pair lands on the B-row contacts; two straight, non-crossing jumpers on L4 join the A-row contacts | 2.12 mm (B row) and 6.45 mm (A row) of trace between the array and the contacts; skew 0.99 ps and 0.77 ps |
| R2 | The audit gated the ESD distance for one row only | A gate for both rows | Pass |
| R3 | The pour left 0.06 mm of mask at the corners of the passives' lands (JLCPCB minimum 0.10 mm) | Pour-to-pad clearance 0.25 mm | 0.11 mm |
| R4 | The regulator's output capacitor sat 0.074 mm from the regulator's top pin's opening | Capacitor moved 0.3 mm, its routes drawn again | 0.15 mm and more (the packet's mask check) |
| R5 | The VBUS trace from the fuse passed the CC2 pull-down's land leaving 0.074 mm of mask | Trace re-bent through a fixed bend | 0.36 mm |
| R6 | The I2C0 SCL trace passed the BOOT key's land 0.189 mm away (rule 0.2 mm) | Re-bent through two fixed bends | 0.24 mm |
| R7 | The I2C0 `SCL0` pin name ended 0.14 mm from the I2C1 pull-ups | Name moved along its row | 0.15 mm and more (the packet's legend check) |
| R8 | Pour pockets the re-routes enclosed were left floating (one to three at a time) | A keep-out for each (14 on L1, 1 on L4) | No floating piece |
| R9 | The first board's SCL trace left a dead stub above the module | Stub removed; SCL given pin 25 (IO48), beside its data pin | No airwire |
| R10 | On the first board, 14 pairs of mask openings of neighbouring parts were under 0.10 mm apart (0.014 to 0.075 mm: `C2`/`U1`, `D1`/`R6`, `D2`/`R7`, `D3`/`R9`, `R9`/`J4`, `SW1`/`U2`, and the module's lands against `C5`, `C6`, `C7`, `R10` and `SW2`) | Parts moved apart; the catalogue lands' mask registration of 0.04 mm; the passives' pour clearance of 0.25 mm | No pair under 0.10 mm on the final packet |
| R11 | Single-ended buses, power traces and L4 jumpers contained 37 sharp 90-degree bends, an acute zigzag on `I2C0_SCL`, odd-angle diagonal stubs, and a 122-degree V-spike on L4 `USB_DM` | Converted all single-ended buses (`UART`, `I2C0`, `I2C1`, `SPI`), `EN`/`IO0`/`LED1`, `CC1`/`CC2`, `VIN`/`VBUS`/`P3V3` trunks, and L4 jumpers (`USB_DM` chamfered trapezoid, `VBUS`) to pure 0/45/90-degree industrial routing with concentric mitered turns (preserving all 31 placements and the rounded-arc coupled USB pair) | 0 sharp (>50 deg) trace bends, 0 airwires, 0 DRC violations (13/13 checks), 7/7 Gerber DFM checks clean, USB skew 0.988 ps (B row) and 0.821 ps (A row); pre-optimization snapshot kept in `.backup-before-45deg/` |

## Design and code review log

Static gates on `esp32s3_node/` (`scripts/check.py`): ruff check and format,
pyright and the grep gates pass; 0 hard-fail hits, 2 review-required. The
scripts under `scripts/` pass `ruff check` and `ruff format` as well.

Two `jitx-code-review` passes (same-model, read-only), the first on the first
board and the second on this one.

The second pass, over all 29 files of `esp32s3_node/` (2026-12-08): CRITICAL
0, WARNING 3, NOTE 6.

| # | Where | Finding | Severity | Disposition |
|---|---|---|---|---|
| W3 | `constraints/rules.py`, `designs/node.py` | The pour-to-pad rule's docstring said the catalogue lands' mask openings were 0.1 mm past the copper, and the design set a 0.04 mm registration: the two contradicted each other | WARNING | Fixed by reading the packet: the library passives' lands open 0.10 mm and the catalogue land patterns 0.04 mm. Both docstrings now say so; the rule stays at 0.25 mm, which the passives need |
| W4 | `designs/node.py` | `LABEL_SHIFTS` is keyed by hand-written header names: a typo would silently drop a shift | WARNING | Fixed: `_header_labels()` asserts every key names a header and a pin of `HEADER_POSITIONS` |
| W5 | `designs/legend.py` | The parts' names are written by hand, a mirror of what the runtime assigns | WARNING | Accepted with rationale: the catalogue land patterns carry no designator and the runtime assigns them only in the layout session, after the board is built. The table does not assign. Two guards fail on drift: the audit's `designators` gate (every placed part named once, no name without a part) and the packet's `refdes` check (every name printed, clear of mask openings and of other legend) |
| N6 | `designs/legend.py` | A docstring named a script that does not exist | NOTE | Fixed |
| N7 | `constraints/rules.py` | `POWER_RAIL_RATING` had no consumer | NOTE | Fixed: deleted |
| N8 | `constraints/rules.py`, `designs/node.py`, `circuits/mcu.py` | `board_rules` takes the substrate as a parameter and names the `JLC04161H_1080` class in its body | NOTE | Accepted: one board, one substrate |
| N9 | `circuits/mcu.py`, `designs/node.py` | Two parameters without annotations | NOTE | Fixed: `_centre` takes a `Trace`, and `_band` takes its layers and flags by name |
| N10 | `designs/node.py` | Two tables of boxes without the annotation their sibling has | NOTE | Fixed |
| N11 | `designs/node.py` | `ESD_ORIGIN`'s docstring cited "the USB 2.0 layout guidance" for 8 mm with no source | NOTE | Fixed: the 8 mm is the brief's budget, and the audit measures it |

The first pass, on the first board (17 files): CRITICAL 0, WARNING 2,
NOTE 5. Its findings were re-checked in the second pass and stand:

| # | Where | Finding | Severity | Disposition |
|---|---|---|---|---|
| G1 | `circuits/mcu.py`, `:85` | Capacitor call sites outnumber ShortTrace call sites (power-rail cap rule) | grep gate | Accepted: the first site is the EN delay capacitor on a signal, not a rail part; the second is a loop making the two VCC capacitors, whose short traces the next loop makes |
| W1 | `designs/node.py` | `VIA_FREE_CHANNELS` and `POUR_KEEPOUTS` are hand-kept tables of routing geometry; a re-route stales them silently | WARNING | Accepted with a guard: both are inputs the framework consumes as keepouts, with their provenance in the docstring. Both tables grew in the rework, and `scripts/audit_board.py` fails on a pour piece that reaches no pad or via |
| W2 | `constraints/rules.py` | `POWER_TRACE_WIDTH` justified by a temperature rise with no sizing standard or arithmetic | WARNING | Fixed in the first pass (IPC-2221B's external-layer formula in the docstring) |
| N1 | `designs/node.py` | `HEADER_PITCH` restates the catalogue pitch | NOTE | Accepted: the build fails if a header's lands leave that pitch |
| N2 | `components/mcus/...`, `connectors/...` | The docstrings say the catalogue footprints match the drawings; no test makes that comparison | NOTE | Accepted with rationale: both were compared when the models were written; the receptacle's frame was compared again, against its drawing, in the rework (B1 was a misreading of that frame) |
| N3 | `components/mcus/...` | `AntennaKeepout(Landpattern)` is named for its content, not its base class | NOTE | Accepted |
| N4 | 14 modules | `Device` aliases with no consumer | NOTE | Accepted: the scaffold's published handle per module |
| N5 | `designs/node.py` | `_outline()` takes no arguments | NOTE | Accepted: each call must return a fresh shape |

Review patterns with no hit in either pass: string-keyed models other than
W4, reflection as iteration, parallel data models, module-import-time loops,
inline subclasses as instantiation, manual net names, misplaced layer
indices, a missing reference plane on the pair constraint.

## Left as they are, with the reason

All in `ARCHITECTURE.md` section 9: the receptacle's 12-pad layout against
the brief's "16 pads" (D-01); the A-row jumpers on L4 over the 3.3 V plane;
the regulator's thermal limit; the top pour in two pieces; nine vias in the
thermal pad (via-in-pad); 1.55 mm modelled against 1.6 mm ordered; no drill
map; catalogue package names to confirm; pin names touching their header's
outline; USB at full speed; the BOOT key on the internal pull-up.

Inside the pair, 22 gaps are under the 0.2 mm rule: the pair's own 0.09 mm
spacing where it is coupled (0.0865 to 0.09 mm as routed), and uncoupled legs
the router set 0.19 mm apart. The pair's structure allows 0.09 mm between its
lines and the fab floor is 0.09 mm.

Four parts are named on the bottom side and two in a stroke alphabet: the
top has no free silkscreen beside them.

Seven BOM lines are extended-library parts; JLCPCB prices them separately.

## For sign-off

Open the board with (the command holds the editor window open and returns
when the window is closed):

```bash
jitx ui open --board --design esp32s3_node.designs.node.Esp32S3Node
```

Re-run the audit (needs a design session: `.venv/Scripts/python.exe -m jitx
design session esp32s3_node.designs.node.Esp32S3Node`, started afresh after
any export or build, both of which rewrite the design under a running
session):

```bash
.venv/Scripts/python.exe -m jitx --format json design exec esp32s3_node.designs.node.Esp32S3Node scripts/audit_board.py
```

Re-run the packet check on an extracted packet (a new, empty folder for it;
`-I` because the files are downloaded data):

```bash
.venv/Scripts/python.exe -I scripts/gerber/check_packet.py <folder> reports/gerber_report.json
```

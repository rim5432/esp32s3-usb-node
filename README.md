# ESP32-S3 USB-C Node

![The fabricated board, drawn from the exported Gerber packet](docs/preview.png)

A 55 × 35 mm, four-layer ESP32-S3 node: USB-C for power and native USB, the
WROOM-1 module with its antenna hanging past the board edge, a 3.3 V LDO, USB
ESD, two user LEDs, a power LED, BOOT and RESET keys, and 2.54 mm breakouts for
UART, two I2C buses and SPI.

The board is written, placed and routed as code. The circuit and footprints are
JITX Python (`esp32s3_node/`); the placement, routing and repair passes are
scripts run inside a live JITX layout session (`scripts/layout/`); the
verification reads the exported fabrication packet rather than the design
(`scripts/audit_board.py`, `scripts/gerber/check_packet.py`).

**Status:** design complete and verified against JLCPCB's published limits —
not ordered. Nothing here has been fabricated, so treat it as a worked,
checkable design rather than a proven one.

## The board

| | |
|---|---|
| Outline | 55 × 35 mm, 1.55 mm with mask, 4 × M2.5 mounting holes |
| Stackup | 4 layers, JLCPCB `JLC04161H_1080`: 1 oz outer, 0.5 oz inner, 1080 prepreg |
| MCU | ESP32-S3-WROOM-1-N16R8 (16 MB flash, 8 MB PSRAM), PCB antenna overhanging the left edge over a copper-free keepout |
| Power | USB-C 5 V → AP2112K-3.3 (600 mA); 10 µF + 1 µF in, 22 µF out, 100 nF at the module |
| USB | HRO TYPE-C-31-M-12 receptacle, 5.1 kΩ CC pull-downs, USBLC6-2SC6 ESD, 90 Ω differential pair on the stackup's `DRS_90` |
| Keys | SW1 BOOT (IO0), SW2 RESET (EN, 10 kΩ + 100 nF) |
| Indicators | two red user LEDs (1 kΩ series), one green 3.3 V power LED (220 Ω) |
| Density | 31 placed parts, 25 nets, 159 routed segments, 70 vias, 144 lands |
| Parts | all from the JLCPCB/LCSC catalogue (BOM below) |

### Headers

Pin 1 is the leftmost land; all are 2.54 mm through-hole.

| | Pins (left to right) |
|---|---|
| J1 UART | 3V3, GND, TX, RX |
| J2 I2C0 | 3V3, GND, SDA0, SCL0 |
| J3 I2C1 | 3V3, GND, SDA1, SCL1 |
| J5 SPI | 3V3, GND, SCK, MOSI, MISO, CS |

### Bill of materials

| Part | Value | Designators | LCSC |
|---|---|---|---|
| ESP32-S3-WROOM-1-N16R8 | module | U2 | C2913202 |
| TYPE-C-31-M-12 | USB-C receptacle | J4 | C165948 |
| AP2112K-3.3TRG1 | 3.3 V LDO | U1 | C51118 |
| USBLC6-2SC6 | USB ESD array | U3 | C7519 |
| PZ254V-11-04P | 4-pin header | J1, J2, J3 | C492403 |
| PZ254V-11-06P | 6-pin header | J5 | C492405 |
| TS-1187A-B-A-B | tactile switch | SW1, SW2 | C318884 |
| KT-0603R | red LED | D1, D2 | C2286 |
| KT-0805G | green LED | D3 | C2297 |
| SMD0805P075TF | polyfuse | F1 | C20979 |
| 0603 resistors | 1 k, 2.2 k, 4.7 k, 5.1 k, 10 k | R1–R10 | C21190, C22962, C23162, C23186, C25804 |
| 0603/0805 capacitors | 100 nF, 1 µF, 10 µF, 22 µF | C1–C7 | C14663, C15849, C19702, C45783 |

## Repository layout

```
esp32s3_node/            the design: circuits, components, constraints, the node
  circuits/              USB, ESD, power, MCU, headers, keys, indicators
  components/            footprints written for this board (USB-C, WROOM, LEDs, switches)
  constraints/rules.py   board rules: clearance, widths, the captured DRC set
  designs/node.py        the top-level design and the header map
scripts/
  layout/                placement, routing stages, repairs, previews
  gerber/rs274x.py       a Gerber/Excellon reader (regions, apertures, polarity)
  gerber/check_packet.py seven DFM checks read from the exported packet
  audit_board.py         five design gates, run inside a design session
designs/                 the built design as JITX saves it (layout is the reference)
docs/preview.png         the render above
ARCHITECTURE.md          how the board was made, and every runtime quirk found
COMPLETION.md            the final gate results, part by part
```

## Requirements

- **JITX 4.6** and its Python packages: `jitx`, `jitxlib-standard`,
  `jitxlib-parts`, `jitxlib-jlcpcb` (pinned in `pyproject.toml`), Python 3.12.
  JITX is a commercial tool with a free tier; the design will not build without
  it, and it is not redistributed here.
- `shapely` for the geometry scripts and the preview renderers (it comes with
  the JITX packages).
- **Not included:** [JITX Skills](https://github.com/JITx-Inc/jitx-skills),
  JITX's own tooling, distributed separately under a proprietary licence.
  `scripts/audit_board.py` and `scripts/layout/summary.py` call into it. They
  look for it in this project's `.third_party/` first, then in the nearest
  directory above the project that carries a `.jitx-workspace` marker (the
  layout used when several boards share one toolchain), so either layout
  works. The two gate scripts it provides (`check.py`, `grep_gates.py`) are
  kept out of this repository for the same reason. With the skills installed
  both work unchanged; without them, the commands below still build, export
  and check the board.

## Build, export, preview

```bash
# build the design (rewrites designs/design-info/)
jitx build esp32s3_node

# export the fabrication packet the checks and the preview read
jitx design export jlcpcb --output production --overwrite \
    esp32s3_node.designs.node.Esp32S3Node

# static gates: lint, format, types
python -m ruff check esp32s3_node
python -m ruff format --check esp32s3_node
pyright esp32s3_node

# DFM: the packet against JLCPCB's capabilities
python -I scripts/gerber/check_packet.py production/ reports/gerber_report.json

# draw the packet as the fab builds it -> board.html, self-contained
python scripts/layout/render_gerber_html.py production
```

`board.html` opens by double-click; the sidebar toggles the four copper layers,
both legends, the mask openings and the drills, and hovering copper names its
net. To see the design's own state instead (routes, courtyards, keepouts),
`scripts/layout/render_board_html.py` draws that.

## How the layout was made

The placement is one table of positions (`scripts/layout/floorplan.py`), and the
routing is a sequence of session scripts — corner and receptacle, USB pair and
ESD, the peripheral stubs, the module, then the bottom-side jumpers — plus
repair passes that re-bend, re-stitch and clear the pour. Long traces are chains
of route points, so every bend is exactly 0°/45°/90°: the router's own `turns`
argument is only a guide.

The board is a normal two-layer signal plan on a four-layer stackup: L1 carries
parts and the peripheral buses, L2 is a ground plane, L3 a 3V3 plane, L4 the USB
B-row jumpers and a ground pour, and a 5 mm via-stitch lattice ties the grounds
with the antenna keepout, the pair's channels and the header lands excluded by
rule. `ARCHITECTURE.md` documents the router's behaviour in JITX 4.6 (refused
routes that stay and block, pours as obstacles, unroutable pads) because every
one of them shaped these scripts.

## Verification

`scripts/audit_board.py` runs in a design session and writes
`reports/audit_report.json`:

| Gate | Result |
|---|---|
| Airwires | 0 — all 25 nets on one piece of copper with the planes, no short |
| DRC | 0 — no clearance violation at 0.2 mm (closest 0.195 mm), copper 0.30 mm from the edge, no via in a via-free band, no courtyard overlap, no floating pour |
| SI | both runtime constraints met; skew 0.988 ps (B row) and 0.821 ps (A row) against 10 ps |
| Parts | 31 placed on their floorplan positions, no `IDEAL-` stand-in |
| Designators | every part named once, on the board |

`scripts/gerber/check_packet.py` reads the exported files and checks them against
JLCPCB's published capabilities: hole spacing, copper to edge (0.31 mm), mask
dams (0.12 mm at the receptacle), mask over copper, legend width and placement,
designator distance, and the receptacle's mating overhang (1.06 mm). All seven
pass with zero violations on the packet this repository builds.

## Not included

- **Vendor datasheets.** The parts' datasheets stay with their vendors; the
  LCSC codes above are the entry point.
- **The fabrication packet and gate reports.** `production/` and `reports/` are
  build outputs and are ignored: regenerating them is the reproducible step.
- **JITX Skills**, and the two gate scripts copied from it.

## License

MIT — see [LICENSE](LICENSE). The design, the footprint code and the scripts are
offered as-is; JITX itself, the LCSC/JLC part data and the vendors' datasheets
remain under their own terms.

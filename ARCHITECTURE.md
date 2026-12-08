# ESP32-S3 USB-C multi-protocol node: architecture

Design target `esp32s3_node.designs.node.Esp32S3Node` (JITX 4.6). This note
explains the board as built: what is on it, where the numbers come from, and
what was traded or left open. The measurements are in
`reports/audit_report.json` (the design) and `reports/gerber_report.json`
(the exported packet); the order packet is in `production/`.

## 1. The board

| | |
|---|---|
| Outline | 55.00 x 35.00 mm, R2.0 corners, centred on the origin, x toward the USB-C |
| Mounting | 4 x M2.5: 2.7 mm holes at (+-24, +-14), no copper within 2.1 mm of each |
| Layers | 4, JLCPCB `JLC04161H_1080` |
| Parts | 31 (26 SMT, 5 through-hole), 25 nets, 19 BOM lines, all LCSC part numbers: nine passive part numbers from the basic library, ten parts named by their C-number |
| Copper | 159 routes (148 on L1, 11 on L4; pure 45-degree chamfered single-ended and power buses, rounded-arc USB differential pair), 70 vias on a 0.3 mm drill (61 at 0.45 mm, nine tented and filled in the module's thermal pad), 4 pours |
| Holes | 98: 70 vias, 18 header pins, the receptacle's 4 shell slots and 2 peg holes, 4 mounting holes |
| Silkscreen | pin names on the four headers, BOOT and RST beside the keys, and every part's name: 27 on top (25 as 1.5 mm text, 2 in a 1.0 mm stroke alphabet), 4 on the bottom in the stroke alphabet |

## 2. Stackup and layer use

From the gerber job file's material stackup:

| Layer | Copper | Dielectric below it | Use |
|---|---|---|---|
| L1 | 1 oz, 0.035 mm | 0.0764 mm prepreg (1080), er 3.91 | Parts and primary routing; ground pour with the stitch grid |
| L2 | 0.5 oz, 0.0152 mm | 1.265 mm core, er 4.42 | Solid ground plane: the reference of every L1 signal |
| L3 | 0.5 oz, 0.0152 mm | 0.0764 mm prepreg (1080), er 3.91 | 3.3 V plane |
| L4 | 1 oz, 0.035 mm | | Jumpers, ground pour |

Laminate and copper come to 1.52 mm, 1.55 mm with soldermask; order it as
JLCPCB's 1.6 mm board.

Routing structures from the stackup class: the USB pair on `DRS_90`
(0.09 mm width, 0.09 mm spacing), single-ended signals on `RS_50`
(0.1176 mm). By the IPC-2141 microstrip formulas with the 0.0764 mm prepreg
and 0.035 mm copper these are about 92 ohm differential and 48 ohm; the
class supplies them as its 90 and 50 ohm structures. A signal on L1 or L4
runs at c / sqrt((3.91 + 1) / 2): 5.23 ps per mm, which is what the runtime's
constraint measures.

Rules (`esp32s3_node/constraints/rules.py`): 0.2 mm between any two copper
objects and the default trace width; 0.25 mm from a pour to a pad; 0.5 mm on
power and ground; a thermal relief on the through-hole headers; ground
stitch vias on a 5 mm lattice wherever L1 copper leaves room. Fab floors:
0.09 mm copper to copper, 0.3 mm drill, 0.254 mm copper to a hole edge,
0.3 mm copper to the board edge.

The pour-to-pad clearance is above the default for one reason: the passives'
land patterns open 0.1 mm of mask around each land, and with the pour's
45-degree corners against a land's square ones, a 0.2 mm clearance leaves a
0.06 mm dam of mask at each corner of an 0603 land. At 0.25 mm it is
0.11 mm, over JLCPCB's 0.10 mm minimum for a mask bridge. The catalogue land
patterns (the receptacle, headers, LEDs, keys, regulator, ESD array, module)
take the design's 0.04 mm mask registration instead: the receptacle's lands
are 0.3 mm wide on a 0.5 mm pitch, and at 0.10 mm their openings met.

The runtime fills a pour into every pocket it can reach and does not drop
the islands it cannot drain. `POUR_KEEPOUTS` (`designs/node.py`, 14 boxes)
keeps the top pour out of the pockets the routed traces enclose, and
`POUR_KEEPOUTS_BOTTOM` does the same on L4 for the pocket inside the V of
D-'s jumper. Those boxes are read off the routed board: if the routing
changes, list the pour's pieces again (the audit's `floating_pour_pieces`).

## 3. Power

```
J4 VBUS (A4/B9, B4/A9)
  |-- U3 pin 5 (VBUS clamp), C4 100 nF
  `-- F1 PTC 0.75 A -- VIN -- U1 AP2112K-3.3 (EN tied to VIN), C1 10 uF
                              `-- P3V3: C2 10 uF, C3 22 uF
```

| Rail or net | Where it goes |
|---|---|
| `P3V3` | Module pin 2 with C6 10 uF and C5 100 nF; R10 10 kOhm pull-up on EN; R1 to R4, the 4.7 kOhm I2C pull-ups; pin 1 of every header; R9 220 ohm and D3, the power LED |
| `EN` | R10 to 3.3 V, C7 1 uF to ground (the reset delay), SW2 the RST key to ground |
| `IO0` | SW1 the BOOT key to ground, on the module's own pull-up |
| `CC1`, `CC2` | R8 and R5, 5.1 kOhm each to ground: the receptacle announces a device |
| `SBU1`, `SBU2` | Not connected |
| GND | The receptacle's A1/B12 and B1/A12 contacts and its four shell tabs; every part's ground; the planes |

The 3.3 V rail feeds the module (up to about 0.5 A in transmit) through the
AP2112K (0.6 A); the PTC holds off a fault on the 5 V bus.

## 4. Interfaces and the pin map

The design asks the module for buses (`mcu.require(I2C)`, `SPI(cs=True)`,
`UART`, `GPIO`); the pin solver assigns them, and the assignment locks when
the route starts at a pad. GPIO 3, 26 to 32, 35 to 37, 45 and 46 carry
nothing: the other strapping pins and the Octal PSRAM lines, which the -R8
module does not bring out. GPIO 19 and 20 are the USB pins.

| Function | Net | Module pin | Pad | Also on |
|---|---|---|---|---|
| USB D+ | `USB_DP` | 14 | IO20 | U3 pins 4 and 3; J4 A6, B6 |
| USB D- | `USB_DM` | 13 | IO19 | U3 pins 6 and 1; J4 A7, B7 |
| I2C0 SDA | `I2C0_SDA` | 35 | IO42 | J2 pin 3; R1 |
| I2C0 SCL | `I2C0_SCL` | 25 | IO48 | J2 pin 4; R3 |
| I2C1 SDA | `I2C1_SDA` | 19 | IO11 | J3 pin 3; R2 |
| I2C1 SCL | `I2C1_SCL` | 18 | IO10 | J3 pin 4; R4 |
| SPI SCK | `SPI_SCK` | 8 | IO15 | J5 pin 3 |
| SPI MOSI | `SPI_MOSI` | 9 | IO16 | J5 pin 4 |
| SPI MISO | `SPI_MISO` | 10 | IO17 | J5 pin 5 |
| SPI CS | `SPI_CS` | 11 | IO18 | J5 pin 6 |
| UART RX | `UART_RX` | 36 | IO44 (RXD0) | J1 pin 4 |
| UART TX | `UART_TX` | 37 | IO43 (TXD0) | J1 pin 3 |
| User LED 1 | `LED1` | 21 | IO13 | R6 1 kOhm, D1 |
| User LED 2 | `LED2` | 20 | IO12 | R7 1 kOhm, D2 |
| Boot key | `IO0` | 27 | IO0 | SW1 |

| Header | Centre (mm) | Pins, left to right |
|---|---|---|
| `J1` UART | (-12.0, 15.6) | 3V3, GND, TX, RX |
| `J2` I2C0 | (1.8, 15.6) | 3V3, GND, SDA, SCL |
| `J3` I2C1 | (14.4, 15.6) | 3V3, GND, SDA, SCL |
| `J5` SPI | (-5.5, -15.6) | 3V3, GND, SCK, MOSI, MISO, CS |

The board prints each pin's name beside it from the same table,
`HEADER_POSITIONS`, that placed the headers.

I2C0's clock is on pin 25 (IO48): the first board had it on pin 34 (IO41),
with a dead stub of its trace left above the module, and the rework gave the
line a pin on the module's east pad row beside its data pin.

The ESD array `U3` (USBLC6-2SC6) is passed through. Its pins 6 and 4 face
the module, 1 and 3 the receptacle: D- arrives at pin 6 and leaves at pin 1,
D+ at pin 4 and pin 3. Between its lands for the receptacle and the
receptacle's contacts lie 2.12 mm of trace (the budget is 8 mm).

## 5. The USB pair

```
module pins 14/13 --I1-- coupled on L1 --I2-- U3 pins 4/6 --I3-- 2.1 mm --I4-- J4 B6/B7
                                                                                 |
                                                    L4 jumpers, 2 vias each: J4 A6/A7
```

Merge points (pair insertions, where the legs from two pads become the
pair): I1 (-10.38, -10.15), I2 (13.9, 0.0), I3 (19.4, 0.0), I4 (19.8, 0.0).

| Path | D+ | D- | Skew |
|---|---|---|---|
| B row: module pin to contact B6/B7, on L1, no via | 35.860 mm | 36.048 mm | 0.188 mm = 0.983 ps (runtime 0.988 ps) |
| A row: module pin to contact A6/A7, the same and then an L4 jumper | 40.176 mm | 40.333 mm | 0.157 mm = 0.821 ps |

The runtime constrains the B-row path (`DiffPairConstraint`: skew within
+-10 ps, loss under 12 dB per leg, measured 0.641 and 0.645 dB). It does not
see the A row: the footprint pairs A6 with B6 and A7 with B7 (D+ and D-),
only one row connects in a plug, so each A-row contact hangs on the B-row
contact of its line through a jumper. The jumpers are two straight columns
of vias behind the lands, D-'s the nearer one (x = 22.05) and D+'s at
x = 22.6; they do not cross. D-'s L4 trace makes a pure 45-degree chamfered
trapezoid (2.069 mm vs 1.000 mm straight on D+) to match D+'s length:
4.285 mm against 4.316 mm, contact to contact. From the ESD array's lands
the A-row contacts are 6.45 mm (D+) and 6.27 mm (D-) away.

The first board crossed the two jumpers, and D- went 11 mm round: past the
8 mm budget and 6.9 ps of skew on its row. The audit now gates the distance
for both rows and measures the skew of both.

## 6. Placement

`scripts/layout/floorplan.py` is the single table of positions:

- Module `U2` at (-17.415, 0), turned so its antenna points off the left
  edge: the antenna area begins 0.3 mm beyond the edge, overhanging the
  board, and the module's pad row ends 0.44 mm inside it. Its keepout reaches
  every layer, so both planes stop where the antenna starts. Decoupling, the
  EN network and the RST key sit below the pin 1 to 14 row; the BOOT key
  east of the module.
- USB-C `J4` on the right edge with its opening toward it: its mating face
  stands 1.0 mm past the edge in the design, 1.06 mm in the Gerbers (the
  drawing puts the board edge 1.0 mm behind the receptacle's front). The
  first board had it 180 degrees round, opening into the board. The ESD
  array stands in line with its data lands, 2.0 mm from them; its VBUS
  capacitor behind it; CC pull-downs, fuse, regulator and its capacitors
  north and south of the receptacle.
- Headers along the top and bottom edges (the table above), each with its
  pull-ups beside it. The user LEDs between the module and the BOOT key, the
  power LED in the right-hand bottom corner.

Nine via-free bands (`VIA_FREE_CHANNELS`) keep stitch vias out of the pad
rows, off the pair's runs, off the header pins and out of the receptacle's
land rows.

Every part's name is printed (`designs/legend.py`). Where the top has a line
of silkscreen free the name is 1.5 mm text, the smallest the exporter strokes
at JLCPCB's 0.15 mm line width. `C3` and `R1` have 1.2 mm or less beside
them and take a 1.0 mm stroke alphabet drawn as polylines. `C5`, `C6` and
`C7` sit in a row between the module's lands and a mounting hole and `J4`
has parts within 1.2 mm on three sides: they are named on the bottom, each
under itself.

## 7. How the routing was made

All routing is in the layout session, by scripts under `scripts/layout/`
(`jitx design exec <design> <script>`), in stages:

| Script | What it draws |
|---|---|
| `stage1_corner.py` | ESD array ground and VBUS; the VBUS jumpers on L4; fuse, regulator and capacitors; both CC traces; the power LED |
| `stage2_usb.py` | The pair: four merge points and the two coupled runs |
| `stage3_stubs.py` | Vias beside the four data contacts and the two L4 jumpers |
| `stage4_module.py` | The module's support row, EN and 3.3 V, the two keys |
| `stage5_periph.py` | The header runs, each from the module pad nearest its target, and the user LEDs |
| `rework_corner.py` | The repairs made on the first board, each one step: the receptacle turned, the pair and its jumpers drawn again, the parts that moved and their routes, the traces re-bent for clearance |

Long traces are chains of route points (`common.path`), so each passes its
bends exactly: the `turns` argument of `route` is only a guide. The stages
were brought to the final geometry as the repairs were made and were not
re-run from an empty board, and the router does not repeat itself, so the
saved layout (`designs/`, what the viewer and the exporter load) is the
reference, not a rebuild.

`scripts/layout/renumber.py` numbers the designators in reading order;
`scripts/audit_board.py` audits the session's board into
`reports/audit_report.json`; `scripts/layout/dump_copper.py` and
`check_copper.py` are the copper checks it rests on.

Two HTML previews can be made, and they show different things.
`scripts/layout/render_board_html.py` draws the session's own state (routes,
pads by net, courtyards, keepouts): the design. `scripts/layout/render_gerber_html.py`
draws the exported packet's files instead — the four copper layers painted in
Gerber's own dark/clear order with the pours filled in, the mask openings, both
legends and every drill punched through — so what it shows is what a fab would
build. Both write one self-contained `board.html` (`/board.html` is ignored by
git).

### What the session's router does

Found while routing this board, in JITX 4.6; all are worked around in the
scripts:

- A refused route stays in the design as an unrealized object with a sketch
  of the straight line, holding its control points, and that sketch blocks
  the next attempt in the same corridor. Delete the unrealized routes first,
  then the control points left without one.
- Filled pour counts as an obstacle: a route asked for after the pour has
  filled where it must run is refused. Hold the pour off with a temporary
  `KeepOut(..., pour=True)` region, route, delete the region.
- A route will not end on some pads (the CC pull-downs': "not connectable")
  nor on a control point. `route_point` works from a pad or a control point,
  and asked for a position where a control point exists it joins that point.
  So a chain is closed from the end that is not a pad.
- A route is drawn only while its connection is open. Between two points
  already joined, even through a plane, the request "makes 0 routes" and
  may log "Internal topology error: code 5". To add a redundant trace, break
  the other connection first, route, then restore it.
- A via made from a pad follows that pad when its part moves, its stub with
  it, so a script that moves a part and then makes the via again leaves two.
- The net the runtime reports for a trace cannot be trusted: it labels both
  lines of a pair D+, and after a re-capture or a change under the session
  it reports none at all. `check_copper.py` joins copper by geometry and
  takes a trace's net from the pads it touches.
- `scripts/layout/summary.py` is a launcher that calls `design exec` itself:
  run it directly. Sent through `design exec` it deadlocks, and killing the
  client mid-request kills the session. A script that fails is reported and
  the session carries on.
- Paths and objects differ between queries: a component reads
  `circuit.usb.conn` in one session and `<design>.circuit.usb.conn` in
  another (match on the suffix), and an object reached by walking
  attributes may lack the runtime id that a route needs; objects from
  `rd.query(Port)` and `rd.query(Pad)` have it.
- An export rewrites the design under the session, and the audit then counts
  routes without a net: restart the session before auditing again.

## 8. Verification

Two gates, both on the board as exported.

`scripts/audit_board.py`, in a design session, writes
`reports/audit_report.json` with five gates:

| Gate | Result |
|---|---|
| Airwires | 0: all 25 nets' pads on one piece of copper with the planes; no short |
| DRC | 0: no open runtime issue; no clearance violation at 0.2 mm outside the pair (closest 0.195 mm); no copper within 0.254 mm of any of 98 holes; the closest via to a via 0.43 mm and to a pad's hole 0.73 mm; copper at least 0.30 mm from the edge; no via in a via-free band; the receptacle mating 1.01 mm off the right edge, every land on the board; no courtyard overlap; no blocked route; no floating pour piece; 2.12 mm (B row) and 6.45 / 6.27 mm (A row) between the ESD array and the receptacle |
| SI | Both runtime constraints satisfied; skew 0.988 ps (B row, 0.983 ps geometric) and 0.821 ps (A row) against 10 ps |
| Parts | 31 placed, no `IDEAL-` part, every part on its floorplan position, every header pin on its printed net |
| Designators | Every placed part named once, on the board |

`scripts/gerber/check_packet.py`, on the extracted packet, writes
`reports/gerber_report.json` with seven checks read from the Gerber and
drill files, against JLCPCB's published capabilities:

| Check | Result |
|---|---|
| Hole spacing | 0 violations (pad holes 0.45 mm apart, via holes 0.20 mm) |
| Copper to edge | 0.31 mm on both outer layers, nothing outside the outline |
| Mask dams | 0 openings less than 0.10 mm apart; the receptacle's lands have 0.12 mm |
| Mask over copper | 0 openings within 0.09 mm of another net's copper |
| Legend | No stroke under 0.15 mm; nothing over a mask opening; nothing off the board |
| Designators | 31 of 31 printed on their side, each at least 0.198 mm from any other legend |
| Mating | The receptacle's face 1.06 mm past the edge, its pins on the board |

Inside the pair, 22 gaps are under the 0.2 mm rule: the pair's own 0.09 mm
spacing where it is coupled (0.0865 to 0.09 mm as routed), and uncoupled
legs by the module's pads and at the vias that the router set 0.19 mm apart.
The pair's structure allows 0.09 mm between its lines and the fab floor is
0.09 mm.

The board was closed and reopened from its saved state after every change
to its sources, and audited each time: the numbers above are what every
run since the last routing change has read. The last two exports, made
across the final source changes, differ in no Gerber layer.

## 9. Trade-offs, deviations and open points

1. **D-01, the receptacle's land pattern.** The brief calls for "16 x 0.50 mm
   signal pads". The HRO TYPE-C-31-M-12 has 16 contacts but its drawing lays
   out 12 pads: eight 0.30 mm signal pads and four 0.60 mm pads that merge
   the paired contacts (A1/B12, A4/B9, B4/A9, B1/A12), plus four shell slots
   and two non-plated peg holes. The board uses the catalogue footprint as
   published: the paired contacts are soldered on their merged pads, which is
   the manufacturer's recommended layout.
2. **The A-row jumpers reference the 3.3 V plane.** They are on L4, over L3,
   not over the ground plane; each costs two vias. The constrained path,
   module pin to the B-row contacts, stays on L1 over ground.
3. **The regulator's thermal limit.** The AP2112K in SOT-25 dissipates
   (VIN - 3.3 V) x I at 184 C/W with no heatsink (its datasheet, DS39724),
   and its junction may reach 150 C. With about 1.4 V across it (5 V less
   the fuse and the connector) that is a sustained 0.48 A in a 25 C room
   and 0.35 A at 60 C ambient: the module's 0.5 A transmit peak is at the
   limit at room temperature and is short, but a load that averages much
   over 0.3 A in a warm enclosure needs a regulator in a larger package.
4. **The top ground pour is in two pieces.** The pair's run, the header runs
   and the keepouts divide L1; the pieces meet through L2.
5. **Nine vias sit in the module's thermal pad**, which JLCPCB treats as a
   via-in-pad job (see `production/placement-review.md`). All 70 vias are
   tented: the only mask openings on the board are the 144 lands on top and
   the 22 header pins and shell slots on the bottom.
6. **Thickness.** The stackup models 1.55 mm with soldermask; JLCPCB's form
   offers 1.6 mm for this build.
7. **No drill map** in the packet: the exporter does not make one yet.
8. **Package names.** Fourteen footprints carry their catalogue package
   names, so JLCPCB will ask to confirm the packages.
9. **The pin names nearest a header touch its outline** in places (47 legend
   lines of a part's own outline lie within 0.15 mm of that part's own
   lands, the closest 0.045 mm): the catalogue footprints draw them so. They
   are counted in the packet report, not failed.
10. **USB at full speed only.** The ESP32-S3's native USB is 12 Mbit/s; the
    pair is laid out as 90 ohm because the brief asks for it.
11. **The BOOT key has no external pull-up**: IO0's internal one holds it
    high, as Espressif's own reference circuit has it.
12. **Not ordered.** Nothing was uploaded; the placement preview, the
    surface finish and the through-hole mounting are the user's to confirm.

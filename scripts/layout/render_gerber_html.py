#!/usr/bin/env python3
"""Render the *fabricated* board — the exported Gerber packet — as one HTML page.

``scripts/layout/render_board_html.py`` draws the design's own state (routes,
pads, courtyards) and so has no drills, no solder mask and no legend. This
reads what the fab reads instead: every layer of the exported packet, parsed
with ``scripts/gerber/rs274x.py``, painted the way the files paint it (dark
regions and flashes less the clear polarity), with the drill files punched
through the copper.

    .venv/Scripts/python.exe scripts/layout/render_gerber_html.py \
        [packet folder or -gerber.zip] [out.html]

``production/`` holds the zip; it is unpacked into ``.scratch/gerber_render``
first. The result is self-contained: one inline SVG, no network.
"""

from __future__ import annotations

import colorsys
import json
import shutil
import sys
import zipfile
from collections import defaultdict
from datetime import datetime
from html import escape
from pathlib import Path
from string import Template
from typing import cast

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "gerber"))

import rs274x  # noqa: E402  # pyright: ignore[reportMissingImports]
from shapely.geometry import MultiPolygon, Polygon  # noqa: E402
from shapely.geometry.base import BaseGeometry  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

# Board frame is centred on the origin, y up. SVG y points down, so every
# coordinate emitted below is (x, -y).
VIEW = (-36.0, -20.0, 71.0, 40.0)
BOARD_BG = "#0d1117"
SUBSTRATE = "#0e2a1d"
BOARD_EDGE = "#e6edf3"
GRID = "#1c2533"

# id, label, swatch, visible, suffix, fill opacity of a pour region on it
LAYERS = (
    ("layer-3", "L4 Bottom", "#42a5f5", False, ".GBL", 0.30),
    ("layer-2", "L3 3V3", "#1e88e5", False, ".G3L", 0.24),
    ("layer-1", "L2 GND", "#2e7d32", False, ".G2L", 0.24),
    ("layer-0", "L1 Top", "#ef5350", True, ".GTL", 0.30),
)

NET_COLORS = {
    "GND": "#7fa88c",
    "P3V3": "#ef5350",
    "VBUS": "#ff7043",
    "VIN": "#ff8a65",
    "USB_DP": "#42a5f5",
    "USB_DM": "#26c6da",
    "CC1": "#ab47bc",
    "CC2": "#ba68c8",
    "PWR_A": "#ffee58",
}
# Everything else takes a hue from the golden angle, so neighbouring nets stay
# apart without a hand-kept table.

SIMPLIFY = 0.008
"""Geometry is thinned to this many mm for drawing: a fifth of the finest
copper, so no shape changes character."""

MIN_AREA = 0.004
"""Dropped polygons below this many mm^2 would be a pixel or less."""


def net_colors(nets) -> dict[str, str]:
    """A colour per net: the hand-kept ones, then a hue per name."""
    out = {}
    for net in sorted(n for n in nets if n not in NET_COLORS):
        hue = (len(out) * 0.618033988749895) % 1.0
        r, g, b = colorsys.hsv_to_rgb(hue, 0.55, 0.92)
        out[net] = f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"
    out.update(NET_COLORS)
    return out


def polygons(geom: BaseGeometry) -> list[Polygon]:
    """Every polygon of a geometry, flattened."""
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, (MultiPolygon,)) or geom.geom_type == "GeometryCollection":
        out: list[Polygon] = []
        for part in geom.geoms:  # type: ignore[attr-defined]
            out.extend(polygons(part))
        return out
    return []


def rings(geom: BaseGeometry) -> str:
    """A geometry as one even-odd SVG path, holes and all, y flipped."""
    parts: list[str] = []
    for polygon in polygons(geom):
        if polygon.area < MIN_AREA:
            polygon = polygon.buffer(0)
            if polygon.is_empty or polygon.area < MIN_AREA:
                continue
        thin = cast(Polygon, polygon.simplify(SIMPLIFY, preserve_topology=True))
        for ring in (thin.exterior, *thin.interiors):
            points = list(ring.coords)
            if len(points) < 4:
                continue
            body = " L ".join(f"{x:.2f} {-y:.2f}" for x, y in points)
            parts.append(f"M {body} Z")
    return " ".join(parts)


def read_folder(packet: Path) -> Path:
    """Unpack a packet zip next to the project and return the folder."""
    if packet.is_dir():
        return packet
    target = ROOT / ".scratch" / "gerber_render"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    with zipfile.ZipFile(packet) as archive:
        archive.extractall(target)
    return target


def find(folder: Path, suffix: str) -> Path | None:
    for path in sorted(folder.iterdir()):
        if path.name.upper().endswith(suffix.upper()):
            return path
    return None


def layer_svg(
    layer_id: str, gerber: rs274x.Gerber, colors: dict[str, str], visible: bool, pour_opacity: float
) -> tuple[str, dict]:
    """One copper layer, painted in file order.

    A clear object erases only what was drawn before it, so the layer is
    replayed object by object: pours and strokes accumulate per net, and a
    clear is subtracted from everything recorded so far. Subtracting every
    clear from every net at once would wipe the pads the pour was cut around.
    """
    pours: dict[str, BaseGeometry] = {}
    marks: dict[str, BaseGeometry] = {}

    def add(store: dict[str, BaseGeometry], net: str, geom: BaseGeometry) -> None:
        previous = store.get(net)
        store[net] = geom if previous is None else unary_union([previous, geom])

    for obj in gerber.objects:
        if obj.geom.is_empty:
            continue
        if obj.polarity == "D":
            add(pours if obj.kind == "region" else marks, obj.net or "", obj.geom)
            continue
        for store in (pours, marks):
            for net, shape in list(store.items()):
                if shape.intersects(obj.geom):
                    store[net] = shape.difference(obj.geom)

    style = "" if visible else ' style="display:none"'
    svg = [f'<g id="{layer_id}"{style} data-kind="copper">']
    stats = {"regions": 0, "marks": 0, "nets": set()}
    for net in sorted(set(pours) | set(marks)):
        color = colors.get(net, "#9e9e9e")
        if net in pours:
            path = rings(pours[net])
            if path:
                stats["regions"] += 1
                stats["nets"].add(net)
                svg.append(
                    f'<path d="{path}" fill="{color}" fill-opacity="{pour_opacity:.2f}" '
                    'fill-rule="evenodd" stroke="none">'
                    f"<title>pour — {escape(net or 'no net')}</title></path>"
                )
        if net in marks:
            path = rings(marks[net])
            if path:
                stats["marks"] += 1
                stats["nets"].add(net)
                svg.append(
                    f'<path d="{path}" fill="{color}" fill-opacity="0.85" '
                    'fill-rule="evenodd" stroke="none">'
                    f"<title>copper — {escape(net or 'no net')}</title></path>"
                )
    svg.append("</g>")
    return "\n".join(svg), stats


def silk_svg(group: str, gerber: rs274x.Gerber, color: str, visible: bool) -> tuple[str, int]:
    """Legend: strokes at their own width, regions filled."""
    style = "" if visible else ' style="display:none"'
    svg = [f'<g id="{group}"{style}>']
    strokes = 0
    for obj in gerber.objects:
        if obj.polarity != "D" or obj.geom.is_empty:
            continue
        if obj.kind == "draw" and obj.path is not None:
            points = list(obj.path.coords)
            body = " L ".join(f"{x:.2f} {-y:.2f}" for x, y in points)
            width = max(float(obj.width or 0.15), 0.12)
            svg.append(
                f'<path d="M {body}" fill="none" stroke="{color}" stroke-width="{width:.3f}" '
                'stroke-linecap="round" stroke-linejoin="round"/>'
            )
            strokes += 1
        else:
            path = rings(obj.geom)
            if path:
                svg.append(f'<path d="{path}" fill="{color}" fill-rule="evenodd" stroke="none"/>')
                strokes += 1
    svg.append("</g>")
    return "\n".join(svg), strokes


def mask_svg(gerber: rs274x.Gerber) -> tuple[str, int]:
    """Mask openings, drawn as the pale windows they are."""
    svg = ['<g id="mask" style="display:none">']
    count = 0
    for obj in gerber.objects:
        if obj.polarity != "D" or obj.geom.is_empty:
            continue
        path = rings(obj.geom)
        if path:
            svg.append(
                f'<path d="{path}" fill="#cfd8dc" fill-opacity="0.16" '
                f'fill-rule="evenodd" stroke="#cfd8dc" stroke-opacity="0.28" '
                'stroke-width="0.03"/>'
            )
            count += 1
    svg.append("</g>")
    return "\n".join(svg), count


def drills_svg(holes: list[rs274x.Hole]) -> str:
    """Every hole, punched through whatever is under it."""
    svg = ['<g id="drills">']
    for hole in holes:
        x, y = hole.centre
        if hole.end is None:
            svg.append(
                f'<circle cx="{x:.3f}" cy="{-y:.3f}" r="{hole.diameter / 2:.3f}" '
                f'fill="{BOARD_BG}" stroke="#0b0f14" stroke-width="0.02">'
                f"<title>hole {'plated' if hole.plated else 'not plated'} "
                f"{hole.diameter:.2f} mm</title></circle>"
            )
        else:
            ex, ey = hole.end
            svg.append(
                f'<path d="M {x:.3f} {-y:.3f} L {ex:.3f} {-ey:.3f}" fill="none" '
                f'stroke="{BOARD_BG}" stroke-width="{hole.diameter:.3f}" stroke-linecap="round">'
                f"<title>slot {hole.diameter:.2f} mm</title></path>"
            )
    svg.append("</g>")
    return "\n".join(svg)


def board_path(folder: Path) -> tuple[str, float]:
    """The routed outline as a filled polygon, and the board's area."""
    path = find(folder, ".GKO")
    if path is None:
        return "", 0.0
    coords: list[tuple[float, float]] = []
    for stroke in rs274x.Gerber(str(path)).strokes():
        assert stroke.path is not None
        coords.extend(
            point
            for point in stroke.path.coords
            if not coords or (abs(point[0] - coords[-1][0]) + abs(point[1] - coords[-1][1])) > 1e-9
        )
    board = Polygon(coords).buffer(0)
    return rings(board), board.area


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    packet = Path(args[0]) if args else ROOT / "production"
    if packet.is_dir() and not list(packet.glob("*.zip")):
        folder = packet
    elif packet.is_dir():
        folder = read_folder(sorted(packet.glob("*gerber.zip"))[0])
    else:
        folder = read_folder(packet)
    out_path = Path(args[1]) if len(args) > 1 else ROOT / "board.html"

    layer_files = []
    for layer in LAYERS:
        path = find(folder, layer[4])
        if path is None:
            raise SystemExit(f"missing {layer[4]} in {folder}")
        layer_files.append((layer, rs274x.Gerber(str(path))))

    nets = {obj.net for _, g in layer_files for obj in g.objects if obj.net}
    colors = net_colors(nets)

    svg: list[str] = []
    x, y, w, h = VIEW
    svg.append(
        f'<svg id="board" viewBox="{x} {y} {w} {h}" '
        'preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg">'
    )
    svg.append('<g id="grid">')
    for gx in range(-25, 26, 5):
        svg.append(
            f'<line x1="{gx}" y1="-17.5" x2="{gx}" y2="17.5" stroke="{GRID}" stroke-width="0.05"/>'
        )
    for gy in range(-15, 16, 5):
        svg.append(
            f'<line x1="-27.5" y1="{-gy}" x2="27.5" y2="{-gy}" '
            f'stroke="{GRID}" stroke-width="0.05"/>'
        )
    svg.append("</g>")

    outline, area = board_path(folder)
    svg.append(f'<path d="{outline}" fill="{SUBSTRATE}" stroke="none"/>')

    totals = defaultdict(int)
    for (layer_id, name, _color, visible, _suffix, opacity), gerber in layer_files:
        body, stats = layer_svg(layer_id, gerber, colors, visible, opacity)
        svg.append(body)
        totals["pours"] += stats["regions"]
        totals["copper"] += stats["marks"]
        print(f"  {name}: {stats['regions']} pour shapes, {stats['marks']} stroke/flash groups")

    # The mask windows sit over the copper and under the legend, as on the
    # board; the drills go through all three.
    mask_top, mask_count = mask_svg(rs274x.Gerber(str(find(folder, ".GTS"))))
    svg.append(mask_top)

    silk_top, strokes_top = silk_svg(
        "silk-top", rs274x.Gerber(str(find(folder, ".GTO"))), "#e6edf3", True
    )
    svg.append(silk_top)
    bottom = find(folder, ".GBO")
    if bottom is not None:
        silk_bottom, strokes_bottom = silk_svg(
            "silk-bot", rs274x.Gerber(str(bottom)), "#9fb3c8", False
        )
        svg.append(silk_bottom)
        totals["silk_bottom"] = strokes_bottom
    else:
        totals["silk_bottom"] = 0

    plated = rs274x.read_drill(str(find(folder, "-PTH.XLN")), plated=True)
    unplated = rs274x.read_drill(str(find(folder, "-NPTH.XLN")), plated=False)
    svg.append(drills_svg(plated + unplated))

    svg.append(f'<path d="{outline}" fill="none" stroke="{BOARD_EDGE}" stroke-width="0.14"/>')
    svg.append("</svg>")

    component_count = len({o.component for _, g in layer_files for o in g.objects if o.component})
    stats_line = (
        f"<b>{area:.0f} mm&sup2;</b> board &middot; "
        f"<b>{component_count}</b> parts &middot; "
        f"<b>{len(nets)}</b> nets &middot; "
        f"<b>{len(plated)}</b> plated + <b>{len(unplated)}</b> plain holes &middot; "
        f"<b>{strokes_top}</b> legend strokes &middot; "
        f"<b>{mask_count}</b> mask openings"
    )
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")

    controls = ['<div class="group"><div class="group-title">Copper layers</div>']
    for layer_id, name, color, visible, _suffix, _op in LAYERS:
        checked = " checked" if visible else ""
        controls.append(
            f'<label><input type="checkbox" data-group="{layer_id}"{checked}>'
            f'<span class="swatch" style="background:{color}"></span>{name}</label>'
        )
    controls.append("</div>")
    controls.append(
        '<div class="group"><div class="group-title">Overlays</div>'
        '<label><input type="checkbox" data-group="silk-top" checked>'
        '<span class="swatch" style="background:#e6edf3"></span>Legend top</label>'
        '<label><input type="checkbox" data-group="silk-bot">'
        '<span class="swatch" style="background:#9fb3c8"></span>Legend bottom</label>'
        '<label><input type="checkbox" data-group="mask">'
        '<span class="swatch" style="background:#cfd8dc"></span>Mask openings</label>'
        '<label><input type="checkbox" data-group="drills" checked>'
        '<span class="swatch" '
        'style="background:#0d1117;border:1px solid #30363d"></span>Drills</label>'
        "</div>"
    )

    template = Template(
        """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ESP32-S3 Node — fabricated board</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; background: $bg; color: #c9d1d9;
         font: 13px/1.45 "Segoe UI", system-ui, sans-serif; }
  header { padding: 12px 18px; border-bottom: 1px solid #21262d;
           display: flex; flex-wrap: wrap; gap: 6px 24px; align-items: baseline; }
  header h1 { font-size: 16px; margin: 0; color: #e6edf3; font-weight: 600; }
  header .stats { color: #8b949e; }
  header .source { margin-left: auto; color: #6e7681; font-size: 11px; }
  main { display: flex; height: calc(100vh - 57px); }
  aside { width: 220px; flex: none; padding: 14px 14px 20px;
          border-right: 1px solid #21262d; overflow: auto; }
  aside .group { margin-bottom: 18px; }
  aside .group-title { text-transform: uppercase; letter-spacing: .08em;
          font-size: 10px; color: #8b949e; margin-bottom: 6px; }
  aside label { display: flex; align-items: center; gap: 7px;
          padding: 3px 0; cursor: pointer; user-select: none; }
  aside input { accent-color: #58a6ff; }
  .swatch { width: 11px; height: 11px; border-radius: 2px;
            display: inline-block; flex: none; }
  aside button { width: 100%; margin-top: 4px; padding: 5px 8px;
          background: #21262d; color: #c9d1d9; border: 1px solid #30363d;
          border-radius: 5px; cursor: pointer; }
  aside button:hover { background: #30363d; }
  .canvas { flex: 1; min-width: 0; background: $bg; }
  svg { width: 100%; height: 100%; display: block; cursor: grab;
        touch-action: none; }
  svg:active { cursor: grabbing; }
  .hint { color: #6e7681; font-size: 11px; margin-top: 10px; }
</style>
</head>
<body>
<header>
  <h1>ESP32-S3 USB-C Node — fabricated board (Gerber)</h1>
  <span class="stats">$stats</span>
  <span class="source">generated $generated from the exported packet</span>
</header>
<main>
  <aside>
    $controls
    <button id="reset" type="button">Reset view</button>
    <div class="hint">Drag to pan, wheel to zoom. Hover copper for its net.
    Top view, y up.</div>
  </aside>
  <div class="canvas">
    $svg
  </div>
</main>
<script>
  const svg = document.getElementById('board');
  const initial = { x: $vx, y: $vy, w: $vw, h: $vh };
  let view = { ...initial };

  function applyView() {
    svg.setAttribute('viewBox', view.x + ' ' + view.y + ' ' + view.w + ' ' + view.h);
  }

  function toSvg(clientX, clientY) {
    const point = svg.createSVGPoint();
    point.x = clientX;
    point.y = clientY;
    return point.matrixTransform(svg.getScreenCTM().inverse());
  }

  svg.addEventListener('wheel', (event) => {
    event.preventDefault();
    const factor = event.deltaY < 0 ? 0.85 : 1.18;
    const p = toSvg(event.clientX, event.clientY);
    view.x = p.x - (p.x - view.x) * factor;
    view.y = p.y - (p.y - view.y) * factor;
    view.w *= factor;
    view.h *= factor;
    applyView();
  }, { passive: false });

  let drag = null;
  svg.addEventListener('pointerdown', (event) => {
    drag = { x: event.clientX, y: event.clientY };
    svg.setPointerCapture(event.pointerId);
  });
  svg.addEventListener('pointermove', (event) => {
    if (!drag) return;
    const a = toSvg(drag.x, drag.y);
    const b = toSvg(event.clientX, event.clientY);
    view.x -= b.x - a.x;
    view.y -= b.y - a.y;
    drag = { x: event.clientX, y: event.clientY };
    applyView();
  });
  svg.addEventListener('pointerup', () => { drag = null; });
  svg.addEventListener('pointercancel', () => { drag = null; });

  document.getElementById('reset').addEventListener('click', () => {
    view = { ...initial };
    applyView();
  });

  document.querySelectorAll('input[data-group]').forEach((box) => {
    const group = document.getElementById(box.dataset.group);
    const sync = () => { if (group) group.style.display = box.checked ? '' : 'none'; };
    box.addEventListener('change', sync);
    sync();
  });
</script>
</body>
</html>
"""
    )

    html = template.substitute(
        bg=BOARD_BG,
        stats=stats_line,
        controls="".join(controls),
        svg="\n".join(svg),
        generated=generated,
        vx=VIEW[0],
        vy=VIEW[1],
        vw=VIEW[2],
        vh=VIEW[3],
    )
    out_path.write_text(html, encoding="utf-8")
    print(f"wrote {out_path} ({out_path.stat().st_size:,} bytes)")
    print(json.dumps({k: v for k, v in totals.items()}))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Render the live interactive layout as a self-contained HTML board preview.

Usage (from the project root):

    .venv/Scripts/python.exe scripts/layout/render_board_html.py [output.html]

Reads ``.jitx/interactive-layout/state.json`` (board outline, pads,
courtyards) and ``.jitx/copper.json`` (traces, vias, pours, keepouts), then
writes a single HTML file with an inline SVG. No external assets, no network:
open the file in any browser.

Refresh the inputs first after layout changes:

    .venv/Scripts/jitx.exe design exec <design> scripts/layout/dump_copper.py
    .venv/Scripts/python.exe scripts/layout/summary.py

This draws the design's state, so it has no drills, mask or legend.
``scripts/layout/render_gerber_html.py`` reads the exported packet instead and
draws the board as the fab will build it.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from html import escape
from pathlib import Path
from string import Template

from shapely import wkt

ROOT = Path(__file__).resolve().parents[2]
STATE_PATH = ROOT / ".jitx" / "interactive-layout" / "state.json"
COPPER_PATH = ROOT / ".jitx" / "copper.json"
OUT_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "board.html"

# Board frame is centred on the origin, y up. SVG y points down, so every
# coordinate emitted below is (x, -y).
VIEW = (-36.0, -20.0, 71.0, 40.0)
BOARD_BG = "#0d1117"
BOARD_EDGE = "#e6edf3"
GRID = "#1c2533"
MOUNT_HOLES = ((-24.0, -14.0), (-24.0, 14.0), (24.0, 14.0), (24.0, -14.0))
MOUNT_HOLE_RADIUS = 1.35  # M2.5 clearance, 2.7 mm diameter

LAYERS = (
    (3, "L4 Bottom", "#42a5f5", False),
    (2, "L3 3V3", "#1e88e5", False),
    (1, "L2 GND", "#2e7d32", False),
    (0, "L1 Top", "#ef5350", True),
)

NET_COLORS = {
    "GND": "#90a4ae",
    "P3V3": "#ef5350",
    "VBUS": "#ff7043",
    "VIN": "#ff8a65",
    "USB_DP": "#42a5f5",
    "USB_DM": "#26c6da",
    "CC1": "#ab47bc",
    "CC2": "#ba68c8",
    "PWR_A": "#ffee58",
}
PAD_DEFAULT = "#d4af37"
PLANE_COLORS = {"GND": "#2e7d32", "P3V3": "#1565c0"}


def short_key(key: str) -> str:
    """Trim the long JITX paths to something readable in a tooltip."""
    for prefix in (
        "esp32s3_node.designs.node.Esp32S3Node.circuit.",
        "circuit.",
        "landpattern.landpattern.",
        "landpattern.",
    ):
        key = key.replace(prefix, "")
    return key


def polygon_path(geom) -> str:
    """WKT Polygon/MultiPolygon to an SVG path, y flipped."""
    if geom.geom_type == "Polygon":
        polygons = [geom]
    elif geom.geom_type == "MultiPolygon":
        polygons = list(geom.geoms)
    else:
        return ""
    parts = []
    for polygon in polygons:
        for ring in (polygon.exterior, *polygon.interiors):
            points = list(ring.coords)
            if len(points) < 3:
                continue
            body = " L ".join(f"{x:.3f} {-y:.3f}" for x, y in points)
            parts.append(f"M {body} Z")
    return " ".join(parts)


def line_path(geom) -> str:
    """WKT LineString to an SVG path, y flipped."""
    if geom.geom_type == "LineString":
        points = list(geom.coords)
        return "M " + " L ".join(f"{x:.3f} {-y:.3f}" for x, y in points)
    return ""


def points_path(points) -> str:
    return "M " + " L ".join(f"{x:.3f} {-y:.3f}" for x, y in points)


def build_svg(state: dict, copper: list[dict]) -> tuple[str, int]:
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

    # Copper layers, bottom to top. Each group can be toggled in the sidebar.
    for layer, _name, color, visible in LAYERS:
        display = "" if visible else ' style="display:none"'
        svg.append(f'<g id="layer-{layer}"{display}>')
        for item in copper:
            if item.get("kind") == "pour" and item.get("layer") == layer:
                path = polygon_path(wkt.loads(item["wkt"]))
                if path:
                    pour_color = PLANE_COLORS.get(item.get("net"), color)
                    svg.append(
                        f'<path d="{path}" fill="{pour_color}" fill-opacity="0.12" '
                        'fill-rule="evenodd" stroke="none">'
                        f"<title>plane: {escape(str(item.get('net')))}</title></path>"
                    )
        for item in copper:
            if item.get("kind") != "trace" or item.get("layer") != layer:
                continue
            if "points" in item:
                path = points_path(item["points"])
            else:
                path = line_path(wkt.loads(item["wkt"]))
            if not path:
                continue
            width = float(item.get("width") or 0.2)
            svg.append(
                f'<path d="{path}" fill="none" stroke="{color}" '
                f'stroke-width="{width:.3f}" stroke-linecap="round" '
                f'stroke-linejoin="round"><title>{escape(str(item.get("net")))}'
                f" — {escape(short_key(item.get('key', '')))}</title></path>"
            )
        svg.append("</g>")

    svg.append('<g id="pads">')
    for pad in state.get("pads", []):
        outline = pad.get("outline") or []
        if len(outline) < 3:
            continue
        net = pad.get("net") or "NC"
        path = points_path(outline)
        color = NET_COLORS.get(net, PAD_DEFAULT)
        svg.append(
            f'<path d="{path} Z" fill="{color}" fill-opacity="0.9" '
            'stroke="#10151c" stroke-width="0.04">'
            f"<title>{escape(net)} — {escape(short_key(pad.get('key', '')))}</title>"
            "</path>"
        )
    svg.append("</g>")

    svg.append('<g id="vias">')
    drawn = set()
    for item in copper:
        # A via has one item per layer in the dump, and the stitch grid's
        # vias all share one key: a via is told by its key and its place.
        if item.get("kind") != "via":
            continue
        via = wkt.loads(item["wkt"])
        x0, _, x1, _ = via.bounds
        vx, vy = via.centroid.x, via.centroid.y
        if (item.get("key"), round(vx, 3), round(vy, 3)) in drawn:
            continue
        drawn.add((item.get("key"), round(vx, 3), round(vy, 3)))
        radius = (x1 - x0) / 2
        net = item.get("net") or "—"
        svg.append(
            f'<circle cx="{vx:.3f}" cy="{-vy:.3f}" r="{radius:.3f}" '
            'fill="#b0bec5" fill-opacity="0.9" stroke="#263238" stroke-width="0.03">'
            f"<title>via — {escape(net)}</title></circle>"
        )
    svg.append("</g>")

    svg.append('<g id="keepouts" style="display:none">')
    for item in copper:
        if item.get("kind") != "keepout":
            continue
        path = polygon_path(wkt.loads(item["wkt"]))
        if not path:
            continue
        antenna = "antenna" in item.get("key", "")
        fill = "#4dd0e1" if antenna else "none"
        fill_opacity = "0.06" if antenna else "0"
        svg.append(
            f'<path d="{path}" fill="{fill}" fill-opacity="{fill_opacity}" '
            'stroke="#4dd0e1" stroke-width="0.12" stroke-dasharray="0.5 0.4">'
            f"<title>{escape(short_key(item.get('key', '')))}</title></path>"
        )
    svg.append("</g>")

    svg.append('<g id="courtyards">')
    labels: list[str] = []
    for component in state.get("components", []):
        bounds = component.get("courtyard")
        if not bounds:
            continue
        x0, y0, x1, y1 = bounds
        key = short_key(component.get("key", ""))
        svg.append(
            f'<rect x="{x0:.3f}" y="{-y1:.3f}" width="{x1 - x0:.3f}" '
            f'height="{y1 - y0:.3f}" fill="none" stroke="#ffb74d" '
            'stroke-width="0.08" stroke-dasharray="0.45 0.35">'
            f"<title>{escape(key)} — {escape(str(component.get('mpn')))}</title></rect>"
        )
        labels.append(
            f'<text x="{x0 + 0.25:.3f}" y="{-y1 - 0.3:.3f}" font-size="0.72" '
            f'fill="#ffcc80">{escape(key)}</text>'
        )
    svg.append("</g>")
    svg.append('<g id="labels">' + "".join(labels) + "</g>")

    svg.append('<g id="mount-holes">')
    for hx, hy in MOUNT_HOLES:
        svg.append(
            f'<circle cx="{hx}" cy="{-hy}" r="{MOUNT_HOLE_RADIUS}" '
            f'fill="{BOARD_BG}" stroke="{BOARD_EDGE}" stroke-width="0.1"/>'
        )
    svg.append("</g>")

    board = state.get("board") or []
    if board:
        svg.append(
            f'<path d="{points_path(board)} Z" fill="none" stroke="{BOARD_EDGE}" '
            'stroke-width="0.16"/>'
        )
    svg.append("</svg>")
    return "\n".join(svg), len(state.get("pads", []))


def main() -> None:
    if not STATE_PATH.exists():
        raise SystemExit(f"missing {STATE_PATH}; run scripts/layout/summary.py first")
    if not COPPER_PATH.exists():
        raise SystemExit(f"missing {COPPER_PATH}; run dump_copper.py first")

    state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    copper = json.loads(COPPER_PATH.read_text(encoding="utf-8"))
    svg, pad_count = build_svg(state, copper)

    route_count = len(state.get("routes", []))
    via_count = len(state.get("vias", []))
    pour_count = len(state.get("pours", []))
    component_count = len(state.get("components", []))
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")

    controls = [
        '<div class="group"><div class="group-title">Copper layers</div>',
    ]
    for layer, name, color, visible in LAYERS:
        checked = " checked" if visible else ""
        controls.append(
            f'<label><input type="checkbox" data-group="layer-{layer}"{checked}>'
            f'<span class="swatch" style="background:{color}"></span>{name}</label>'
        )
    controls.append("</div>")
    controls.append(
        '<div class="group"><div class="group-title">Overlays</div>'
        '<label><input type="checkbox" data-group="pads" checked>'
        '<span class="swatch" style="background:#d4af37"></span>Pads (net colors)</label>'
        '<label><input type="checkbox" data-group="vias" checked>'
        '<span class="swatch" style="background:#b0bec5"></span>Vias</label>'
        '<label><input type="checkbox" data-group="courtyards" checked>'
        '<span class="swatch" style="background:#ffb74d"></span>Courtyards</label>'
        '<label><input type="checkbox" data-group="labels" checked>'
        '<span class="swatch" style="background:#ffcc80"></span>Reference labels</label>'
        '<label><input type="checkbox" data-group="keepouts">'
        '<span class="swatch" style="background:#4dd0e1"></span>Keepouts</label>'
        "</div>"
    )
    stats = (
        f"<b>{component_count}</b> components &middot; <b>{route_count}</b> routes "
        f"&middot; <b>{via_count}</b> vias &middot; <b>{pour_count}</b> pours "
        f"&middot; <b>{pad_count}</b> pads &middot; 55 &times; 35 mm"
    )

    template = Template(
        """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ESP32-S3 Node — board preview</title>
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
  <h1>ESP32-S3 USB-C Node — board preview</h1>
  <span class="stats">$stats</span>
  <span class="source">generated $generated from .jitx/state.json + copper.json</span>
</header>
<main>
  <aside>
    $controls
    <button id="reset" type="button">Reset view</button>
    <div class="hint">Drag to pan, wheel to zoom. Hover copper for net names.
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
        stats=stats,
        controls="".join(controls),
        svg=svg,
        generated=generated,
        vx=VIEW[0],
        vy=VIEW[1],
        vw=VIEW[2],
        vh=VIEW[3],
    )
    OUT_PATH.write_text(html, encoding="utf-8")
    print(f"wrote {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()

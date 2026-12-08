"""Dump the board's copper and holes to .jitx/copper.json for offline checks.

`jitx design exec <design> this`: the copper as the exporter sees it (pads, vias,
one polygon per route trace, the copper a control point generates, pour fills)
and every hole, each as a WKT geometry with its layer and the net the runtime
reports for it (a trace also carries its width and centreline).
``check_copper.py`` trusts only the pads' nets; a trace's is kept for its report.

``kind`` is ``pad``, ``via``, ``trace``, ``point``, ``pour`` or ``hole``. A via
has one item per layer it spans and one hole, all under one ``key``; a pad's
hole sits under its key with ``.cutout``. A hole's ``plated`` says whether a
pad or a via owns it; the rest are board cutouts on no net.
"""

import json
from pathlib import Path

from jitx.circuit import Route
from jitx.controlpoint import ControlPoint
from jitx.copper import Copper, Pour
from jitx.feature import Cutout
from jitx.landpattern import Pad
from jitx.shapes.primitive import discretize
from jitx.via import Via

KINDS = ((Pad, "pad"), (Via, "via"), (Route, "trace"), (ControlPoint, "point"), (Pour, "pour"))


def collect(rd) -> list[dict]:
    def net_of(obj):
        net = rd.nets.find(obj)
        return None if net is None else net.name

    def short(path) -> str:
        text = str(path)
        return (
            text[len("esp32s3_node.designs.node.Esp32S3Node.circuit.") :]
            if text.startswith("esp32s3_node")
            else text
        )

    kinds = {}
    widths = {}
    lines = {}
    owner_nets = {}
    for cls, kind in KINDS:
        for trace, obj in rd.query(cls):
            if trace.transform is None:
                continue
            path = str(trace.path)
            kinds.setdefault(path, kind)
            if kind in ("pad", "via"):
                owner_nets[path] = net_of(obj)
            for rt in getattr(obj, "traces", None) or []:
                for s in rt.shapes:
                    width = getattr(s.geometry, "width", None)
                    if width is not None:
                        widths[id(s)] = float(width)
                        placed = trace.transform * s
                        lines[id(s)] = [
                            list(map(float, placed.transform * p))
                            for p in discretize(s.geometry.elements, tolerance=1e-4)
                        ]

    items = []
    for trace, cutout in rd.query(Cutout):
        if trace.transform is None:
            continue
        path = str(trace.path)
        owner = path[: -len(".cutout")] if path.endswith(".cutout") else path
        geom = (trace.transform * cutout.shape).to_shapely().g
        items.append(
            {
                "kind": "hole",
                "layer": None,
                "net": owner_nets.get(owner),
                "key": short(path),
                "wkt": geom.wkt,
                "plated": owner in owner_nets,
            }
        )
    for trace, cu in rd.query(Copper):
        if trace.transform is None:
            continue
        geom = (trace.transform * cu.shape).to_shapely().g
        item = {
            "kind": kinds.get(str(trace.path), "other"),
            "layer": rd.layers.normalize(cu.layer),
            "net": net_of(cu),
            "key": short(trace.path),
            "wkt": geom.wkt,
        }
        if id(cu.shape) in widths:
            item["width"] = widths[id(cu.shape)]
            item["points"] = lines[id(cu.shape)]
        items.append(item)
    return items


def main(rd) -> dict:
    items = collect(rd)
    Path(".jitx/copper.json").write_text(json.dumps(items))
    per_kind: dict[str, int] = {}
    for item in items:
        per_kind[item["kind"]] = per_kind.get(item["kind"], 0) + 1
    return {"items": len(items), "per_kind": per_kind}

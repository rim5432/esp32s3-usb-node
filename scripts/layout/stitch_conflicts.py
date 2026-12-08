"""Offline: stitch vias that sit too close to a pad of another net.

Reads the skill report's state.json and writes .jitx/stitch_conflicts.json
with the positions of the offending stitch vias, for fix_stitches.py to
delete in the session.
"""

import json
import sys
from pathlib import Path

from shapely.geometry import Point, Polygon

CLEARANCE = 0.2
VIA_RADIUS = 0.225

state = json.load(open(sys.argv[1], encoding="utf-8"))
pads = [p for p in state["pads"] if p["placed"] and len(p["outline"]) >= 3]
polys = [(p["net"], Polygon(p["outline"]).buffer(0)) for p in pads]
bad = []
for via in state["vias"]:
    if "stitches" not in via["key"]:
        continue
    x, y = via["pos"]
    point = Point(x, y)
    for net, poly in polys:
        if net == via["net"]:
            continue
        gap = point.distance(poly) - VIA_RADIUS
        if gap < CLEARANCE - 1e-6:
            bad.append({"pos": [round(x, 3), round(y, 3)], "net": net, "gap": round(gap, 3)})
            break
Path(".jitx/stitch_conflicts.json").write_text(json.dumps(bad, indent=1))
print(f"stitch vias: {sum('stitches' in v['key'] for v in state['vias'])}, conflicting: {len(bad)}")
for b in bad:
    print("  ", b)

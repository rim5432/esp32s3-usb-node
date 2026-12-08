"""Dump each component's pads in the component's own frame, from state.json."""

import json
import math
import sys
from collections import defaultdict

state = json.load(open(sys.argv[1], encoding="utf-8"))
comps = {c["key"]: c for c in state["components"]}
by_comp = defaultdict(list)
for pad in state["pads"]:
    key = pad["key"]
    # key: "<owner>.landpattern...pN"
    parts = key.split(".landpattern")[0]
    by_comp[parts].append(pad)
want = sys.argv[2:] or sorted(by_comp)
for key in want:
    if key not in comps:
        continue
    c = comps[key]
    px, py, rot = c["placement"][:3]
    a = math.radians(rot)
    print(f"== {key} | {c['mpn']} | at ({px:.3f},{py:.3f}) rot {rot} | court {c['courtyard_size']}")
    for pad in sorted(by_comp[key], key=lambda p: p["key"]):
        dx, dy = pad["pos"][0] - px, pad["pos"][1] - py
        # inverse-rotate into the component frame
        lx = dx * math.cos(a) + dy * math.sin(a)
        ly = -dx * math.sin(a) + dy * math.cos(a)
        ox = [p[0] for p in pad["outline"]]
        oy = [p[1] for p in pad["outline"]]
        w = max(ox) - min(ox)
        h = max(oy) - min(oy)
        # size in the component frame
        corners = [(x - px, y - py) for x, y in pad["outline"]]
        cx = [x * math.cos(a) + y * math.sin(a) for x, y in corners]
        cy = [-x * math.sin(a) + y * math.cos(a) for x, y in corners]
        sw, sh = max(cx) - min(cx), max(cy) - min(cy)
        print(
            f"   {pad['key'].split('.')[-1]:>5} ({lx:7.3f},{ly:7.3f})"
            f" size {sw:.3f}x{sh:.3f} net={pad['net']}"
        )

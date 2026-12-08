"""Offline: list traces of the given nets from .jitx/copper.json with length."""

import json
import sys
from itertools import pairwise
from math import dist

items = json.load(open(".jitx/copper.json", encoding="utf-8"))
nets = set(sys.argv[1:]) or {"USB_DP", "USB_DM"}
for it in items:
    if it["kind"] == "trace" and it["net"] in nets:
        pts = it.get("points")
        layer, net, key = it["layer"] + 1, it["net"], it["key"][-28:]
        if not pts:
            print(f"L{layer} {net} POLYGON {key}")
            continue
        length = sum(dist(a, b) for a, b in pairwise(pts))
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        start, end = (pts[0][0], pts[0][1]), (pts[-1][0], pts[-1][1])
        print(
            f"L{layer} {net:<8} w={it['width']:.3f} len={length:.2f}"
            f" x[{min(xs):.2f},{max(xs):.2f}] y[{min(ys):.2f},{max(ys):.2f}]"
            f" ({start[0]:.2f},{start[1]:.2f})->({end[0]:.2f},{end[1]:.2f}) n={len(pts)}"
        )

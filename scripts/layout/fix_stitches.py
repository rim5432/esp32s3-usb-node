"""Delete the stitch vias listed in .jitx/stitch_conflicts.json. `jitx design exec`."""

import json
from pathlib import Path

from jitx.via import Via


def main(rd) -> dict:
    wanted = {
        (round(b["pos"][0], 2), round(b["pos"][1], 2))
        for b in json.loads(Path(".jitx/stitch_conflicts.json").read_text())
    }
    doomed = []
    for trace, via in rd.query(Via):
        if "stitches" not in str(trace.path):
            continue
        x, y = trace.transform * via.transform * (0.0, 0.0)
        if (round(x, 2), round(y, 2)) in wanted:
            doomed.append(via)
    if doomed:
        rd.layout.delete(*doomed)
    ok = rd.layout.sync(timeout=30)
    return {"deleted": len(doomed), "synced": ok}

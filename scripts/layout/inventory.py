"""List what kinds of object sit under which path, with a sample position each.

`jitx design exec <design> scripts/layout/inventory.py`
"""

from collections import Counter

from common import placed
from jitx.circuit import Route
from jitx.controlpoint import ControlPoint
from jitx.feature import KeepOut
from jitx.landpattern import Pad
from jitx.proxy import typeof
from jitx.via import Via


def main(rd) -> dict:
    out = {}
    for kind in (Route, ControlPoint, Via, KeepOut):
        patterns = Counter()
        samples = {}
        for trace, obj in rd.query(kind):
            path = str(trace.path)
            here = placed(trace, obj) if kind is not KeepOut else None
            key = (
                kind.__name__,
                typeof(obj).__name__ if kind is ControlPoint else "",
                "session" if ("_Capture__link" in path or "_Links__session" in path) else "design",
                "stitch" if "stitches" in path else "",
            )
            patterns[key] += 1
            samples.setdefault(
                key, (path[-70:], None if here is None else [round(c, 2) for c in here])
            )
        out[kind.__name__] = {
            "patterns": {str(k): v for k, v in patterns.items()},
            "samples": {str(k): v for k, v in samples.items()},
        }
    out["pads"] = sum(1 for _ in rd.query(Pad))
    return out

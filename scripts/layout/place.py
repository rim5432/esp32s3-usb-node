"""Place every part at its floorplan position. `jitx design exec <design> this`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from floorplan import PLACEMENTS
from jitx.layerindex import Side


def lookup(root, dotted: str):
    """Walk a dotted attribute path from the design's circuit."""
    obj = root.circuit
    for part in dotted.split("."):
        obj = obj[int(part)] if part.isdigit() else getattr(obj, part)
    return obj


def main(rd) -> dict:
    placed = []
    with rd.layout.batch() as b:
        for key, (x, y, rot) in PLACEMENTS.items():
            b.place(lookup(rd.root, key), (x, y), rot, on=Side.Top)
            placed.append(key)
    ok = rd.layout.sync(timeout=60)
    return {"placed": len(placed), "synced": ok}

"""Delete every route, via and control point made in the session. `jitx design exec`."""

from jitx.circuit import Route
from jitx.controlpoint import ControlPoint
from jitx.via import Via


def main(rd) -> dict:
    doomed = []
    for kind in (Route, Via, ControlPoint):
        for trace, obj in rd.query(kind):
            if "_Links__session" in str(trace.path):
                doomed.append(obj)
    deleted = 0
    while doomed:
        rd.layout.delete(*doomed[:20])
        doomed = doomed[20:]
        deleted += 1
    rd.layout.sync(timeout=60)
    return {"batches": deleted}

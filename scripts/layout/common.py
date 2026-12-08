"""Shared helpers for the session scripts (run through `jitx design exec`)."""

import re

from jitx.circuit import Route
from jitx.controlpoint import ControlPoint
from jitx.landpattern import Pad
from jitx.net import Port
from jitx.run.layout import RequestRejected
from jitx.via import Via
from jitxlib.jlcpcb import JLC04161H_1080

VIA = JLC04161H_1080.StdViaPreferred
"""0.45 mm pad on a 0.3 mm drill: JLCPCB's standard via, no extra cost."""

TOP = 0
BOTTOM = -1


def path(L, start, layer: int, *stops, end=None, width: float | None = None):
    """Route from ``start`` through fixed bend points to ``end``.

    Each stop becomes a route point, so the route passes it exactly (the
    ``turns`` argument of ``route`` is only a guide). ``width`` applies to
    every leg. Returns the pending route to ``end``, or the last control
    point when ``end`` is None.
    """
    kw = {} if width is None else {"width": width}
    current = start
    for stop in stops:
        current = L.route_point(current, stop, layer, **kw).control_point
    if end is None:
        return current
    return L.route(current, end, layer, **kw)


def lookup(root, dotted: str):
    """Walk a dotted attribute path from the design's circuit (digits index)."""
    obj = root.circuit
    for part in dotted.split("."):
        index = re.fullmatch(r"(\w+)\[(\d+)\]", part)
        if index:
            obj = getattr(obj, index.group(1))[int(index.group(2))]
        else:
            obj = obj[int(part)] if part.isdigit() else getattr(obj, part)
    return obj


def path_of(dotted: str) -> str:
    """``dotted`` as the runtime writes a path: ``a.0.b`` is ``a[0].b``."""
    out = ""
    for part in dotted.split("."):
        if part.isdigit():
            out += f"[{part}]"
        else:
            out += part if not out else f".{part}"
    return out


def _endpoints(rd) -> dict:
    """Every port and land, as ``rd.query`` returns them, by runtime path."""
    return {
        str(trace.path).split(".circuit.")[-1].removeprefix("circuit."): (trace, obj)
        for kind in (Port, Pad)
        for trace, obj in rd.query(kind)
    }


def endpoint(rd, dotted: str):
    """The port or land ``dotted`` names, as a query returns it. An object had
    by walking attributes (``lookup``) is now and then one the runtime has no
    ID for ("no ID for route endpoint"), which a route cannot start or end
    at; the same object from ``rd.query`` always has one."""
    try:
        return _endpoints(rd)[path_of(dotted)][1]
    except KeyError:
        raise LookupError(f"no port or land at {path_of(dotted)}") from None


def land(rd, dotted: str):
    """Where the land ``dotted`` is on the board; None for a port, which has
    no place of its own, or for a land not placed."""
    try:
        trace, obj = _endpoints(rd)[path_of(dotted)]
    except KeyError:
        raise LookupError(f"no port or land at {path_of(dotted)}") from None
    return placed(trace, obj) if isinstance(obj, Pad) else None


def status(pending) -> str:
    """A route's state once the runtime has reported it. A chain that ends on
    a route point has no route object of its own to ask: "point"."""
    routes = getattr(pending, "routes", None)
    if routes:
        route = routes[0].route
    elif hasattr(pending, "route"):
        route = pending.route
    else:
        return "point"
    if route is None or route.status is None:
        return "pending"
    return "routed" if route.status.routed else "blocked"


def via_status(pending) -> str:
    via = pending.via
    if via is None:
        return "pending"
    pos = pending.position
    return f"at ({pos[0]:.3f}, {pos[1]:.3f})"


def settle(rd, pending_routes, pending_vias, timeout: float = 60.0) -> dict:
    """Sync, then report each pending object's state under the key it was filed as."""
    rd.layout.sync(timeout=timeout)
    out = {"routes": {k: status(p) for k, p in pending_routes.items()}}
    out["routes"].update(
        {f"{k}!via-stub": status(p.route) for k, p in pending_vias.items() if p.route is not None}
    )
    out["vias"] = {k: via_status(p) for k, p in pending_vias.items()}
    return out


def try_batch(rd, apply, label: str) -> str | None:
    """Run `apply(batch)` in one batch; return the rejection text, or None."""
    try:
        with rd.layout.batch() as b:
            apply(b)
        return None
    except RequestRejected as e:
        return f"{label}: {e.kind}: {e.message} (operation {e.operation})"


# -- finding and removing what a session made -----------------------------------


def stable(obj):
    """An id that survives from one query to the next (the proxies do not)."""
    return getattr(obj, "_Structurable__stable_id", None)


def placed(trace, obj):
    """A via's or a control point's origin on the board, or None while it is
    not placed (a route has no origin of its own: see ``route_ends``)."""
    local = getattr(obj, "transform", None)
    if trace.transform is None or local is None:
        return None
    return trace.transform * local * (0.0, 0.0)


def near(a, b, tol: float = 0.05) -> bool:
    return abs(a[0] - b[0]) < tol and abs(a[1] - b[1]) < tol


def in_box(p, box) -> bool:
    """Whether ``p`` lies in ``box`` = (x0, y0, x1, y1), ends included."""
    return box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]


MADE_IN_SESSION = ("_Links__session", "_Capture__link")
"""In the path of every route, via and control point made in a layout session:
the first while the session that made it is open, the second once the design
has been saved and opened again. The stitch vias are under the second too,
but the stitch rule makes them: they are told apart by ``stitches``."""

STITCHES = "stitches"


def session(rd, *kinds):
    """Every object of ``kinds`` (Route, ControlPoint, Via by default) that a
    session made, as ``(kind, trace, object)``. The stitch vias, which the
    board's rule makes and removes itself, are not among them."""
    for kind in kinds or (Route, ControlPoint, Via):
        for trace, obj in rd.query(kind):
            path = str(trace.path)
            if STITCHES not in path and any(mark in path for mark in MADE_IN_SESSION):
                yield kind, trace, obj


def route_ends(rd, route) -> tuple:
    """A route's two ends on the board, from its sketch, or else from what it
    joins. (None, None) when neither is known."""
    sketch = getattr(route, "sketch", None)
    if sketch is not None:
        return tuple(sketch.start.point), tuple(sketch.end.point)
    ends = []
    for side in ("source", "destination"):
        want = stable(getattr(route, side, None))
        found = None
        for _, trace, obj in session(rd, ControlPoint, Via):
            if stable(obj) == want and placed(trace, obj) is not None:
                found = placed(trace, obj)
                break
        ends.append(found)
    return tuple(ends)


def drop(L, objects) -> int:
    """Delete routes, control points or vias one at a time. One the runtime
    has already dropped, with what hung on it, is passed over."""
    gone = 0
    for obj in {stable(o): o for o in objects}.values():
        try:
            L.delete(obj)
        except RequestRejected:
            continue
        L.sync(timeout=30)
        gone += 1
    return gone


def attached(rd) -> set:
    """Stable ids of everything a route still ends at."""
    ids = set()
    for _, _, route in session(rd, Route):
        ids.update(stable(getattr(route, side)) for side in ("source", "destination"))
    return ids

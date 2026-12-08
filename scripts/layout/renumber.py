"""Renumber the reference designators by position.

    jitx --format json design exec <TARGET> scripts/layout/renumber.py

Within each prefix, parts are numbered in reading order: rows from the top
of the board, left to right along each row. Parts whose y differ by no more
than ``ROW_TOLERANCE`` share a row, so a resistor seated 0.1 mm high does not
start a row of its own.

The runtime applies the new designators when the design is next loaded: the
session has to be restarted (or the design exported, which loads it) before
they show.
"""

from jitx.component import Component

ROW_TOLERANCE = 1.0
"""mm: parts this close in y share a row."""


def geographic(parts: list[tuple[float, float, str]]) -> list[str]:
    """The designators for ``parts`` = (x, y, prefix), by position."""
    groups: dict[str, list[tuple[float, float]]] = {}
    for x, y, prefix in parts:
        groups.setdefault(prefix, []).append((x, y))
    order = []
    for prefix, members in sorted(groups.items()):
        rows: list[list[tuple[float, float]]] = []
        for x, y in sorted(members, key=lambda m: (-m[1], m[0])):
            if rows and abs(rows[-1][0][1] - y) <= ROW_TOLERANCE:
                rows[-1].append((x, y))
            else:
                rows.append([(x, y)])
        number = 1
        for row in rows:
            for x, y in sorted(row):
                order.append((x, y, f"{prefix}{number}"))
                number += 1
    return order


def main(rd) -> dict:
    parts = []
    for trace, comp in rd.query(Component):
        if trace.transform is None or comp.transform is None:
            continue
        x, y = (trace.transform * comp.transform).translation
        parts.append((x, y, str(comp.reference_designator_prefix), comp))
    designators = geographic([(x, y, prefix) for x, y, prefix, _ in parts])
    by_position = {(round(x, 4), round(y, 4)): designator for x, y, designator in designators}
    new = {comp: by_position[(round(x, 4), round(y, 4))] for x, y, _, comp in parts}
    rd.configuration.reassign_reference_designators(new)
    moved = sorted(
        (
            (str(comp.reference_designator), designator, [round(x, 2), round(y, 2)])
            for (x, y, _, comp), designator in zip(
                parts, (new[comp] for *_, comp in parts), strict=True
            )
        ),
        key=lambda row: row[1],
    )
    return {
        "parts": len(new),
        "renumbered": sum(old != designator for old, designator, _ in moved),
        "designators": moved,
    }

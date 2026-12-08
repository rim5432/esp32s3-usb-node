#!/usr/bin/env python3
"""LCSC/JLCPCB catalogue lookup for named (non-passive) parts.

Reads the same unauthenticated JLCPCB product-list endpoint that
``jitxlib.jlcpcb.parts`` reads for passives, so the C-numbers the design names
are checked against the catalogue the parts will be bought from.

Usage (run from the project root with the project venv):

    python scripts/lcsc_lookup.py search "PTC 0805" [--basic] [--limit 15]
    python scripts/lcsc_lookup.py show C2913202 C165948 ...
    python scripts/lcsc_lookup.py evidence C2913202 ESP32-S3-WROOM-1-N16R8

``evidence`` writes ``datasheets/sourcing/<mpn>-lcsc.txt`` with the catalogue
row (stock, tier, datasheet URL), so each named part's sourcing channel is on
record next to the design.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from jitxlib.jlcpcb.parts.jlcpcb import BASE_URL, JLCPCBClient

BODY: dict[str, Any] = {
    "currentPage": 1,
    "pageSize": 25,
    "keyword": "",
    "componentLibraryType": None,
    "stockFlag": True,
    "stockSort": None,
    "searchSource": "search",
    "searchType": 3,
    "sortASC": "",
    "sortMode": "",
    "componentBrandList": [],
    "componentSpecificationList": [],
    "componentAttributeList": [],
    "paramList": [],
    "startStockNumber": None,
}


def _tier(row: dict[str, Any]) -> str:
    kind = str(row.get("componentLibraryType") or "")
    if kind == "base":
        return "basic"
    if row.get("preferredComponentFlag"):
        return "preferred"
    return "extended"


def _rows(keyword: str, *, basic_only: bool, limit: int) -> list[dict[str, Any]]:
    body = dict(BODY, keyword=keyword, pageSize=min(100, limit))
    if basic_only:
        body["componentLibraryType"] = "base"
    data = JLCPCBClient(base_url=BASE_URL, timeout=60).component_list(body)
    page = (data.get("componentPageInfo") or {}).get("list") or []
    rows = [row for row in page if isinstance(row, dict)]
    if basic_only:
        rows = [row for row in rows if _tier(row) == "basic"]
    return rows[:limit]


def _line(row: dict[str, Any]) -> str:
    return (
        f"{row.get('componentCode') or ''!s:<9} {_tier(row):<9} "
        f"stock={row.get('stockCount') or 0!s:>9}  "
        f"{str(row.get('componentModelEn') or '')[:34]:<34} "
        f"{str(row.get('componentBrandEn') or '')[:22]:<22} "
        f"{str(row.get('componentSpecificationEn') or '')[:28]:<28} "
        f"{str(row.get('describe') or '')[:90]}"
    )


def _find(code: str) -> dict[str, Any] | None:
    for row in _rows(code, basic_only=False, limit=20):
        if str(row.get("componentCode") or "").strip() == code:
            return row
    return None


def cmd_search(args: argparse.Namespace) -> int:
    rows = _rows(args.keyword, basic_only=args.basic, limit=args.limit)
    for row in rows:
        print(_line(row))
    print(f"-- {len(rows)} row(s) for {args.keyword!r}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    for code in args.codes:
        row = _find(code)
        if row is None:
            print(f"{code}: NOT FOUND in the JLCPCB assembly catalogue")
            continue
        print(_line(row))
        print(f"          datasheet: {row.get('dataManualUrl')}")
        print(
            f"          min order {row.get('minPurchaseNum')}, "
            f"min assembly qty {row.get('leastPatchNumber')}"
        )
    return 0


def cmd_evidence(args: argparse.Namespace) -> int:
    code, mpn = args.code, args.mpn
    row = _find(code)
    if row is None:
        print(f"{code}: NOT FOUND in the JLCPCB assembly catalogue")
        return 1
    out = Path("datasheets/sourcing")
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{mpn}-lcsc.txt"
    path.write_text(
        "\n".join(
            [
                f"Sourcing-channel evidence for {mpn} (LCSC {code})",
                f"Source: {BASE_URL} (JLCPCB SMT component list, read at build time)",
                f"Catalogue MPN:        {row.get('componentModelEn')}",
                f"Manufacturer:         {row.get('componentBrandEn')}",
                f"Package (catalogue):  {row.get('componentSpecificationEn')}",
                f"Assembly library:     {_tier(row)}",
                f"Stock:                {row.get('stockCount')}",
                f"Min order qty:        {row.get('minPurchaseNum')}",
                f"Min assembly qty:     {row.get('leastPatchNumber')}",
                f"Description:          {row.get('describe')}",
                f"Datasheet URL:        {row.get('dataManualUrl')}",
                f"Product page:         https://jlcpcb.com/partdetail/{code}",
                "",
                "The manufacturer's datasheet in docs/ outranks this row for pinouts",
                "and land-pattern dimensions; this file records only what the",
                "assembly catalogue says about the part being ordered.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(f"wrote {path}")
    print(_line(row))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    search = sub.add_parser("search")
    search.add_argument("keyword")
    search.add_argument("--basic", action="store_true")
    search.add_argument("--limit", type=int, default=15)
    search.set_defaults(fn=cmd_search)
    show = sub.add_parser("show")
    show.add_argument("codes", nargs="+")
    show.set_defaults(fn=cmd_show)
    evidence = sub.add_parser("evidence")
    evidence.add_argument("code")
    evidence.add_argument("mpn")
    evidence.set_defaults(fn=cmd_evidence)
    args = parser.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())

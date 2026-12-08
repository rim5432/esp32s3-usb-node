#!/usr/bin/env python3
"""Re-apply the local compatibility patch for jitxlib-parts 2.0.0 on Windows.

Upstream bug: ``jitxlib.parts.lock.Lock.write`` calls ``os.fchmod`` to keep an
existing lockfile's permission bits. ``os.fchmod`` exists only on Unix, so on
Windows every build that has to record a new part while ``parts.lock.json``
already exists fails with ``AttributeError: module 'os' has no attribute
'fchmod'`` (and then ``PermissionError`` from the cleanup, because the temp
file's descriptor is still open).

The fix guards the call: on Windows there are no POSIX mode bits to preserve.
It is applied to the installed copy of the module in this project's virtualenv,
so it has to be run again after the environment is rebuilt or
``jitxlib-parts`` is reinstalled.

Usage (run from the project root):

    python scripts/apply_patches.py            # apply if needed
    python scripts/apply_patches.py --check    # exit 1 if the patch is missing

If a future jitxlib-parts release fixes the bug upstream, this script reports
that the guard is already present and changes nothing.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import jitxlib.parts

UNGUARDED = "                os.fchmod(fd, existing)\n"
PATCHED = '                os.fchmod(fd, existing) if hasattr(os, "fchmod") else None\n'
GUARD_COMMENT = (
    "                # Windows has no os.fchmod: nothing to preserve there.\n"
    "                # (local compatibility patch, scripts/apply_patches.py)\n"
)


def target() -> Path:
    return Path(jitxlib.parts.__file__).parent / "lock.py"


def apply(path: Path) -> str:
    """Patch the file in place. Returns 'patched', 'already-patched' or 'upstream'."""
    text = path.read_text(encoding="utf-8")
    if 'hasattr(os, "fchmod")' in text or "hasattr(os, 'fchmod')" in text:
        return "already-patched"
    if 'sys.platform == "win32"' in text and "fchmod" in text:
        return "upstream"
    if text.count(UNGUARDED) != 1:
        raise SystemExit(f"{path}: expected exactly one unguarded os.fchmod call")
    path.write_text(text.replace(UNGUARDED, GUARD_COMMENT + PATCHED), encoding="utf-8")
    return "patched"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = target()
    text = path.read_text(encoding="utf-8")
    if args.check:
        if 'hasattr(os, "fchmod")' in text:
            print(f"patch present: {path}")
            return 0
        print(f"patch MISSING: {path}")
        return 1
    result = apply(path)
    print(f"{result}: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

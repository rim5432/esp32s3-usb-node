#!/usr/bin/env bash
# Wait for the session, apply the floorplan, and report overlaps, the stitch
# grid and stitch/pad conflicts. Usage: bash scripts/layout/refresh.sh
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd) || exit 1
cd "$ROOT" || exit 1
# The venv is shared at the workspace root when this project lives in one
# (projects/<name>); a project cloned on its own keeps its own .venv.
PY=""
for dir in "$ROOT" "$(dirname "$ROOT")" "$(dirname "$(dirname "$ROOT")")"; do
  if [ -f "$dir/.jitx-workspace" ] && [ -x "$dir/.venv/Scripts/python.exe" ]; then
    PY="$dir/.venv/Scripts/python.exe"
    break
  fi
done
: "${PY:=$ROOT/.venv/Scripts/python.exe}"
TARGET=esp32s3_node.designs.node.Esp32S3Node
export PYTHONUNBUFFERED=1
for i in $(seq 1 40); do
  if $PY scripts/layout/summary.py > .jitx/summary.txt 2>&1 && grep -q "^written" .jitx/summary.txt; then break; fi
  sleep 3
done
/usr/bin/grep -q "^written" .jitx/summary.txt || { echo "session not ready"; tail -5 .jitx/summary.txt; exit 1; }
$PY -m jitx design exec $TARGET scripts/layout/place.py 2>&1 | tail -1
sleep 8
$PY scripts/layout/summary.py > .jitx/summary.txt 2>&1
/usr/bin/grep -E "^(courtyard_overlaps|off_board|blocked_routes|split_pours|empty_pours|fill_unknown|ideal_parts)" .jitx/summary.txt | cut -c1-400
$PY scripts/layout/stitch_conflicts.py .jitx/interactive-layout/state.json
$PY - <<'EOF'
import json
s = json.load(open(".jitx/interactive-layout/state.json"))
grid = {}
for v in s["vias"]:
    if "stitches" in v["key"]:
        grid[(round(v["pos"][0]), round(v["pos"][1]))] = 1
xs = list(range(-25, 26, 5))
print("      " + " ".join(f"{x:>3}" for x in xs))
for y in (15, 10, 5, 0, -5, -10, -15):
    print(f"y={y:4} " + " ".join(f"{' V' if grid.get((x, y)) else ' .'}" for x in xs))
EOF

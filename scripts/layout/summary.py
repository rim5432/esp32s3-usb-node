"""Print the selected keys of the skill's layout_report.py JSON summary line."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_SCRIPTS = Path("skills") / "jitx-interactive-layout" / "scripts"


def skills_scripts(start: Path) -> Path:
    """The interactive-layout skill's scripts: the workspace's clone if this
    project lives in one, else the project's own .third_party."""
    skills = Path(".third_party") / "jitx-skills"
    for parent in (start, *start.parents):
        if (parent / ".jitx-workspace").is_file() or (parent / skills).is_dir():
            return parent / skills / SKILL_SCRIPTS
    return start / skills / SKILL_SCRIPTS


target = "esp32s3_node.designs.node.Esp32S3Node"
script = str(skills_scripts(ROOT) / "layout_report.py")
args = [sys.executable, "-m", "jitx", "design", "exec", target, script, *sys.argv[1:]]
out = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
text = out.stdout.strip().splitlines()
data = None
for line in reversed(text):
    if line.startswith("{"):
        data = json.loads(line)
        break
if data is None:
    print(out.stdout[-3000:], out.stderr[-3000:])
    sys.exit(1)
data.pop("changed", None)
for key, value in data.items():
    if value in ([], {}, None, 0, False):
        continue
    print(key, "=", json.dumps(value)[:1500])

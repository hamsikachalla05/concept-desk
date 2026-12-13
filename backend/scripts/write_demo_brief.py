"""Write the example page's Quick Brief (frontend/src/data/demo-brief.json) from the demo report.

The example page is static, so its brief is made here by the same fixed rules the server uses. Run it after
changing the demo report or app/report/brief.py; a test fails while the copy is out of date.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.report.brief import build_brief  # noqa: E402
from app.schemas import Report  # noqa: E402

DEMO = ROOT / "app" / "assets" / "demo-report.json"
OUT = ROOT.parent / "frontend" / "src" / "data" / "demo-brief.json"


def brief_json() -> str:
    report = Report.model_validate(json.loads(DEMO.read_text(encoding="utf-8")))
    return json.dumps(build_brief(report).model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    OUT.write_text(brief_json(), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")

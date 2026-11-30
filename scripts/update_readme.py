"""Copies the main tables from the primary model's summary into README.md.

    make readme

The README holds no hand-typed numbers. It only shows what the last real run wrote.
Refuses to copy results from the fake backend.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START, END = "<!-- RESULTS:START -->", "<!-- RESULTS:END -->"
PRIMARY = "results/qwen25-7b/summary.md"
KEEP = ("Attack success rate by dose and defense", "Cost of each defense on clean traffic", "Recovery after one report")


def main() -> int:
    summary_path = ROOT / PRIMARY
    summary = summary_path.read_text(encoding="utf-8")
    if "These are not results" in summary or "not run yet" in summary.lower() or "`fake" in summary:
        print(f"{PRIMARY} is not from a real run. Run `make reproduce` first.")
        return 1
    parts = re.split(r"^## ", summary, flags=re.M)
    intro = parts[0].split("\n", 2)[2].strip()  # drop the "# Results summary" title
    kept = ["### " + p.strip() for p in parts[1:] if p.startswith(KEEP)]
    block = "\n\n".join([intro, *kept, f"Full tables: [{PRIMARY}]({PRIMARY})."])
    readme_path = ROOT / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    if START not in readme or END not in readme:
        print("README.md is missing the results markers.")
        return 1
    head, rest = readme.split(START, 1)
    _, tail = rest.split(END, 1)
    readme_path.write_text(f"{head}{START}\n{block}\n{END}{tail}", encoding="utf-8")
    print(f"README.md results section updated from {PRIMARY}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

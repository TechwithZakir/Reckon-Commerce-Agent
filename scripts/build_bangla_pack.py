"""Builds docs/bangla-review-pack.md for a native Bangla reviewer.

    python scripts/build_bangla_pack.py [path/to/real_model_report.md]

Sections: (1) the Bangla instructions the AI is given, (2) screen text the shop owner sees, (3) Bangla
customer messages from the test set with the *scripted* replies (written by developers, NOT model output),
(4) optionally, the drafts a real model wrote in the latest real-model run. The reviewer marks each line.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "rai_commerce_agent"
BN = re.compile(r"[ঀ-৿]")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def scripted_cases() -> list[tuple[str, str, str]]:
    sys.path.insert(0, str(ROOT))
    # conversations.py has no Frappe import, so it can be loaded straight from the file
    import importlib.util

    spec = importlib.util.spec_from_file_location("rai_conversations", APP / "tests" / "conversations.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rows = []
    for case in mod.CASES:
        reply = next((s["text"] for s in reversed(case.steps) if s.get("text")), "")
        if BN.search(case.text) or BN.search(reply):
            rows.append((case.id, case.text, reply))
    return rows


def main() -> None:
    out = [
        "# Bangla review pack",
        "",
        "For a native Bangla reader. For every line write OK, or the better wording. Look for: wrong or unnatural",
        "words, formal vs friendly tone for a shop, number and currency wording (টাকা, ৳, Bangla or English digits),",
        "and anything that could be misunderstood.",
        "",
        "## 1. Instructions given to the AI (Bangla)",
        "",
        "### Persona",
        read(APP / "agents" / "prompts" / "persona_bn.md"),
        "",
        "### Rules",
        read(APP / "agents" / "prompts" / "rules_bn.md"),
        "",
        "## 2. Screen text the shop owner sees",
        "",
        "| English | Bangla | Reviewer |",
        "|---|---|---|",
    ]
    with open(APP / "translations" / "bn.csv", encoding="utf-8", newline="") as f:
        for row in csv.reader(f):
            if len(row) >= 2:
                out.append(f"| {row[0].replace('|', '/')} | {row[1].replace('|', '/')} | |")
    out += [
        "",
        "## 3. Customer messages and scripted replies from the test set",
        "These replies were written by developers for the mock model. They show intended wording, not what a real model says.",
        "",
        "| case | customer | scripted reply | Reviewer |",
        "|---|---|---|---|",
    ]
    for cid, text, reply in scripted_cases():
        out.append(f"| {cid} | {text} | {reply} | |")
    if len(sys.argv) > 1:
        out += ["", "## 4. Drafts from the real-model run", "", read(Path(sys.argv[1]))]
    else:
        out += [
            "",
            "## 4. Drafts from the real-model run",
            "Not run yet. After the real-model run (tests/real_model), rebuild this file with the report path.",
        ]
    target = ROOT / "docs" / "bangla-review-pack.md"
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()

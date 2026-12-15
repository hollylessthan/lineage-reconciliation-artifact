"""Summarize collected observations; never equate collection success with correctness."""
import json
from pathlib import Path
import sys


def render(root):
    data = json.loads((root / "pilot/live-results.json").read_text())
    if len(data) != 6 or len({r["case"] for r in data}) != 6:
        raise ValueError("Incomplete or duplicated trace set")
    lines = ["# Native pilot observations", "", "One platform, six fixed traces; no generalization.", "",
             "| Trace | Delivery exit | Changed exact | Recovery exact | Recovery query matches |",
             "| --- | ---: | --- | --- | --- |"]
    for r in data:
        lines.append(f"| {r['case']} | {r['changed_exit_code']} | {r['changed']['stable_exact']} | "
                     f"{r['recovery']['stable_exact']} | {r['recovery']['query_matches']}/{r['recovery']['query_total']} |")
    lines += ["", "Exactness is relative to the recorded application or preservation target.",
              "Unreported omission is underdetermined; old-artifact replay is an arrival-order diagnostic.",
              "No result here alone establishes a product bug or a publishable contribution."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    root = Path(sys.argv[1])
    text = render(root)
    (root / "summary.md").write_text(text)
    print(text)

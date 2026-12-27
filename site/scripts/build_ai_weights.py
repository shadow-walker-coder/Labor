"""One-off: turn the BLS AI exposure workbook into the weights the releases page uses.

    pip install openpyxl
    python site/scripts/build_ai_weights.py path/to/ai-exposure-categories.xlsx

The workbook is the BLS Employment Projections supplemental table
(https://www.bls.gov/emp/publications/ai-exposure-categories.htm). It gives each detailed
occupation's 2025 employment and a relative exposure category (Low, Moderate, High, Very high).
This sums 2025 employment by category within each broad CPS occupation group and writes
site/releases/data/ai_exposure_weights.json. Rerun it when the BLS updates the table.
"""

import json
import sys
from pathlib import Path

import openpyxl

CATEGORIES = ["Low", "Moderate", "High", "Very high"]
SOC_TO_CPS = {  # SOC major group -> CPS published occupation group
    "11": "Management, business, and financial operations", "13": "Management, business, and financial operations",
    **{g: "Professional and related" for g in ("15", "17", "19", "21", "23", "25", "27", "29")},
    **{g: "Service" for g in ("31", "33", "35", "37", "39")},
    "41": "Sales and related", "43": "Office and administrative support",
    "45": "Farming, fishing, and forestry", "47": "Construction and extraction",
    "49": "Installation, maintenance, and repair", "51": "Production",
    "53": "Transportation and material moving",
}
OUT = Path(__file__).resolve().parent.parent / "releases" / "data" / "ai_exposure_weights.json"


def main(path):
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(h or "").strip() for h in rows[1]]
    i_code, i_emp = head.index("2025 National Employment Matrix code"), head.index("Employment, 2025")
    i_cat = next(i for i, h in enumerate(head) if h.lower().startswith("relative") and "exposure" in h.lower())
    weights = {}
    for r in rows[2:]:
        code, emp, cat = r[i_code], r[i_emp], str(r[i_cat] or "").strip()
        group = SOC_TO_CPS.get(str(code or "")[:2])
        if group and cat in CATEGORIES and isinstance(emp, (int, float)):
            weights.setdefault(group, dict.fromkeys(CATEGORIES, 0.0))[cat] += emp
    OUT.write_text(json.dumps({"source": "BLS Employment Projections, AI exposure categories (2025 employment, thousands)",
                               "categories": CATEGORIES, "weights": weights}, indent=1) + "\n")
    print(f"wrote {OUT}")
    for c in CATEGORIES:
        total = sum(w[c] for w in weights.values())
        top = max(weights, key=lambda g: weights[g][c])
        print(f"  {c}: {total:,.0f}k jobs; largest group {top} ({weights[top][c] / total:.0%})")


if __name__ == "__main__":
    main(sys.argv[1])

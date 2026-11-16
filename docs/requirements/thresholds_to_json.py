#!/usr/bin/env python3
"""Generate config/thresholds.json from the Thresholds sheet of the requirements workbook.

The workbook is the only place a threshold value lives (CLAUDE.md). Code and tests read
this generated file, never a literal. Rerun after every workbook edit:

    .venv/bin/python docs/requirements/thresholds_to_json.py

Needs: openpyxl. Like xlsx_to_md.py, formula cells need cached values (save the workbook
in Excel/LibreOffice once after editing).
"""
import json
from pathlib import Path

from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
SRC = HERE / "SH3D-GPU-Render-Requirements.xlsx"
OUT = HERE.parent.parent / "config" / "thresholds.json"


def main():
    ws = load_workbook(SRC, data_only=True)["Thresholds"]
    rows = [r for r in ws.iter_rows(values_only=True) if any(c is not None for c in r)]
    header = [str(h).strip().lower() for h in rows[0]]
    col = {name: header.index(name) for name in ("id", "parameter", "value", "unit", "status")}
    thresholds = {}
    for r in rows[1:]:
        tid = r[col["id"]]
        if tid in thresholds:
            raise SystemExit(f"duplicate threshold id {tid}")
        thresholds[tid] = {
            "parameter": r[col["parameter"]],
            "value": r[col["value"]],
            "unit": r[col["unit"]],
            "status": r[col["status"]],
        }
    doc = {
        "generatedFrom": f"docs/requirements/{SRC.name} (Thresholds sheet)",
        "generator": "docs/requirements/thresholds_to_json.py",
        "thresholds": thresholds,
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(thresholds)} thresholds)")


if __name__ == "__main__":
    main()

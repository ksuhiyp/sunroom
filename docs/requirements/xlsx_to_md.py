#!/usr/bin/env python3
"""Regenerate requirements.md from the requirements workbook.

The .xlsx is the master that Suhayb edits. This script writes a read-only
Markdown view next to it so Claude Code can grep and cite requirements.

Usage: python3 docs/requirements/xlsx_to_md.py
Needs: openpyxl. Formula cells need cached values: open and save the
workbook in Excel/LibreOffice once after editing, or run LibreOffice
headless recalculation, before converting.
"""
from pathlib import Path
from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
SRC = HERE / "SH3D-GPU-Render-Requirements.xlsx"
OUT = HERE / "requirements.md"
SHEETS = ["Use Cases", "Acceptance Criteria", "Thresholds", "Render Rules"]


def cell(v):
    if v is None:
        return ""
    if isinstance(v, float):
        v = f"{v:.4f}".rstrip("0").rstrip(".")
    return str(v).replace("|", "\\|").replace("\n", " ")


def main():
    wb = load_workbook(SRC, data_only=True)
    lines = [
        "# Requirements (generated)",
        "",
        f"Generated from `{SRC.name}` by `xlsx_to_md.py`. Do not edit by hand:",
        "edit the workbook, then rerun the script.",
        "",
    ]
    for name in SHEETS:
        ws = wb[name]
        rows = [r for r in ws.iter_rows(values_only=True) if any(c is not None for c in r)]
        if not rows:
            continue
        header, body = rows[0], rows[1:]
        lines += [f"## {name}", "", "| " + " | ".join(cell(h) for h in header) + " |",
                  "| " + " | ".join("---" for _ in header) + " |"]
        lines += ["| " + " | ".join(cell(c) for c in r) + " |" for r in body]
        lines.append("")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} ({sum(1 for _ in OUT.open())} lines)")


if __name__ == "__main__":
    main()

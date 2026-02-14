from __future__ import annotations

import re
from pathlib import Path

REQUIRED_DOCS = [
    "docs/PRODUCT_CHARTER.md",
    "docs/COUNCIL_DECISION_FRAMEWORK.md",
    "docs/EXECUTION_SPECIFICATION.md",
    "docs/OPS_RELIABILITY_MANUAL.md",
    "docs/CALIBRATION_DESIGN_AND_SCHEMA.md",
    "docs/COMPLIANCE_ROADMAP.md",
    "docs/RISK_REGISTER.md",
    "docs/00_PHASING_AND_MVP.md",
]

VERSION_PATTERN = re.compile(r"^Version:\s*\d+\.\d+\.\d+\s*$", re.MULTILINE)


def check_charters(repo_root: Path) -> list[str]:
    failures: list[str] = []
    for rel_path in REQUIRED_DOCS:
        path = repo_root / rel_path
        if not path.exists():
            failures.append(f"missing file: {rel_path}")
            continue

        text = path.read_text(encoding="utf-8")
        if not VERSION_PATTERN.search(text):
            failures.append(f"missing version header: {rel_path}")

    return failures

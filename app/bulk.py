"""Bulk CSV scoring for the Analytics page.

Every score is produced by `app.risk.calculate_risk()`. Rows that are invalid
or whose reference already exists are reported, never silently dropped.
"""

import csv
import io
from dataclasses import dataclass, field
from datetime import date

from .risk import calculate_risk

REQUIRED_COLUMNS = ("reference", "amount", "issue_date", "due_date", "prior_late_payments")
MAX_ROWS = 500
TEMPLATE_CSV = (
    "reference,amount,issue_date,due_date,prior_late_payments\n"
    "BULK-001,12500,2026-01-10,2026-02-09,0\n"
    "BULK-002,48000,2026-01-15,2026-03-31,2\n"
)


def _parse_date(raw: str, column: str) -> date:
    try:
        return date.fromisoformat(raw.strip())
    except (ValueError, AttributeError):
        raise ValueError(f"{column} must be a date like 2026-01-31 (got {raw!r})") from None


@dataclass
class BulkParseResult:
    assessments: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)


def parse_bulk_csv(text: str, existing_references: set[str] | None = None) -> BulkParseResult:
    existing = set(existing_references or ())
    result = BulkParseResult()
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        result.errors.append(f"Missing required column(s): {', '.join(missing)}")
        return result

    seen = set(existing)
    for line_no, raw in enumerate(reader, start=2):
        if line_no - 1 > MAX_ROWS:
            result.errors.append(f"Row limit reached: only the first {MAX_ROWS} rows are processed.")
            break
        reference = (raw.get("reference") or "").strip()
        try:
            if not reference:
                raise ValueError("reference is empty")
            amount = float(raw["amount"])
            issue = _parse_date(raw["issue_date"], "issue_date")
            due = _parse_date(raw["due_date"], "due_date")
            late = int(raw["prior_late_payments"])
            scored = calculate_risk(amount, issue, due, late)
        except (ValueError, TypeError, AttributeError) as exc:
            result.errors.append(f"Line {line_no}: {exc}")
            continue
        if reference in seen:
            result.duplicates.append(reference)
            continue
        seen.add(reference)
        result.assessments.append(
            {
                "reference": reference,
                "amount": amount,
                "issue_date": issue.isoformat(),
                "due_date": due.isoformat(),
                "prior_late_payments": late,
                "score": scored.score,
                "risk_category": scored.category,
                "drivers": scored.drivers,
                "rules_version": scored.rules_version,
            }
        )
    return result

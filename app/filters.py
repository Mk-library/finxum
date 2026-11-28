"""Pure filtering/export helpers for the interactive History and Analytics pages.

Like `app.analytics`, these only read rows already produced by
`app.risk.calculate_risk()`; they never compute or alter a score.
"""

import csv
import io
from collections import defaultdict
from datetime import date

CATEGORY_BADGES = {"Low": "🟢 Low", "Medium": "🟠 Medium", "High": "🔴 High"}


def filter_assessments(
    rows: list[dict],
    *,
    categories: list[str] | None = None,
    min_score: int = 0,
    max_score: int = 100,
    min_amount: float | None = None,
    max_amount: float | None = None,
    search: str = "",
    issued_from: date | None = None,
    issued_to: date | None = None,
) -> list[dict]:
    needle = search.strip().lower()
    result = []
    for row in rows:
        if categories is not None and row["risk_category"] not in categories:
            continue
        if not (min_score <= row["score"] <= max_score):
            continue
        if min_amount is not None and row["amount"] < min_amount:
            continue
        if max_amount is not None and row["amount"] > max_amount:
            continue
        if needle and needle not in row["reference"].lower():
            continue
        issued = date.fromisoformat(row["issue_date"])
        if issued_from is not None and issued < issued_from:
            continue
        if issued_to is not None and issued > issued_to:
            continue
        result.append(row)
    return result


def monthly_trend(rows: list[dict]) -> list[dict]:
    """Average score and count per invoice-issue month, oldest first."""
    buckets: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        buckets[row["issue_date"][:7]].append(row["score"])
    return [
        {"month": month, "average_score": sum(v) / len(v), "count": len(v)}
        for month, v in sorted(buckets.items())
    ]


_EXPORT_COLUMNS = [
    "id", "reference", "amount", "issue_date", "due_date",
    "prior_late_payments", "score", "risk_category", "rules_version", "created_at",
]


def to_csv(rows: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=_EXPORT_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()

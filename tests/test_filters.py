from datetime import date

from app.filters import filter_assessments, monthly_trend, to_csv


def _row(i, ref, amount, score, category, issue="2026-01-10"):
    return {
        "id": i, "reference": ref, "amount": amount, "issue_date": issue,
        "due_date": "2026-02-10", "prior_late_payments": 0, "score": score,
        "risk_category": category, "rules_version": "rules-v0.1",
        "created_at": "2026-01-01T00:00:00+00:00", "drivers": "[]",
    }


ROWS = [
    _row(1, "SYNTH-001", 1000, 10, "Low", "2026-01-10"),
    _row(2, "ACME-7", 30000, 45, "Medium", "2026-02-05"),
    _row(3, "ACME-8", 150000, 90, "High", "2026-02-20"),
]


def test_no_filters_returns_everything():
    assert filter_assessments(ROWS) == ROWS


def test_filters_by_category_score_amount_and_search():
    assert [r["id"] for r in filter_assessments(ROWS, categories=["High"])] == [3]
    assert [r["id"] for r in filter_assessments(ROWS, min_score=40, max_score=50)] == [2]
    assert [r["id"] for r in filter_assessments(ROWS, min_amount=2000, max_amount=40000)] == [2]
    assert [r["id"] for r in filter_assessments(ROWS, search=" acme ")] == [2, 3]
    assert filter_assessments(ROWS, categories=[]) == []


def test_filters_by_issue_date_range_inclusive():
    result = filter_assessments(ROWS, issued_from=date(2026, 2, 5), issued_to=date(2026, 2, 20))
    assert [r["id"] for r in result] == [2, 3]


def test_monthly_trend_averages_per_month_oldest_first():
    assert monthly_trend(ROWS) == [
        {"month": "2026-01", "average_score": 10.0, "count": 1},
        {"month": "2026-02", "average_score": 67.5, "count": 2},
    ]
    assert monthly_trend([]) == []


def test_to_csv_has_header_and_one_line_per_row_without_drivers():
    lines = to_csv(ROWS).strip().splitlines()
    assert lines[0].startswith("id,reference,amount")
    assert "drivers" not in lines[0]
    assert len(lines) == 4

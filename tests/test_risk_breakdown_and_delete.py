from datetime import date

from app.database import delete_assessments, initialize, list_assessments, save_assessment
from app.risk import calculate_risk


def test_breakdown_sums_to_uncapped_score_and_starts_with_baseline():
    result = calculate_risk(150_000, date(2026, 1, 1), date(2026, 4, 1), 5)
    assert result.breakdown[0] == ("Baseline", 10)
    assert sum(points for _, points in result.breakdown) == 10 + 25 + 25 + 30
    assert result.score == 90
    assert len(result.breakdown) == len(result.drivers) + 1


def test_breakdown_for_no_drivers_is_baseline_only():
    result = calculate_risk(100, date(2026, 1, 1), date(2026, 1, 10), 0)
    assert result.breakdown == [("Baseline", 10)]


def test_delete_assessments(tmp_path):
    db = str(tmp_path / "t.db")
    initialize(db)
    ids = []
    for ref in ("A", "B", "C"):
        ids.append(save_assessment(
            {"reference": ref, "amount": 1.0, "issue_date": "2026-01-01", "due_date": "2026-01-02",
             "prior_late_payments": 0, "score": 10, "risk_category": "Low", "drivers": [],
             "rules_version": "rules-v0.1"}, db))
    assert delete_assessments([ids[0], ids[2]], db) == 2
    assert [r["reference"] for r in list_assessments(db)] == ["B"]
    assert delete_assessments([], db) == 0
    assert delete_assessments([9999], db) == 0

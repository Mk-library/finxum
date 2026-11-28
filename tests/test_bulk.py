from app.bulk import MAX_ROWS, TEMPLATE_CSV, parse_bulk_csv
from app.risk import calculate_risk
from datetime import date


def test_template_parses_cleanly_and_scores_match_risk_engine():
    result = parse_bulk_csv(TEMPLATE_CSV)
    assert not result.errors and not result.duplicates
    assert len(result.assessments) == 2
    expected = calculate_risk(48000, date(2026, 1, 15), date(2026, 3, 31), 2)
    second = result.assessments[1]
    assert second["score"] == expected.score
    assert second["risk_category"] == expected.category
    assert second["drivers"] == expected.drivers


def test_missing_columns_reported():
    result = parse_bulk_csv("reference,amount\nA,5\n")
    assert result.assessments == []
    assert "Missing required column" in result.errors[0]


def test_invalid_rows_reported_with_line_numbers_and_valid_rows_kept():
    text = (
        "reference,amount,issue_date,due_date,prior_late_payments\n"
        "OK-1,100,2026-01-01,2026-01-31,0\n"
        "BAD-DATE,100,01/01/2026,2026-01-31,0\n"
        "BAD-ORDER,100,2026-02-01,2026-01-01,0\n"
        "BAD-AMT,-5,2026-01-01,2026-01-31,0\n"
        ",100,2026-01-01,2026-01-31,0\n"
    )
    result = parse_bulk_csv(text)
    assert [a["reference"] for a in result.assessments] == ["OK-1"]
    assert len(result.errors) == 4
    assert result.errors[0].startswith("Line 3")


def test_duplicates_against_existing_and_within_file_are_skipped():
    text = (
        "reference,amount,issue_date,due_date,prior_late_payments\n"
        "A,100,2026-01-01,2026-01-31,0\n"
        "A,100,2026-01-01,2026-01-31,0\n"
        "B,100,2026-01-01,2026-01-31,0\n"
    )
    result = parse_bulk_csv(text, existing_references={"B"})
    assert [a["reference"] for a in result.assessments] == ["A"]
    assert result.duplicates == ["A", "B"]


def test_row_limit_enforced():
    header = "reference,amount,issue_date,due_date,prior_late_payments\n"
    body = "".join(f"R{i},100,2026-01-01,2026-01-31,0\n" for i in range(MAX_ROWS + 5))
    result = parse_bulk_csv(header + body)
    assert len(result.assessments) == MAX_ROWS
    assert any("Row limit" in e for e in result.errors)


def test_bad_date_message_is_readable():
    text = (
        "reference,amount,issue_date,due_date,prior_late_payments\n"
        "X,100,not-a-date,2026-01-31,0\n"
    )
    assert "issue_date must be a date like 2026-01-31" in parse_bulk_csv(text).errors[0]

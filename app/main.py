"""Streamlit MVP for FinXum."""

from datetime import date, timedelta
import json
from pathlib import Path
import sys
import time

import math

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Make this module safe to launch directly with Streamlit from app/main.py.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from app.analytics import category_counts, summary_stats
from app.bulk import TEMPLATE_CSV, parse_bulk_csv
from app.config import DB_PATH, DISCLAIMER, RULES_VERSION
from app.database import delete_assessments, initialize, list_assessments, save_assessment
from app.demo_loader import load_synthetic_assessments
from app.filters import CATEGORY_BADGES, filter_assessments, monthly_trend, to_csv
from app.risk import calculate_risk

_CATEGORY_COLORS = {"Low": "#2ca02c", "Medium": "#ff7f0e", "High": "#d62728"}
_MAX_SUBMISSIONS_PER_WINDOW = 5
_SUBMISSION_WINDOW_SECONDS = 60

st.set_page_config(page_title="FinXum", page_icon="📊", layout="wide")
initialize(DB_PATH)

st.title("FinXum")
st.caption("Financial risk analysis and invoice intelligence prototype")
st.warning(DISCLAIMER)
if "://" not in DB_PATH:
    st.warning(
        "Storage notice: this deployment is using local, non-persistent "
        "storage. History and analytics data can be lost on redeploy or "
        "restart. Set the DATABASE_URL environment variable to a persistent "
        "database to remove this notice.",
        icon="⚠️",
    )


def _flash(message: str) -> None:
    """Queue a toast to show after the next rerun."""
    st.session_state["flash"] = message


def _amount_bounds(rows: list[dict]) -> tuple[float, float]:
    amounts = [row["amount"] for row in rows]
    return float(math.floor(min(amounts))), float(math.ceil(max(amounts)))


def _table_frame(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "ID": row["id"],
                "Reference": row["reference"],
                "Amount": row["amount"],
                "Score": row["score"],
                "Category": CATEGORY_BADGES.get(row["risk_category"], row["risk_category"]),
                "Issued": row["issue_date"],
                "Due": row["due_date"],
                "Rules": row["rules_version"],
                "Created": row["created_at"],
            }
            for row in rows
        ]
    )


_TABLE_COLUMNS = {
    "Amount": st.column_config.NumberColumn(format="%.2f"),
    "Score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d"),
}


def _score_gauge(score: int, category: str) -> go.Figure:
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            title={"text": f"{category} risk"},
            gauge={
                "axis": {"range": [0, 100]},
                "bar": {"color": _CATEGORY_COLORS[category]},
                "steps": [
                    {"range": [0, 30], "color": "rgba(44,160,44,0.25)"},
                    {"range": [30, 60], "color": "rgba(255,127,14,0.25)"},
                    {"range": [60, 100], "color": "rgba(214,39,40,0.25)"},
                ],
            },
        )
    )
    fig.update_layout(height=260, margin={"t": 60, "b": 10, "l": 30, "r": 30})
    return fig


def _sensitivity_chart(xs, scores, current_x, current_score, x_label, title) -> go.Figure:
    fig = px.line(x=xs, y=scores, markers=True, labels={"x": x_label, "y": "Demo risk score"}, title=title)
    fig.add_scatter(
        x=[current_x], y=[current_score], mode="markers", name="Current input",
        marker={"size": 14, "color": "#d62728", "symbol": "diamond"},
    )
    fig.update_yaxes(range=[0, 105])
    fig.update_layout(height=300, showlegend=False, margin={"t": 50, "b": 20})
    return fig


if "flash" in st.session_state:
    st.toast(st.session_state.pop("flash"))

page = st.sidebar.radio("Navigate", ["New Assessment", "History", "Analytics", "Methodology"])

if page == "New Assessment":
    st.header("New Assessment")
    st.caption("The score updates live as you change the inputs. Nothing is stored until you save.")
    left, right = st.columns([1, 1.3])

    with left:
        reference = st.text_input("Invoice / business reference", value="DEMO-001")
        amount = st.number_input("Invoice amount", min_value=0.01, value=10000.0, step=1000.0)
        issue_date = st.date_input("Issue date", value=date.today())
        due_date = st.date_input("Due date", value=date.today() + timedelta(days=30))
        prior_late_payments = st.number_input("Prior late payments", min_value=0, value=0, step=1)

    result = None
    input_error = None
    try:
        result = calculate_risk(amount, issue_date, due_date, prior_late_payments)
    except ValueError as exc:
        input_error = str(exc)

    with left:
        save_clicked = st.button("Save assessment", type="primary", disabled=result is None)
        if save_clicked and result is not None:
            now = time.monotonic()
            recent = [
                t for t in st.session_state.get("submission_times", [])
                if now - t < _SUBMISSION_WINDOW_SECONDS
            ]
            rate_limited = len(recent) >= _MAX_SUBMISSIONS_PER_WINDOW
            if not rate_limited:
                recent.append(now)
            st.session_state.submission_times = recent

            if rate_limited:
                st.error(
                    f"Too many assessments submitted (max {_MAX_SUBMISSIONS_PER_WINDOW} "
                    f"per {_SUBMISSION_WINDOW_SECONDS}s). Please wait and try again."
                )
            else:
                assessment_id = save_assessment(
                    {
                        "reference": reference.strip() or "UNSPECIFIED",
                        "amount": amount,
                        "issue_date": issue_date.isoformat(),
                        "due_date": due_date.isoformat(),
                        "prior_late_payments": prior_late_payments,
                        "score": result.score,
                        "risk_category": result.category,
                        "drivers": result.drivers,
                        "rules_version": result.rules_version,
                    },
                    DB_PATH,
                )
                st.success(f"Assessment #{assessment_id} saved.")

    with right:
        if input_error:
            st.error(input_error)
        else:
            result_tab, sensitivity_tab = st.tabs(["Result", "What-if sensitivity"])
            with result_tab:
                st.plotly_chart(_score_gauge(result.score, result.category), width="stretch")
                st.write("**Principal drivers**")
                for driver in result.drivers:
                    st.write(f"- {driver}")
                breakdown = pd.DataFrame(result.breakdown, columns=["Factor", "Points"])
                breakdown_fig = px.bar(
                    breakdown, x="Points", y="Factor", orientation="h", text="Points",
                    title="Where the score comes from",
                )
                breakdown_fig.update_layout(height=max(170, 70 + 50 * len(breakdown)), yaxis={"autorange": "reversed"})
                st.plotly_chart(breakdown_fig, width="stretch")
                if sum(points for _, points in result.breakdown) > 100:
                    st.caption("Raw points exceed 100; the final score is capped at 100.")
                st.caption(f"Rules version: {RULES_VERSION}")
            with sensitivity_tab:
                st.caption("How the score would change if one input moved, holding the others fixed.")
                term_days = list(range(0, 125, 5))
                term_scores = [
                    calculate_risk(amount, issue_date, issue_date + timedelta(days=d), prior_late_payments).score
                    for d in term_days
                ]
                current_term = (due_date - issue_date).days
                st.plotly_chart(
                    _sensitivity_chart(
                        term_days, term_scores, current_term, result.score,
                        "Payment term (days)", "Score vs. payment term",
                    ),
                    width="stretch",
                )
                late_counts = list(range(0, 7))
                late_scores = [calculate_risk(amount, issue_date, due_date, n).score for n in late_counts]
                st.plotly_chart(
                    _sensitivity_chart(
                        late_counts, late_scores, prior_late_payments, result.score,
                        "Prior late payments", "Score vs. prior late payments",
                    ),
                    width="stretch",
                )

elif page == "History":
    st.header("Assessment History")
    rows = list_assessments(DB_PATH)
    if not rows:
        st.info("No assessments yet. Create one from New Assessment.")
    else:
        c1, c2, c3, c4 = st.columns(4)
        search = c1.text_input("Search reference", placeholder="e.g. SYNTH-")
        categories = c2.multiselect("Category", list(CATEGORY_BADGES), default=list(CATEGORY_BADGES))
        score_range = c3.slider("Score range", 0, 100, (0, 100))
        amount_lo, amount_hi = _amount_bounds(rows)
        if amount_lo < amount_hi:
            amount_range = c4.slider("Amount range", amount_lo, amount_hi, (amount_lo, amount_hi))
        else:
            amount_range = (amount_lo, amount_hi)

        filtered = filter_assessments(
            rows,
            categories=categories,
            min_score=score_range[0],
            max_score=score_range[1],
            min_amount=amount_range[0],
            max_amount=amount_range[1],
            search=search,
        )
        st.caption(f"Showing {len(filtered)} of {len(rows)} assessments. Click rows to select them.")

        if not filtered:
            st.info("No assessments match the current filters.")
        else:
            generation = st.session_state.get("history_generation", 0)
            event = st.dataframe(
                _table_frame(filtered),
                width="stretch",
                hide_index=True,
                column_config=_TABLE_COLUMNS,
                on_select="rerun",
                selection_mode="multi-row",
                key=f"history_table_{generation}",
            )
            st.download_button(
                "Download filtered results (CSV)",
                to_csv(filtered),
                file_name="finxum_assessments.csv",
                mime="text/csv",
            )

            selected = [filtered[i] for i in event.selection.rows if i < len(filtered)]
            if len(selected) == 1:
                item = selected[0]
                st.subheader(f"Assessment #{item['id']} · {item['reference']}")
                d1, d2, d3, d4 = st.columns(4)
                d1.metric("Score", item["score"])
                d2.metric("Category", item["risk_category"])
                d3.metric("Amount", f"{item['amount']:,.2f}")
                d4.metric("Late payments", item["prior_late_payments"])
                st.write("**Principal drivers**")
                for driver in json.loads(item["drivers"]):
                    st.write(f"- {driver}")
                st.caption(
                    f"Issued {item['issue_date']} · due {item['due_date']} · "
                    f"{item['rules_version']} · created {item['created_at']}"
                )
            if selected:
                confirm = st.checkbox(f"Confirm: permanently delete {len(selected)} selected assessment(s)")
                if st.button("Delete selected", disabled=not confirm):
                    removed = delete_assessments([item["id"] for item in selected], DB_PATH)
                    st.session_state["history_generation"] = generation + 1
                    _flash(f"Deleted {removed} assessment(s).")
                    st.rerun()

elif page == "Analytics":
    st.header("Analytics")
    st.caption(
        "Portfolio-level view of stored assessments. All scores shown here were "
        "computed by calculate_risk() when each assessment was created or loaded."
    )

    if st.button("Load 25 Synthetic Demo Assessments"):
        with st.spinner("Scoring and saving synthetic scenarios..."):
            load_result = load_synthetic_assessments(DB_PATH)
        if load_result.loaded:
            st.success(f"Loaded {load_result.loaded} new synthetic demo assessment(s).")
        if load_result.skipped:
            st.info(
                f"Skipped {load_result.skipped} synthetic demo assessment(s) already "
                "present (duplicate prevention)."
            )

    rows = list_assessments(DB_PATH)

    with st.expander("Bulk upload invoices (CSV)"):
        st.write(
            "Upload a CSV with columns `reference, amount, issue_date, due_date, "
            "prior_late_payments` (dates as YYYY-MM-DD). Every row is scored by "
            "calculate_risk(); references that already exist are skipped."
        )
        st.download_button(
            "Download CSV template", TEMPLATE_CSV, file_name="finxum_bulk_template.csv", mime="text/csv"
        )
        upload = st.file_uploader("CSV file", type="csv")
        if upload is not None:
            if upload.size > 1_000_000:
                st.error("File is too large (limit 1 MB).")
            else:
                parsed = parse_bulk_csv(
                    upload.getvalue().decode("utf-8-sig", errors="replace"),
                    {row["reference"] for row in rows},
                )
                st.write(
                    f"**{len(parsed.assessments)}** ready to save · "
                    f"**{len(parsed.duplicates)}** duplicate reference(s) skipped · "
                    f"**{len(parsed.errors)}** invalid row(s)"
                )
                for message in parsed.errors[:10]:
                    st.warning(message)
                if parsed.assessments:
                    st.dataframe(
                        pd.DataFrame(parsed.assessments)[
                            ["reference", "amount", "issue_date", "due_date", "score", "risk_category"]
                        ],
                        hide_index=True,
                        width="stretch",
                    )
                    if st.button(f"Save {len(parsed.assessments)} assessment(s)"):
                        with st.spinner("Saving..."):
                            for assessment in parsed.assessments:
                                save_assessment(assessment, DB_PATH)
                        _flash(f"Saved {len(parsed.assessments)} assessment(s) from CSV.")
                        st.rerun()

    if not rows:
        st.info(
            "No assessments yet. Create one from New Assessment, or click "
            "'Load 25 Synthetic Demo Assessments' above."
        )
    else:
        f1, f2, f3 = st.columns(3)
        categories = f1.multiselect("Category", list(CATEGORY_BADGES), default=list(CATEGORY_BADGES))
        issued = sorted(date.fromisoformat(row["issue_date"]) for row in rows)
        if issued[0] < issued[-1]:
            picked = f2.date_input(
                "Issue date range", value=(issued[0], issued[-1]),
                min_value=issued[0], max_value=issued[-1],
            )
            # While a range is half-picked, date_input returns a 1-tuple.
            picked = tuple(picked) if isinstance(picked, (tuple, list)) else (picked,)
            issued_from, issued_to = picked[0], picked[-1]
        else:
            issued_from = issued_to = issued[0]
        amount_lo, amount_hi = _amount_bounds(rows)
        if amount_lo < amount_hi:
            amount_range = f3.slider("Amount range", amount_lo, amount_hi, (amount_lo, amount_hi))
        else:
            amount_range = (amount_lo, amount_hi)

        base_rows = filter_assessments(
            rows,
            categories=categories,
            min_amount=amount_range[0],
            max_amount=amount_range[1],
            issued_from=issued_from,
            issued_to=issued_to,
        )

        if not base_rows:
            st.info("No assessments match the current filters.")
        else:
            metrics_box = st.container()

            generation = st.session_state.get("analytics_generation", 0)
            counts = category_counts(base_rows)
            category_fig = px.bar(
                x=list(counts.keys()),
                y=list(counts.values()),
                labels={"x": "Risk category", "y": "Assessments"},
                title="Assessments by risk category (click a bar to focus)",
                color=list(counts.keys()),
                color_discrete_map=_CATEGORY_COLORS,
            )
            chart_event = st.plotly_chart(
                category_fig,
                width="stretch",
                on_select="rerun",
                selection_mode="points",
                key=f"category_chart_{generation}",
            )
            focus = sorted({p.get("x") for p in chart_event.selection.points if p.get("x") in CATEGORY_BADGES})
            if focus:
                note, clear = st.columns([4, 1])
                note.info(f"Focused on: {', '.join(focus)}. All figures below reflect this selection.")
                if clear.button("Clear focus"):
                    st.session_state["analytics_generation"] = generation + 1
                    st.rerun()

            shown = filter_assessments(base_rows, categories=focus) if focus else base_rows
            df = pd.DataFrame(shown)

            stats = summary_stats(shown)
            with metrics_box:
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Assessments", stats["count"])
                col2.metric("Average score", f"{stats['average_score']:.1f}")
                col3.metric("Min score", stats["min_score"])
                col4.metric("Max score", stats["max_score"])

            hist_col, scatter_col = st.columns(2)
            hist_col.plotly_chart(
                px.histogram(
                    df, x="score", nbins=10, color="risk_category",
                    color_discrete_map=_CATEGORY_COLORS,
                    labels={"score": "Demo risk score", "risk_category": "Risk category"},
                    title="Score distribution",
                ),
                width="stretch",
            )
            scatter_col.plotly_chart(
                px.scatter(
                    df, x="amount", y="score", color="risk_category", hover_name="reference",
                    color_discrete_map=_CATEGORY_COLORS,
                    labels={"amount": "Invoice amount", "score": "Demo risk score", "risk_category": "Risk category"},
                    title="Invoice amount vs. demo risk score",
                ),
                width="stretch",
            )

            trend = pd.DataFrame(monthly_trend(shown))
            trend_fig = px.line(
                trend, x="month", y="average_score", markers=True, hover_data=["count"],
                labels={"month": "Invoice issue month", "average_score": "Average score"},
                title="Average score by invoice issue month",
            )
            trend_fig.update_yaxes(range=[0, 100])
            st.plotly_chart(trend_fig, width="stretch")

            st.subheader("Matching assessments")
            st.dataframe(_table_frame(shown), width="stretch", hide_index=True, column_config=_TABLE_COLUMNS)

    st.caption(
        "All synthetic demo data is clearly labelled with 'SYNTH-' references "
        "and represents no real customers, invoices, or payment behaviour."
    )

elif page == "Methodology":
    st.header("Methodology")
    st.write(
        "FinXum currently uses a deliberately simple deterministic baseline. "
        "The score starts at 10 and adds documented points for extended payment terms, "
        "invoice amount bands, and prior late-payment history. The final score is capped at 100."
    )
    st.write("**Categories:** Low < 30, Medium 30–59, High ≥ 60.")
    st.write(f"**Rules version:** {RULES_VERSION}")
    st.write(
        "This baseline is for demonstration and software-engineering purposes. "
        "It has no claimed predictive accuracy and must not be used as a real credit decision."
    )
    st.write(
        "See `docs/methodology.md` for the full scoring rationale, the synthetic "
        "demo scenario design, and the duplicate-prevention approach used by the "
        "Analytics page's demo loader."
    )

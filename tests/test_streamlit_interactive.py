from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app" / "main.py"

def _fresh(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return AppTest.from_file(APP_PATH).run(timeout=30)


def _load_demo(app):
    app.sidebar.radio[0].set_value("Analytics").run(timeout=30)
    app.button[0].click().run(timeout=30)
    assert not app.exception
    return app


def test_new_assessment_scores_live_without_saving(tmp_path, monkeypatch):
    app = _fresh(tmp_path, monkeypatch)
    assert not app.exception
    assert not app.success  # nothing saved just by viewing

    app.number_input[1].set_value(3).run(timeout=30)  # prior late payments
    assert not app.exception
    assert any("Repeated prior late payments" in m.value for m in app.markdown)

    app.sidebar.radio[0].set_value("History").run(timeout=30)
    assert app.info  # still empty: live preview did not persist


def test_invalid_dates_disable_save_and_show_error(tmp_path, monkeypatch):
    from datetime import date, timedelta

    app = _fresh(tmp_path, monkeypatch)
    app.date_input[1].set_value(date.today() - timedelta(days=5)).run(timeout=30)
    assert not app.exception
    assert app.button[0].disabled
    assert any("Due date cannot be before issue date" in e.value for e in app.error)


def test_history_filters_narrow_the_table(tmp_path, monkeypatch):
    app = _load_demo(_fresh(tmp_path, monkeypatch))
    app.sidebar.radio[0].set_value("History").run(timeout=30)
    assert len(app.dataframe[0].value) == 25

    app.multiselect[0].set_value(["High"]).run(timeout=30)
    assert not app.exception
    shown = app.dataframe[0].value
    assert 0 < len(shown) < 25
    assert all("High" in c for c in shown["Category"])


def test_history_search_with_no_match_shows_message(tmp_path, monkeypatch):
    app = _load_demo(_fresh(tmp_path, monkeypatch))
    app.sidebar.radio[0].set_value("History").run(timeout=30)
    app.text_input[0].set_value("zzz-no-such-ref").run(timeout=30)
    assert not app.exception
    assert any("No assessments match" in i.value for i in app.info)
    assert len(app.dataframe) == 0


def test_analytics_filters_update_metrics(tmp_path, monkeypatch):
    app = _load_demo(_fresh(tmp_path, monkeypatch))
    assert app.metric[0].value == "25"

    app.multiselect[0].set_value(["High"]).run(timeout=30)
    assert not app.exception
    assert 0 < int(app.metric[0].value) < 25

    app.multiselect[0].set_value([]).run(timeout=30)
    assert not app.exception
    assert any("No assessments match" in i.value for i in app.info)


def test_analytics_charts_render_with_data(tmp_path, monkeypatch):
    app = _load_demo(_fresh(tmp_path, monkeypatch))
    assert not app.exception
    assert app.subheader[0].value == "Matching assessments"


def test_entrypoint_renders_again_on_every_rerun(tmp_path, monkeypatch):
    """Regression: `import app.main` rendered once, then a blank page on reruns."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    entrypoint = Path(__file__).resolve().parents[1] / "streamlit_app.py"

    app = AppTest.from_file(entrypoint).run(timeout=30)
    assert app.title[0].value == "FinXum"

    app.run(timeout=30)
    assert not app.exception
    assert app.title[0].value == "FinXum"

    app.sidebar.radio[0].set_value("Methodology").run(timeout=30)
    assert not app.exception
    assert app.header[0].value == "Methodology"

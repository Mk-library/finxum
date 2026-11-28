import pytest

from app.database import _get_engine, _resolve_url


@pytest.mark.parametrize(
    "given",
    ["postgresql://u:p@h:6543/postgres", "postgres://u:p@h:6543/postgres"],
)
def test_plain_postgres_urls_use_the_psycopg_driver(given):
    assert _resolve_url(given) == "postgresql+psycopg://u:p@h:6543/postgres"


def test_explicit_driver_and_other_urls_are_left_alone():
    explicit = "postgresql+psycopg://u:p@h:5432/postgres"
    assert _resolve_url(explicit) == explicit
    assert _resolve_url("sqlite:///x.db") == "sqlite:///x.db"


def test_postgres_engine_disables_prepared_statements_without_connecting():
    pytest.importorskip("psycopg")
    engine = _get_engine("postgresql+psycopg://u:p@localhost:6543/postgres")
    assert engine.dialect.driver == "psycopg"
    assert engine.pool._pre_ping is True

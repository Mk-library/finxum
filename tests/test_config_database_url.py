import importlib

import app.config as config


def _reload(monkeypatch, env=None, secrets=None):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    if env is not None:
        monkeypatch.setenv("DATABASE_URL", env)
    import streamlit as st

    monkeypatch.setattr(st, "secrets", secrets if secrets is not None else {}, raising=False)
    return importlib.reload(config).DB_PATH


def test_defaults_to_local_sqlite(monkeypatch):
    assert _reload(monkeypatch) == "finxum.db"


def test_environment_variable_wins(monkeypatch):
    assert _reload(monkeypatch, env="postgresql://e", secrets={"DATABASE_URL": "postgresql://s"}) == "postgresql://e"


def test_falls_back_to_streamlit_secrets(monkeypatch):
    assert _reload(monkeypatch, secrets={"DATABASE_URL": "postgresql://s"}) == "postgresql://s"


def test_broken_secrets_do_not_crash(monkeypatch):
    class Broken:
        def get(self, *_):
            raise FileNotFoundError("no secrets.toml")

    assert _reload(monkeypatch, secrets=Broken()) == "finxum.db"


def teardown_module(module):
    importlib.reload(config)

"""Application configuration."""

import os

APP_VERSION = "0.1.0"
RULES_VERSION = "rules-v0.1"

# A plain filesystem path (e.g. "finxum.db") stores to a local SQLite file —
# fine for dev/tests, but not durable on hosts with an ephemeral filesystem
# (e.g. Streamlit Community Cloud resets local disk on redeploy/restart).
# Setting DATABASE_URL to a SQLAlchemy URL (e.g.
# "postgresql+psycopg://user:pass@host/db") switches to that database
# instead, with no other code changes required.
def _read_database_url() -> str:
    """DATABASE_URL from the environment, else from Streamlit secrets.

    Streamlit Cloud's "Secrets" box is the usual place to set it; reading
    st.secrets directly means it works even if the platform does not also
    export top-level secrets as environment variables.
    """
    from_env = os.environ.get("DATABASE_URL")
    if from_env:
        return from_env
    try:
        import streamlit as st

        from_secrets = st.secrets.get("DATABASE_URL")
        if from_secrets:
            return str(from_secrets)
    except Exception:
        # No secrets file / not running under Streamlit: fall back to SQLite.
        pass
    return "finxum.db"


DB_PATH = _read_database_url()

DISCLAIMER = (
    "Educational/demo prototype. Not financial advice and not a real credit decision system."
)

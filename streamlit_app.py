"""Stable Streamlit Cloud entrypoint for FinXum.

Streamlit re-executes this file on every interaction. A plain
`import app.main` would only run the UI the first time (Python caches the
imported module), leaving a blank page on every later rerun, so the UI
script is executed explicitly each time instead.
"""

import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).resolve().parent / "app" / "main.py"), run_name="__main__")

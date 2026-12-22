"""Streamlit Community Cloud entry point. Never enable private company data."""
from pathlib import Path
from runpy import run_path

run_path(str(Path(__file__).parent / "app" / "app.py"),
         init_globals={"PUBLIC_DEMO": True}, run_name="__main__")

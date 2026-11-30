from pathlib import Path

import streamlit as st


CSS_PATH = Path(__file__).resolve().parent / "assets" / "ui" / "common.css"


def apply_styles():
    css = CSS_PATH.read_text(encoding="utf-8")
    st.markdown(f"<style>\n{css}</style>", unsafe_allow_html=True)

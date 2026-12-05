"""Shared constants, cached analysis calls and small UI helpers used by all pages."""
import html
import re
import time

import pandas as pd
import streamlit as st

from arithsim import service

KINDS = {"add": "Adders", "mul_u": "Multipliers", "sub": "Subtractors",
         "mul_s": "Signed multipliers", "cmp": "Compressors"}
GOALS = {"balanced": "Balanced", "high_speed": "Fastest", "low_power": "Lowest power",
         "low_area": "Smallest", "min_pdp": "Most efficient"}
GOAL_TEXT = {"balanced": "balanced performance", "high_speed": "speed", "low_power": "low power",
             "low_area": "small size", "min_pdp": "energy efficiency"}
KEYS = ("delay_ps", "area_um2", "power_uW", "pdp_fJ")
ACCENT, TEAL, GREY, ORANGE = "#6366f1", "#14b8a6", "#94a3b8", "#f97316"
DEFAULTS = dict(kind="add", goal="balanced", width=16, vectors=2048, method="topsis")


# ---------- session state ----------
def settings():
    """User preferences for this session (defaults for the explorer, power vectors, ranking method)."""
    return st.session_state.setdefault("settings", dict(DEFAULTS))


def active_lib_text():
    """Liberty text loaded in Settings, or None (illustrative cell data)."""
    return st.session_state.get("lib_text")


def go(page):
    st.session_state["page"] = page


def log_activity(label, result, detail=""):
    """Append to the recent-activity list, skipping repeats of the same result."""
    key = (label, result, detail)
    if st.session_state.get("_last_act") == key:
        return
    st.session_state["_last_act"] = key
    acts = st.session_state.setdefault("activity", [])
    acts.insert(0, dict(Time=time.strftime("%H:%M:%S"), Action=label, Result=result, Detail=detail))
    del acts[25:]


# ---------- cached analysis ----------
@st.cache_data(show_spinner="Building, verifying and measuring every design...")
def cached_run(kind, n, archs, vectors, approx, preset, custom, method, lib_text):
    return service.run(kind, n, list(archs), vectors, approx, preset,
                       dict(custom) if custom else None, method, lib_text)


@st.cache_data(show_spinner="Sweeping bit widths...")
def cached_scaling(kind, archs, widths, vectors, lib_text):
    return service.scaling(kind, list(archs), list(widths), vectors, lib_text)


@st.cache_data(show_spinner="Checking, measuring and ranking your design...")
def cached_custom(text, mode, expr, optimize, vectors, goal, lib_text, compare):
    return service.run_custom(text, mode, expr, optimize, vectors, goal, lib_text, compare)


# ---------- small view helpers ----------
def tile(label, value, sub=""):
    return (f'<div class="stat"><div class="l">{label}</div><div class="v">{value}</div>'
            f'<div class="d flat">{sub}</div></div>')


def ordinal(k):
    return f"{k}{'th' if 10 <= k % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(k % 10, 'th')}"


def page_header(title, subtitle=""):
    st.markdown(f'<div class="bf-title">{html.escape(title)}</div><div class="bf-sub">{html.escape(subtitle)}</div>',
                unsafe_allow_html=True)


# ---------- right-hand info panel ----------
def panel_text(content):
    """Plain-text version of panel HTML, used as context for the assistant."""
    text = re.sub(r"<h4>(.*?)</h4>", r"\n## \1\n", content)
    text = re.sub(r'<div class="kv"><span>(.*?)</span><span>(.*?)</span></div>', r"\1: \2\n", text)
    text = re.sub(r"<li>(.*?)</li>", r"- \1\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:3000]


def set_panel(content, context=None):
    """Set the info-panel HTML; the assistant receives `context` (or the panel text) as the description of the page."""
    st.session_state["panel"] = content
    st.session_state["context"] = context if context is not None else panel_text(content)


def kv_panel(title, rows):
    body = "".join(f'<div class="kv"><span>{html.escape(str(k))}</span><span>{html.escape(str(v))}</span></div>' for k, v in rows)
    return f'<div class="bf-panel"><h4>{html.escape(title)}</h4>{body}</div>'


def note_panel(title, lines):
    body = "".join(f"<li>{html.escape(x)}</li>" for x in lines)
    return f'<div class="bf-panel"><h4>{html.escape(title)}</h4><ul class="bf-list">{body}</ul></div>'


def legend_panel():
    dots = [("#6366f1", "Best pick"), ("#f97316", "Your saved design"), ("#14b8a6", "Not beaten on speed, size and power"),
            ("#94a3b8", "Others")]
    body = "".join(f'<div class="kv"><span><i class="dot" style="background:{c}"></i>{t}</span></div>' for c, t in dots)
    return f'<div class="bf-panel"><h4>Chart legend</h4>{body}</div>'


TIPS = {
    "home": ["Start with the Architecture explorer to rank the built-in designs.",
             "Use Custom design to verify and measure your own Verilog netlist.",
             "Load a Liberty file in Settings to replace the illustrative cell data."],
    "learn": ["Metrics explains every column used in the rankings.",
              "The netlist reference lists the supported Verilog subset."],
    "settings": ["Defaults apply when the Architecture explorer opens.",
                 "A Liberty file loaded here is used by every page."],
    "account": ["Sessions last 8 hours and are validated by the BitForge gateway."],
    "system": ["The self-test verifies every built-in design against its golden model."],
    "assistant": ["Use Ask AI in the top bar from any page to have it explain what is on screen.",
                  "Answers about numbers use the results currently shown."],
    "feedback": ["Ratings and comments help prioritise improvements.",
                 "Mention the page and what you expected to see."],
}


def default_panel(page):
    return note_panel("Tips", TIPS.get(page, ["Use the sidebar to switch between pages."]))

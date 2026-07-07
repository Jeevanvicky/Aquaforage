"""
app.py
TGK AquaForge HRMS - Interactive Streamlit front end (Agriculture / Irrigation theme)

Run with:  streamlit run app.py

=====================================================================
REDESIGN NOTES (this revision)
=====================================================================
Only the visual layer was touched in this pass: the CSS design system,
the hero banner, and the alignment rules for KPI / exec-summary /
report cards. Every chart, filter, chatbot, and export function below is
byte-for-byte the same logic as before — same data, same computations,
same download buttons. What changed:

  - Google Fonts "Inter" is now actually loaded (previously the CSS
    referenced 'Inter' but never imported it, so the browser silently
    fell back to the system font).
  - The hero banner had two competing background gradients fighting the
    photo, uneven padding, and an image strip that wrapped awkwardly on
    resize. Rebuilt as a single deliberate deep-navy-to-teal scrim over
    one photo, with a proper two-column grid (copy left, live-status +
    thumbnail rail right) that collapses cleanly on mobile.
  - KPI cards, executive-summary cards, and report cards previously
    misaligned inside st.columns() because Streamlit's column wrapper
    doesn't stretch children to equal height by default — the tallest
    card in a row set the row height and the rest looked short/clipped.
    Fixed globally by forcing stHorizontalBlock / column wrappers to
    align-items: stretch and giving every card `height: 100%`, so every
    row of cards now lines up edge-to-edge regardless of content length.
  - KPI numbers now use tabular figures (font-variant-numeric) so digits
    don't jitter/misalign during the count-up animation.
  - Nothing about *what* is computed changed: animated_counter(),
    chart_explainer(), yoy_growth(), safe_block(), the chatbot tab, and
    the export tab all call the exact same data/logic as before — only
    the markup/CSS they render through was rebuilt.

Sections:
  - Animated executive dashboard (premium hero + count-up KPI cards with
    icon/trend/status)
  - Executive summary strip (health / payroll / hiring / retention /
    attrition / recommendations / risks / priority actions)
  - Interactive Plotly charts, each with a 4-part explanation box
    (What / Insight / Business meaning / Recommended action) + per-chart
    view controls
  - Natural-language chatbot over the HR data, with a categorized
    "what can I ask" help panel
  - CSV export center, presented as report cards (directory, department,
    salary, resignation, custom)
"""

import io
import traceback
import uuid
from datetime import date, datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from db_utils import (
    load_all_data, refresh_data, test_connection, COMPANY_NAME,
    format_currency, format_currency_short, format_percent,
)
from chatbot_engine import HRChatbot

# =============================================================================
# PAGE CONFIG
# =============================================================================
st.set_page_config(
    page_title="TGK AquaForge | HR Intelligence",
    page_icon="🌾",
    layout="wide",
    initial_sidebar_state="expanded",
)

# =============================================================================
# THEME - Water + Greenery premium palette (single design language, reused
# for every card / chart / badge in the app — no ad-hoc colors elsewhere)
# =============================================================================
DEEP_GREEN = "#1E4B3D"     # primary - deep foliage, refined pine
LEAF_GREEN = "#5E9C7E"     # secondary - healthy crop green, softened for a lighter surface
WATER_BLUE = "#3E7FA3"     # accent - irrigation / drip water
SKY_BLUE = "#8FCBD6"       # accent - sky / rain, airier
DEEP_WATER = "#1B4A54"     # accent - deep water teal
SOIL_BROWN = "#A9714F"     # accent - earth / soil (used sparingly, risk/attrition cues)
WHEAT_GOLD = "#C99A2E"     # accent - harvest gold, warmer & less saturated
SKY_MIST = "#EAF3EC"       # light backgrounds
INK = "#1E2E28"
PAPER = "#FBF9F3"          # premium warm-ivory canvas
PALETTE = [DEEP_GREEN, WATER_BLUE, WHEAT_GOLD, LEAF_GREEN, SKY_BLUE, SOIL_BROWN]

STATUS_COLORS = {
    "healthy": LEAF_GREEN,
    "watch": WHEAT_GOLD,
    "action": SOIL_BROWN,
    "neutral": WATER_BLUE,
}

CUSTOM_CSS = f"""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,400;9..144,500;9..144,600;9..144,700&family=Inter:wght@400;500;600;700;800;900&family=IBM+Plex+Mono:wght@500;600&display=swap');

    html, body, [class*="css"] {{
        font-family: 'Inter', 'Segoe UI', sans-serif;
        font-feature-settings: "tnum" 1, "cv02" 1;
    }}
    #MainMenu, footer {{visibility: hidden;}}

    /* ---- Premium ambient background: a calm, warm paper canvas with a
       faint "furrow" texture (diagonal field rows) as the page's one
       quiet signature, instead of a busy multi-gradient wash ---- */
    .stApp {{
        background: {PAPER};
        position: relative;
    }}
    .stApp::before {{
        content: "";
        position: fixed; inset: 0; z-index: -1; pointer-events: none;
        background:
            repeating-linear-gradient(
                115deg,
                rgba(30,75,61,0.035) 0px, rgba(30,75,61,0.035) 1.5px,
                transparent 1.5px, transparent 46px
            ),
            radial-gradient(circle at 88% 6%, rgba(62,127,163,0.09) 0%, transparent 42%),
            radial-gradient(circle at 6% 96%, rgba(201,154,46,0.07) 0%, transparent 40%);
        background-size: 100% 100%, 140% 140%, 140% 140%;
        animation: glowDrift 40s ease-in-out infinite;
    }}
    @keyframes glowDrift {{
        0%   {{ background-position: 0 0, 0% 0%, 100% 100%; }}
        50%  {{ background-position: 0 0, 30% 20%, 70% 80%; }}
        100% {{ background-position: 0 0, 0% 0%, 100% 100%; }}
    }}
    [data-testid="stAppViewContainer"], [data-testid="stMain"], .main, .block-container {{
        position: relative; z-index: 1;
    }}
    .block-container {{ overflow-x: hidden; padding-top: 1.6rem; max-width: 1360px; }}
    .js-plotly-plot, .plot-container {{ max-width: 100% !important; }}

    /* ---- GLOBAL ALIGNMENT FIX -------------------------------------------
       Streamlit's column wrapper does not stretch children to equal
       height by default, which is why rows of KPI / summary / report
       cards looked uneven. Forcing stretch + height:100% on every card
       class below makes every row line up regardless of content length. */
    div[data-testid="stHorizontalBlock"] {{
        align-items: stretch;
        gap: 1.1rem;
    }}
    div[data-testid="column"] {{
        display: flex;
        flex-direction: column;
    }}
    div[data-testid="column"] > div {{
        height: 100%;
    }}
    div[data-testid="stVerticalBlock"] {{ gap: 0.6rem; }}

    /* ---- Hero banner: the one deliberately bold, dark moment on an
       otherwise light page — a photo grounded by a deep scrim, framed
       with a thin harvest-gold hairline ---- */
    .hero {{
        position: relative;
        border-radius: 20px;
        overflow: hidden;
        margin-bottom: 1.4rem;
        box-shadow: 0 24px 48px rgba(30,75,61,0.16), 0 2px 0 {WHEAT_GOLD};
        background: #10241d;
    }}
    .hero-bg {{
        position: absolute; inset: 0;
        background-image: url("https://images.unsplash.com/photo-1500937386664-56d1dfef3854?q=80&w=1600&auto=format&fit=crop");
        background-size: cover; background-position: center;
        transform: scale(1.02);
    }}
    @media (hover: hover) and (pointer: fine) {{
        .hero-bg {{ background-attachment: fixed; }}
    }}
    .hero-scrim {{
        position: absolute; inset: 0;
        background: linear-gradient(100deg, rgba(16,36,29,0.95) 10%, rgba(16,36,29,0.80) 45%, rgba(27,74,84,0.42) 100%);
    }}
    .hero-ripple {{
        position: absolute; left: -10%; right: -10%; bottom: -18px; height: 54px;
        background: repeating-linear-gradient(
            100deg,
            rgba(234,243,236,0.18) 0px, rgba(234,243,236,0.18) 40px,
            rgba(62,127,163,0.16) 40px, rgba(62,127,163,0.16) 80px
        );
        border-radius: 50%;
        animation: ripple 8s linear infinite;
        opacity: 0.45;
    }}
    @keyframes ripple {{
        0%   {{ transform: translateX(0) scaleY(1); }}
        50%  {{ transform: translateX(-3%) scaleY(1.15); }}
        100% {{ transform: translateX(0) scaleY(1); }}
    }}
    .hero-grid {{
        position: relative; z-index: 2;
        display: grid;
        grid-template-columns: 1.5fr 1fr;
        gap: 2rem;
        align-items: center;
        padding: 2.6rem 2.6rem 1.5rem 2.6rem;
    }}
    .hero-copy .eyebrow {{
        display: inline-flex; align-items: center; gap: 0.45rem;
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.72rem; letter-spacing: 0.12em; text-transform: uppercase;
        color: #f2dfa0; background: rgba(255,255,255,0.08);
        border: 1px solid rgba(242,223,160,0.35);
        padding: 0.3rem 0.75rem; border-radius: 999px; margin-bottom: 0.9rem;
    }}
    .hero-copy h1 {{
        font-family: 'Fraunces', 'Inter', serif;
        color: #fbf9f3; font-size: 2.5rem; font-weight: 600; margin: 0;
        letter-spacing: -0.01em; line-height: 1.14;
    }}
    .hero-copy p {{
        color: #cfe0d6; font-size: 1.0rem; margin-top: 0.7rem; max-width: 46ch;
        line-height: 1.6;
    }}
    .hero-status-row {{
        display: flex; flex-wrap: wrap; gap: 0.55rem; margin-top: 1.2rem;
    }}
    .hero-status-pill {{
        display: inline-flex; align-items: center; gap: 0.4rem;
        padding: 0.34rem 0.85rem; border-radius: 999px; font-size: 0.76rem;
        font-weight: 600; background: rgba(255,255,255,0.08);
        border: 1px solid rgba(255,255,255,0.16); color: #eaf3ec;
        font-family: 'IBM Plex Mono', monospace;
    }}
    .live-dot {{
        width: 8px; height: 8px; border-radius: 50%; background: {LEAF_GREEN};
        box-shadow: 0 0 0 3px rgba(94,156,126,0.35);
        animation: pulseDot 2.2s ease-in-out infinite;
    }}
    @keyframes pulseDot {{
        0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.45; }}
    }}
    .hero-side {{
        display: flex; flex-direction: column; gap: 0.7rem;
        justify-self: end; width: 100%;
    }}
    .hero-side-label {{
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.68rem; letter-spacing: 0.1em; text-transform: uppercase;
        color: rgba(255,255,255,0.55); margin-bottom: 0.15rem;
    }}
    .hero-img-strip {{
        display: grid; grid-template-columns: repeat(5, 1fr); gap: 0.5rem;
    }}
    .hero-img-strip figure {{
        margin: 0; position: relative; border-radius: 12px; overflow: hidden;
        aspect-ratio: 4 / 3;
        border: 1px solid rgba(255,255,255,0.28);
        box-shadow: 0 6px 14px rgba(0,0,0,0.28);
    }}
    .hero-img-strip img {{
        width: 100%; height: 100%; object-fit: cover; display: block;
    }}
    .hero-img-strip figcaption {{
        position: absolute; left: 0; right: 0; bottom: 0;
        font-size: 0.56rem; color: #fff; text-align: center;
        background: linear-gradient(0deg, rgba(0,0,0,0.65), transparent);
        padding: 0.2rem 0.15rem 0.15rem 0.15rem;
        line-height: 1.1;
    }}
    .hero-bottom-fade {{
        position: relative; z-index: 2; height: 26px;
        background: linear-gradient(180deg, transparent, rgba(16,36,29,0.18));
    }}

    /* ---- Premium paper KPI cards (identical surface for every card type) ---- */
    .kpi-card {{
        background: #ffffff;
        border: 1px solid #ece5d6;
        border-left: 3px solid {WHEAT_GOLD};
        border-radius: 16px;
        padding: 1.05rem 1.2rem;
        box-shadow: 0 4px 14px rgba(30,75,61,0.06);
        transition: transform 0.18s ease, box-shadow 0.18s ease;
        height: 100%;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        min-height: 138px;
        animation: slideIn 0.5s ease both;
    }}
    .kpi-card:hover {{ transform: translateY(-4px); box-shadow: 0 14px 26px rgba(30,75,61,0.12); }}
    @keyframes slideIn {{
        from {{ opacity: 0; transform: translateY(14px); }}
        to   {{ opacity: 1; transform: translateY(0); }}
    }}
    .kpi-top-row {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 0.5rem; }}
    .kpi-icon {{
        font-size: 1.05rem; width: 32px; height: 32px; border-radius: 9px;
        display: flex; align-items: center; justify-content: center; flex-shrink: 0;
        background: {SKY_MIST};
    }}
    .kpi-label {{
        font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.06em; color: #6b7d73;
        font-weight: 700; margin-bottom: 0.3rem; padding-top: 0.2rem;
        display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
    }}
    .kpi-value {{
        font-family: 'Fraunces', 'Inter', serif;
        font-size: 1.6rem; font-weight: 600; color: {INK}; line-height: 1.2; word-break: break-word;
        font-variant-numeric: tabular-nums; margin-top: 0.35rem;
    }}
    .kpi-sub {{
        font-size: 0.75rem; color: #7c8d82; margin-top: 0.15rem;
        display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
    }}
    .kpi-bottom-row {{ display: flex; align-items: center; flex-wrap: wrap; gap: 0.4rem; margin-top: 0.6rem; }}
    .trend-pill {{
        font-size: 0.7rem; font-weight: 700; padding: 0.14rem 0.55rem; border-radius: 999px;
        font-variant-numeric: tabular-nums;
    }}
    .trend-up {{ color: {DEEP_GREEN}; background: rgba(94,156,126,0.14); }}
    .trend-down {{ color: {SOIL_BROWN}; background: rgba(169,113,79,0.14); }}
    .trend-flat {{ color: #6d8579; background: rgba(109,133,121,0.10); }}
    .status-pill {{
        font-size: 0.66rem; font-weight: 700; padding: 0.14rem 0.6rem; border-radius: 999px;
        color: white; letter-spacing: 0.02em;
    }}

    .section-title {{
        font-family: 'Fraunces', 'Inter', serif;
        font-size: 1.2rem; font-weight: 600; color: {INK};
        margin: 1.6rem 0 0.75rem 0; border-left: 4px solid {WHEAT_GOLD};
        padding-left: 0.65rem; display: flex; align-items: center; gap: 0.5rem;
    }}

    /* ---- explanation box under each chart: What / Insight / Meaning / Action ---- */
    .explain-box {{
        background: #ffffff;
        border: 1px solid #e7e0d0; border-left: 5px solid {WATER_BLUE};
        border-radius: 12px; padding: 0.9rem 1.15rem; margin: 0.5rem 0 1.4rem 0;
        font-size: 0.85rem; color: {INK}; line-height: 1.65;
        box-shadow: 0 2px 10px rgba(30,75,61,0.04);
    }}
    .explain-box b {{ color: {DEEP_GREEN}; }}
    .explain-box .action-line b {{ color: {WATER_BLUE}; }}

    .warn-box {{
        background: #fdf6e6; border: 1px solid #ecdca3; border-left: 5px solid {WHEAT_GOLD};
        border-radius: 12px; padding: 0.8rem 1rem; margin: 0.6rem 0; font-size: 0.85rem;
    }}

    /* ---- active-filter badges ---- */
    .filter-badge {{
        display: inline-block; padding: 0.3rem 0.8rem; margin: 0.15rem 0.3rem 0.15rem 0;
        background: linear-gradient(135deg, {DEEP_GREEN}, {WATER_BLUE});
        color: white; border-radius: 999px; font-size: 0.76rem; font-weight: 600;
        box-shadow: 0 3px 8px rgba(30,75,61,0.18);
    }}
    .filter-badge.neutral {{ background: #8a9a90; }}

    /* ---- executive summary ---- */
    .exec-wrap {{
        background: #ffffff;
        border: 1px solid #ece5d6; border-radius: 20px;
        padding: 1.3rem; margin-bottom: 1.4rem;
        box-shadow: 0 10px 26px rgba(30,75,61,0.07);
    }}
    .exec-card {{
        background: {SKY_MIST}; border-radius: 14px; padding: 0.9rem 1.05rem;
        border-left: 4px solid {WATER_BLUE}; height: 100%;
        display: flex; flex-direction: column;
    }}
    .exec-card .exec-title {{
        font-family: 'Fraunces', 'Inter', serif;
        font-size: 0.76rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em;
        color: {DEEP_GREEN}; margin-bottom: 0.4rem;
    }}
    .exec-card .exec-body {{ font-size: 0.85rem; color: {INK}; line-height: 1.55; }}

    /* ---- animated retention progress bar ---- */
    .progress-track {{
        width: 100%; height: 12px; border-radius: 999px; background: #e9e2d2;
        overflow: hidden; margin-top: 0.5rem; box-shadow: inset 0 1px 3px rgba(0,0,0,0.06);
    }}
    .progress-fill {{
        height: 100%; border-radius: 999px;
        background: linear-gradient(90deg, {LEAF_GREEN}, {WATER_BLUE});
        animation: fillBar 1.1s ease both;
        box-shadow: 0 0 10px rgba(94,156,126,0.4);
    }}
    @keyframes fillBar {{ from {{ width: 0%; }} }}

    /* ---- report / export cards ---- */
    .report-card {{
        background: #ffffff;
        border: 1px solid #ece5d6; border-left: 3px solid {LEAF_GREEN};
        border-radius: 16px; padding: 1rem 1.1rem; margin-bottom: 0.9rem;
        box-shadow: 0 4px 14px rgba(30,75,61,0.06);
    }}
    .report-card .report-head {{ display: flex; align-items: center; gap: 0.55rem; margin-bottom: 0.3rem; }}
    .report-card .report-icon {{
        font-size: 1.05rem; width: 30px; height: 30px; border-radius: 9px;
        display: flex; align-items: center; justify-content: center; flex-shrink: 0;
        background: {SKY_MIST};
    }}
    .report-card .report-title {{ font-family: 'Fraunces', 'Inter', serif; font-weight: 600; color: {INK}; font-size: 0.98rem; }}
    .report-card .report-desc {{ font-size: 0.8rem; color: #64766b; margin-bottom: 0.6rem; line-height: 1.4; }}

    /* ---- chat bubbles ---- */
    .chat-bubble-user {{
        background: {DEEP_GREEN}; color: white; padding: 0.7rem 1rem;
        border-radius: 14px 14px 2px 14px; margin: 0.4rem 0; max-width: 80%;
        margin-left: auto; font-size: 0.92rem;
    }}
    .chat-bubble-bot {{
        background: {SKY_MIST}; color: {INK}; padding: 0.7rem 1rem;
        border-radius: 14px 14px 14px 2px; margin: 0.4rem 0; max-width: 85%;
        font-size: 0.92rem; border: 1px solid #dde9e0;
    }}
    div[data-testid="stMetricValue"] {{ color: {INK}; }}
    .stButton>button {{ border-radius: 10px; }}
    section[data-testid="stSidebar"] {{
        background: linear-gradient(180deg, {PAPER}, #f3efe3);
        border-right: 1px solid #ece5d6;
    }}
    .sidebar-group-label {{
        font-size: 0.72rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.07em;
        color: {DEEP_GREEN}; margin: 1.0rem 0 0.35rem 0; opacity: 0.85;
    }}
    .sidebar-group-label:first-of-type {{ margin-top: 0.2rem; }}

    /* =========================================================
       RESPONSIVE BREAKPOINTS
       ========================================================= */
    @media (max-width: 900px) {{
        .hero-grid {{ grid-template-columns: 1fr; }}
        .hero-side {{ justify-self: stretch; }}
    }}
    @media (max-width: 768px) {{
        .hero-grid {{ padding: 2.0rem 1.4rem 1.2rem 1.4rem; gap: 1.2rem; }}
        .hero-copy h1 {{ font-size: 1.5rem; }}
        .hero-copy p {{ font-size: 0.9rem; }}
        .kpi-value {{ font-size: 1.32rem; }}
        .kpi-card {{ padding: 0.9rem 1rem; min-height: 122px; }}
        .js-plotly-plot, .plot-container {{ height: auto !important; }}
        .hero-img-strip {{ grid-template-columns: repeat(5, 1fr); }}
    }}
    @media (max-width: 480px) {{
        .hero-grid {{ padding: 1.5rem 1rem 1rem 1rem; }}
        .hero-copy h1 {{ font-size: 1.2rem; }}
        .hero-copy p {{ font-size: 0.82rem; }}
        .hero-copy .eyebrow, .hero-status-pill {{ font-size: 0.66rem; }}
        .hero-img-strip {{ grid-template-columns: repeat(3, 1fr); }}
        .kpi-label {{ font-size: 0.68rem; }}
        .kpi-value {{ font-size: 1.12rem; }}
        .kpi-sub {{ font-size: 0.68rem; }}
        .kpi-card {{ padding: 0.75rem 0.85rem; min-height: 108px; }}
        .section-title {{ font-size: 1rem; }}
        .exec-card {{ padding: 0.75rem 0.9rem; }}
    }}

    /* =========================================================
       REDUCED MOTION: turn every decorative animation off
       ========================================================= */
    @media (prefers-reduced-motion: reduce) {{
        .stApp::before,
        .hero-ripple,
        .kpi-card,
        .kpi-card:hover,
        .live-dot,
        .progress-fill {{
            animation: none !important;
            transition: none !important;
        }}
        .kpi-card:hover {{ transform: none !important; }}
    }}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Single script, injected once at the very bottom of the page, that drives
# every count-up KPI card. It never renders any styled markup itself (only
# a <script> tag, height=0) — it just reaches into window.parent.document,
# finds elements via the stable `.kpi-countup` class + data-* attributes,
# and animates their textContent. This keeps every KPI card's DOM/CSS in
# the main document (same st.markdown path as static cards), so cards in
# the same st.columns() row stay pixel-aligned no matter which ones animate.
COUNTUP_SCRIPT = """
<script>
(function() {
    const doc = window.parent.document;
    const reduceMotion = window.parent.matchMedia
        && window.parent.matchMedia('(prefers-reduced-motion: reduce)').matches;

    function animateEl(el) {
        if (el.dataset.animated === "true") return;
        el.dataset.animated = "true";

        const target = parseFloat(el.dataset.target);
        const prefix = el.dataset.prefix || "";
        const suffix = el.dataset.suffix || "";
        const decimals = parseInt(el.dataset.decimals || "0", 10);

        if (reduceMotion || isNaN(target)) {
            el.textContent = prefix + (decimals === 0
                ? Math.round(target).toLocaleString()
                : target.toFixed(decimals)) + suffix;
            return;
        }

        let start = null;
        const duration = 900;
        function step(ts) {
            if (!start) start = ts;
            const progress = Math.min((ts - start) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            const current = target * eased;
            el.textContent = prefix + (decimals === 0
                ? Math.round(current).toLocaleString()
                : current.toFixed(decimals)) + suffix;
            if (progress < 1) requestAnimationFrame(step);
        }
        requestAnimationFrame(step);
    }

    function scan() {
        doc.querySelectorAll('.kpi-countup').forEach(animateEl);
    }

    scan();
    const observer = new MutationObserver(scan);
    observer.observe(doc.body, { childList: true, subtree: true });
    setTimeout(function() { observer.disconnect(); }, 10000);
})();
</script>
"""


# =============================================================================
# SMALL HELPERS
# =============================================================================
def _flat(html_block):
    """
    Strips leading whitespace from every line of a multi-line HTML string.

    BUG FIX: st.markdown() runs its input through a Markdown parser before
    honoring unsafe_allow_html. Markdown treats any line indented 4+ spaces
    as a *code block* — so the neatly-indented multi-line f-strings used
    below (nested <div>s indented for readability) were being partially
    rendered as literal code (a grey box showing raw text like "</div>"
    instead of a real, styled card). Passing the HTML through this helper
    before unsafe_allow_html removes that indentation so every line starts
    at column 0, which keeps Markdown from ever treating it as code — the
    exact same tags/attributes are rendered, just without the accidental
    code-block trigger.
    """
    return "\n".join(line.strip() for line in html_block.split("\n"))


def animated_counter(label, value_text, sub="", accent=DEEP_GREEN, target_numeric=None,
                      prefix="", suffix="", delay=0.0, decimals=None, icon="📊",
                      trend=None, trend_dir=None, status=None, status_kind="neutral"):
    """
    KPI card: icon + label + large value + description + trend + status.
    Always rendered as a plain st.markdown() div (same DOM/CSS path as every
    other card, so columns stay pixel-aligned). When target_numeric is
    given, the value span carries data-* attributes that the single
    bottom-of-page COUNTUP_SCRIPT picks up to animate; the initial
    textContent is already the correctly-formatted final value, so the
    card looks correct even before the script runs (or if scripting is
    unavailable).

    trend / status are optional and only ever passed real, derived numbers
    from the currently filtered dataset — no invented figures.
    """
    cid = f"kpi-{uuid.uuid4().hex[:10]}"  # collision-proof, no hash-based id scheme
    if target_numeric is not None:
        if decimals is None:
            decimals = 0 if float(target_numeric) == int(target_numeric) else 1
        formatted = prefix + (
            f"{round(target_numeric):,}" if decimals == 0 else f"{target_numeric:.{decimals}f}"
        ) + suffix
        value_html = (
            f'<span class="kpi-countup" data-cid="{cid}" data-target="{target_numeric}" '
            f'data-prefix="{prefix}" data-suffix="{suffix}" data-decimals="{decimals}">'
            f'{formatted}</span>'
        )
    else:
        value_html = value_text

    bottom_html = ""
    if trend or status:
        trend_html = ""
        if trend:
            cls = {"up": "trend-up", "down": "trend-down"}.get(trend_dir, "trend-flat")
            arrow = {"up": "▲", "down": "▼"}.get(trend_dir, "◆")
            trend_html = f'<span class="trend-pill {cls}">{arrow} {trend}</span>'
        status_html = ""
        if status:
            bg = STATUS_COLORS.get(status_kind, WATER_BLUE)
            status_html = f'<span class="status-pill" style="background:{bg};">{status}</span>'
        bottom_html = f'<div class="kpi-bottom-row">{trend_html}{status_html}</div>'

    st.markdown(
        _flat(f"""<div class="kpi-card" data-cid="{cid}" style="animation-delay:{delay}s;">
                <div class="kpi-top-row">
                    <div class="kpi-label">{label}</div>
                    <div class="kpi-icon">{icon}</div>
                </div>
                <div class="kpi-value" style="color:{accent}">{value_html}</div>
                <div class="kpi-sub">{sub}</div>
                {bottom_html}
            </div>"""),
        unsafe_allow_html=True,
    )


def chart_explainer(question, x_desc, y_desc, insight, meaning="", action=""):
    """4-part plain-language box placed right under a chart: what it shows,
    axis legend, the takeaway, what it means for the business, and the
    recommended next action."""
    meaning_html = f"<br><b>Business meaning:</b> {meaning}" if meaning else ""
    action_html = f'<br><span class="action-line"><b>Recommended action:</b> {action}</span>' if action else ""
    st.markdown(
        _flat(f"""<div class="explain-box">
                <b>What this shows:</b> {question}<br>
                <b>X-axis:</b> {x_desc} &nbsp;•&nbsp; <b>Y-axis:</b> {y_desc}<br>
                <b>Key takeaway:</b> {insight}{meaning_html}{action_html}
            </div>"""),
        unsafe_allow_html=True,
    )


def progress_bar(pct, color_from=LEAF_GREEN, color_to=WATER_BLUE):
    pct = max(0, min(100, pct))
    st.markdown(
        _flat(f"""<div class="progress-track">
                <div class="progress-fill" style="width:{pct}%; background: linear-gradient(90deg, {color_from}, {color_to});"></div>
            </div>"""),
        unsafe_allow_html=True,
    )


def report_card(icon, title, desc):
    """Renders a report-card header (icon + title + description). The real
    st.download_button is rendered by the caller right after this, since
    Streamlit widgets can't nest inside raw HTML — the card's border/
    background visually group the header and the button together."""
    st.markdown(
        _flat(f"""<div class="report-card">
                <div class="report-head">
                    <span class="report-icon">{icon}</span>
                    <span class="report-title">{title}</span>
                </div>
                <div class="report-desc">{desc}</div>
            </div>"""),
        unsafe_allow_html=True,
    )


def yoy_growth(df, year_col, value_col, agg="sum"):
    """Real, data-derived year-over-year growth percentage. Returns
    (pct, latest_year, prev_year) or None if fewer than 2 years exist.
    Used both by the Payroll Growth chart and the executive summary /
    KPI trend pills, so the numbers always agree with each other."""
    if df is None or df.empty:
        return None
    g = df.groupby(year_col)[value_col].agg(agg).reset_index().sort_values(year_col)
    if len(g) < 2:
        return None
    prev_val = g[value_col].iloc[-2]
    latest_val = g[value_col].iloc[-1]
    if not prev_val:
        return None
    pct = (latest_val - prev_val) / prev_val * 100
    return pct, int(g[year_col].iloc[-1]), int(g[year_col].iloc[-2])


def safe_block(title, render_fn):
    """
    Runs render_fn() and catches any exception so one broken chart/query
    never takes down the rest of the page.
    """
    try:
        render_fn()
    except Exception as e:
        st.markdown(
            _flat(f"""<div class="warn-box">
                    ⚠️ <b>{title}</b> couldn't be generated right now ({type(e).__name__}: {e}).
                    The rest of the dashboard is unaffected — try the sidebar
                    "Refresh data" button, or check your filters.
                </div>"""),
            unsafe_allow_html=True,
        )
        with st.expander("Technical details"):
            st.code(traceback.format_exc())


def to_csv_bytes(df):
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")


def chart_download_button(df, label, filename, key):
    if df is not None and not df.empty:
        st.download_button(
            f"⬇️ {label}", to_csv_bytes(df), file_name=filename,
            mime="text/csv", key=key, use_container_width=True,
        )


# =============================================================================
# LOAD DATA (error-proofed, with a real retry path)
#
# load_all_data() is wrapped in @st.cache_data(ttl=300) so that ordinary
# reruns (sidebar filter changes, radio toggles, chat questions, etc.) never
# hit the database again — Streamlit reruns the whole script top-to-bottom
# on every interaction, so without this every checkbox click was re-querying
# Postgres. The cache is only invalidated explicitly, by the "Refresh data" /
# "Retry connection" buttons below, via _load_all_data_cached.clear().
# =============================================================================
@st.cache_data(ttl=300)
def _load_all_data_cached():
    return load_all_data()


if "data_error" not in st.session_state:
    st.session_state.data_error = None
if "last_refresh_time" not in st.session_state:
    st.session_state.last_refresh_time = None

data = None
with st.spinner("🌱 Connecting to the HRMS database..."):
    try:
        data = _load_all_data_cached()
        st.session_state.data_error = None
        if st.session_state.last_refresh_time is None:
            st.session_state.last_refresh_time = datetime.now()
    except Exception as e:
        st.session_state.data_error = str(e)

if data is None:
    st.markdown(
        _flat(f"""<div class="warn-box">
                🚱 <b>Could not connect to the HRMS Postgres database.</b><br>
                Check the <code>HRMS_DB_HOST</code>, <code>HRMS_DB_NAME</code>,
                <code>HRMS_DB_USER</code>, and <code>HRMS_DB_PASSWORD</code> environment
                variables, then retry below.<br><br>
                <b>Details:</b> {st.session_state.data_error}
            </div>"""),
        unsafe_allow_html=True,
    )
    if st.button("🔄 Retry connection"):
        _load_all_data_cached.clear()
        refresh_data()
        st.session_state.pop("hr_chatbot", None)
        st.rerun()
    st.stop()

employees = data["employees"]
departments = data["departments"]
salary_history = data["salary_history"]
resignations = data["resignations"]

if employees.empty or departments.empty:
    st.warning("The database connected successfully, but no employee/department records were found.")
    st.stop()

# =============================================================================
# SIDEBAR — grouped into Database / Filters / Quick Actions / Reports /
# System Status, per the enterprise IA. Every widget keeps its original
# `key=` so filter state, resets, and downstream logic are unchanged.
# =============================================================================
st.sidebar.markdown(f"### 🌾 {COMPANY_NAME}")
st.sidebar.caption(f"Data as of {date.today():%d %b %Y}")

st.sidebar.markdown('<div class="sidebar-group-label">🗄️ Database</div>', unsafe_allow_html=True)
st.sidebar.caption("Connected to the live HRMS Postgres tables (cached 5 min).")

st.sidebar.markdown('<div class="sidebar-group-label">🎯 Filters</div>', unsafe_allow_html=True)
st.sidebar.caption("Controls every KPI, chart, and table below.")

dept_options = ["All"] + sorted(departments.department_name.tolist())
status_options = sorted(employees.employment_status.unique().tolist())
level_order = ["CEO", "Department Head", "Manager", "Team Lead", "Employee"]
levels_present = [l for l in level_order if l in employees.org_level.unique()]

# Widgets carry explicit keys so a "Reset filters" button can clear them.
sel_dept = st.sidebar.selectbox("Department", dept_options, key="flt_dept")
sel_status = st.sidebar.multiselect("Employment status", status_options, default=status_options, key="flt_status")
sel_levels = st.sidebar.multiselect("Org level", levels_present, default=levels_present, key="flt_levels")

years_present = sorted(salary_history.salary_year.unique().tolist()) if not salary_history.empty else [date.today().year]
if len(years_present) > 1:
    sel_year_range = st.sidebar.select_slider(
        "Salary history year range", options=years_present,
        value=(years_present[0], years_present[-1]), key="flt_years",
    )
else:
    sel_year_range = (years_present[0], years_present[0])

st.sidebar.markdown('<div class="sidebar-group-label">⚡ Quick Actions</div>', unsafe_allow_html=True)
qa1, qa2 = st.sidebar.columns(2)
refresh_clicked = qa1.button("🔄 Refresh", use_container_width=True)
reset_clicked = qa2.button("↺ Reset", use_container_width=True)

if refresh_clicked:
    _load_all_data_cached.clear()
    refresh_data()
    st.session_state.pop("hr_chatbot", None)
    st.session_state.last_refresh_time = datetime.now()
    ok, err = test_connection()
    if ok:
        st.sidebar.success("Reconnected — data refreshed.")
    else:
        st.sidebar.error(f"Still can't reach the database: {err}")
    st.rerun()

if reset_clicked:
    for k in ("flt_dept", "flt_status", "flt_levels", "flt_years"):
        st.session_state.pop(k, None)
    st.rerun()

st.sidebar.markdown('<div class="sidebar-group-label">📊 Reports</div>', unsafe_allow_html=True)
st.sidebar.caption("Directory, department, salary, resignation, and filtered CSVs live in the "
                    "**⬇️ Export Center** tab, generated fresh from the current data.")

st.sidebar.markdown('<div class="sidebar-group-label">🟢 System Status</div>', unsafe_allow_html=True)
_last_refresh = st.session_state.last_refresh_time or datetime.now()
st.sidebar.markdown(
    f'<span class="filter-badge neutral">🟢 Live</span> '
    f'<span class="filter-badge neutral">⏱ {_last_refresh:%I:%M %p}</span>',
    unsafe_allow_html=True,
)

# ---- Build ONE filtered dataset that drives literally everything below ----
filtered = employees.copy()
if sel_dept != "All":
    filtered = filtered[filtered.department_name == sel_dept]
if sel_status:
    filtered = filtered[filtered.employment_status.isin(sel_status)]
else:
    filtered = filtered.iloc[0:0]  # nothing selected -> empty, not "everything"
if sel_levels:
    filtered = filtered[filtered.org_level.isin(sel_levels)]
else:
    filtered = filtered.iloc[0:0]

filtered_ids = set(filtered.employee_id.tolist())
salary_history_f = salary_history[salary_history.employee_id.isin(filtered_ids)] if not salary_history.empty else salary_history
resignations_f = resignations[resignations.employee_id.isin(filtered_ids)] if not resignations.empty else resignations

filters_active = (
    sel_dept != "All"
    or set(sel_status) != set(status_options)
    or set(sel_levels) != set(levels_present)
)

# fix the placeholder caption above with the real, final count
st.sidebar.caption(f"Showing **{len(filtered)}** of **{len(employees)}** employees after filters.")
if filtered.empty:
    st.sidebar.warning("No employees match the current filters. Broaden your selection to see the dashboard.")

# =============================================================================
# HERO / HEADER
# =============================================================================
AG_THUMBS = [
    ("Drip irrigation", "https://images.unsplash.com/photo-1591857177580-dc82b9ac4e1e?q=80&w=200&auto=format&fit=crop"),
    ("Water flow", "https://images.unsplash.com/photo-1519741497674-611481863552?q=80&w=200&auto=format&fit=crop"),
    ("Green crops", "https://images.unsplash.com/photo-1500937386664-56d1dfef3854?q=80&w=200&auto=format&fit=crop"),
    ("Mulching film", "https://images.unsplash.com/photo-1592982537447-6f2a6a0c9c6a?q=80&w=200&auto=format&fit=crop"),
    ("HDPE / rain tubes", "https://images.unsplash.com/photo-1416879595882-3373a0480b5b?q=80&w=200&auto=format&fit=crop"),
]
thumb_html = "".join(
    f'<figure><img src="{url}" alt="{label}" title="{label}" loading="lazy"><figcaption>{label}</figcaption></figure>'
    for label, url in AG_THUMBS
)

st.markdown(
    _flat(f"""
    <div class="hero">
        <div class="hero-bg"></div>
        <div class="hero-scrim"></div>
        <div class="hero-ripple"></div>
        <div class="hero-grid">
            <div class="hero-copy">
                <span class="eyebrow">🌾 HRMS · Live Intelligence Center</span>
                <h1>{COMPANY_NAME} — Workforce Command Center</h1>
                <p>Live workforce, payroll, and attrition insights — grown from the same
                   data that feeds the fields: drip irrigation, mulching films, rain tubes,
                   HDPE pipes, and water-saving solutions.</p>
                <div class="hero-status-row">
                    <span class="hero-status-pill"><span class="live-dot"></span> Live database connection</span>
                    <span class="hero-status-pill">⏱ {_last_refresh:%d %b %Y, %I:%M %p}</span>
                    <span class="hero-status-pill">👥 {len(employees)} employees on record</span>
                </div>
            </div>
            <div class="hero-side">
                <div class="hero-side-label">Field operations</div>
                <div class="hero-img-strip">{thumb_html}</div>
            </div>
        </div>
        <div class="hero-bottom-fade"></div>
    </div>
    """),
    unsafe_allow_html=True,
)

# ---- Active filter badges: visible proof the filters are doing something ----
if filters_active:
    badges = []
    if sel_dept != "All":
        badges.append(f'<span class="filter-badge">🏢 {sel_dept}</span>')
    if set(sel_status) != set(status_options):
        badges.append(f'<span class="filter-badge">🟢 {", ".join(sel_status) if sel_status else "None selected"}</span>')
    if set(sel_levels) != set(levels_present):
        badges.append(f'<span class="filter-badge">🌿 {", ".join(sel_levels) if sel_levels else "None selected"}</span>')
    st.markdown(
        f'<div style="margin:-0.6rem 0 1rem 0;">Filters active: {"".join(badges)} '
        f'<span class="filter-badge neutral">{len(filtered)} of {len(employees)} employees</span></div>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        f'<div style="margin:-0.6rem 0 1rem 0;">'
        f'<span class="filter-badge neutral">No filters active — showing all {len(employees)} employees</span></div>',
        unsafe_allow_html=True,
    )

# =============================================================================
# EXECUTIVE SUMMARY — sits above every analytics tab, pure pandas over data
# already in memory (no extra DB calls). Every figure below is the same
# figure the Dashboard/Analytics tabs compute; nothing is duplicated logic,
# just surfaced earlier for a one-glance read.
# =============================================================================
def render_executive_summary():
    if filtered.empty:
        st.info("No employees match the current sidebar filters — broaden your selection to see the executive summary.")
        return

    total_emp = len(filtered)
    resigned_ct = int((filtered.employment_status == "Resigned").sum())
    notice_ct = int((filtered.employment_status == "Notice Period").sum())
    attrition_pct = resigned_ct / total_emp * 100 if total_emp else 0
    retention_pct = 100 - attrition_pct
    active_pool = filtered[filtered.employment_status != "Resigned"]
    avg_salary = active_pool.base_salary.mean() if not active_pool.empty else 0
    total_payroll = active_pool.base_salary.sum() if not active_pool.empty else 0

    payroll_g = yoy_growth(salary_history_f, "salary_year", "annual_salary", "sum")

    joins = filtered.copy()
    joins["join_year"] = pd.to_datetime(joins.joining_date).dt.year
    this_year = date.today().year
    hires_this_year = int((joins.join_year == this_year).sum())
    exits_this_year = 0
    if not resignations_f.empty:
        r = resignations_f.copy()
        r["exit_year"] = pd.to_datetime(r.resignation_date).dt.year
        exits_this_year = int((r.exit_year == this_year).sum())
    net_this_year = hires_this_year - exits_this_year

    if attrition_pct < 10:
        health, health_kind = "Stable", "healthy"
    elif attrition_pct < 20:
        health, health_kind = "Needs watching", "watch"
    else:
        health, health_kind = "At risk", "action"

    recs, risks, actions = [], [], []
    if attrition_pct >= 15:
        risks.append(f"Attrition at {attrition_pct:.1f}% in the current view is elevated.")
        actions.append("Run stay-interviews in the departments driving the highest exits.")
    if notice_ct > 0:
        recs.append(f"{notice_ct} employee(s) are serving notice — line up handovers now.")
        actions.append("Confirm knowledge-transfer plans for everyone on notice period.")
    if payroll_g:
        pct, latest_y, prev_y = payroll_g
        direction = "grew" if pct >= 0 else "shrank"
        recs.append(f"Payroll {direction} {abs(pct):.1f}% from {prev_y} to {latest_y}.")
        if pct > 15:
            risks.append("Payroll growth is outpacing typical budget bands — review comp planning.")
    if net_this_year < 0:
        risks.append(f"Net headcount is down {abs(net_this_year)} so far this year in the current view.")
        actions.append("Prioritize backfills for the roles with the largest net loss.")
    elif net_this_year > 0:
        recs.append(f"Net headcount is up {net_this_year} so far this year in the current view.")
    if not recs:
        recs.append("No material red flags in the current filters — maintain current cadence.")
    if not risks:
        risks.append("No elevated risks detected in the current filters.")
    if not actions:
        actions.append("Continue routine monitoring; re-check after the next payroll cycle.")

    st.markdown('<div class="exec-wrap">', unsafe_allow_html=True)
    st.markdown('<div class="section-title" style="margin-top:0;">🧭 Executive Summary</div>', unsafe_allow_html=True)

    row1 = st.columns(4)
    exec_cards_1 = [
        ("Overall Health", f"<b>{health}</b> — retention at {retention_pct:.1f}%, attrition at {attrition_pct:.1f}% "
                            f"across {total_emp} filtered employees."),
        ("Payroll", f"Total payroll (filtered): <b>{format_currency_short(total_payroll)}</b>. "
                    f"Average salary: <b>{format_currency_short(avg_salary)}</b>."
                    + (f" YoY change: <b>{payroll_g[0]:+.1f}%</b> ({payroll_g[2]}→{payroll_g[1]})." if payroll_g else "")),
        ("Hiring", f"<b>{hires_this_year}</b> hire(s) so far in {this_year} within the current view."),
        ("Retention", f"Retention rate is <b>{retention_pct:.1f}%</b>; {notice_ct} employee(s) currently on notice."),
    ]
    for col, (title, body) in zip(row1, exec_cards_1):
        with col:
            st.markdown(f'<div class="exec-card"><div class="exec-title">{title}</div>'
                        f'<div class="exec-body">{body}</div></div>', unsafe_allow_html=True)

    row2 = st.columns(4)
    exec_cards_2 = [
        ("Attrition", f"<b>{attrition_pct:.1f}%</b> of the filtered group has resigned "
                      f"({resigned_ct} of {total_emp})."),
        ("Recommendations", "<br>".join(f"• {r}" for r in recs[:3])),
        ("Business Risks", "<br>".join(f"• {r}" for r in risks[:3])),
        ("Priority Actions", "<br>".join(f"• {a}" for a in actions[:3])),
    ]
    for col, (title, body) in zip(row2, exec_cards_2):
        with col:
            st.markdown(f'<div class="exec-card"><div class="exec-title">{title}</div>'
                        f'<div class="exec-body">{body}</div></div>', unsafe_allow_html=True)

    st.markdown('</div>', unsafe_allow_html=True)


safe_block("Executive Summary", render_executive_summary)

tab_dashboard, tab_charts, tab_org, tab_chat, tab_download = st.tabs(
    ["🏠 Dashboard", "📈 Interactive Analytics", "🌿 Organization", "💬 Ask the Data", "⬇️ Export Center"]
)

# =============================================================================
# TAB 1 - DASHBOARD (animated KPIs, now with icon / trend / status) — fully
# filter-driven, same underlying logic as before.
# =============================================================================
with tab_dashboard:
    def render_dashboard():
        if filtered.empty:
            st.info("No employees match the current sidebar filters — broaden your selection to see the dashboard.")
            return

        total_emp = len(filtered)
        active = int((filtered.employment_status == "Active").sum())
        notice = int((filtered.employment_status == "Notice Period").sum())
        resigned = int((filtered.employment_status == "Resigned").sum())
        attrition = resigned / total_emp * 100 if total_emp else 0
        active_pool = filtered[filtered.employment_status != "Resigned"]
        total_payroll = active_pool.base_salary.sum() if not active_pool.empty else 0
        avg_salary = active_pool.base_salary.mean() if not active_pool.empty else 0
        depts_represented = filtered.department_name.nunique()

        # real, derived trend/status inputs (no fabricated numbers)
        joins = filtered.copy()
        joins["join_year"] = pd.to_datetime(joins.joining_date).dt.year
        this_year = date.today().year
        hires_this_year = int((joins.join_year == this_year).sum())
        exits_this_year = 0
        if not resignations_f.empty:
            r = resignations_f.copy()
            r["exit_year"] = pd.to_datetime(r.resignation_date).dt.year
            exits_this_year = int((r.exit_year == this_year).sum())
        net_this_year = hires_this_year - exits_this_year
        net_dir = "up" if net_this_year > 0 else "down" if net_this_year < 0 else "flat"

        if attrition < 10:
            attr_status, attr_kind = "Healthy", "healthy"
        elif attrition < 20:
            attr_status, attr_kind = "Watch", "watch"
        else:
            attr_status, attr_kind = "Action", "action"

        payroll_g = yoy_growth(salary_history_f, "salary_year", "annual_salary", "sum")

        st.markdown('<div class="section-title">🌱 Company Snapshot</div>', unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            animated_counter(
                "Employees (filtered)", None, f"{depts_represented} department(s) in view", DEEP_GREEN,
                total_emp, delay=0.0, icon="👥",
                trend=f"{net_this_year:+d} YTD" if net_this_year != 0 else "flat YTD",
                trend_dir=net_dir, status="In view", status_kind="neutral",
            )
        with c2:
            animated_counter(
                "Active", None, f"{(active/total_emp*100 if total_emp else 0):.0f}% of filtered group", LEAF_GREEN,
                active, delay=0.05, icon="✅",
            )
        with c3:
            animated_counter(
                "Attrition Rate", None, f"{resigned} resigned", SOIL_BROWN, round(attrition, 1), suffix="%",
                delay=0.1, icon="📉", status=attr_status, status_kind=attr_kind,
            )
        with c4:
            trend_txt, trend_dir2 = None, None
            if payroll_g:
                pct, latest_y, prev_y = payroll_g
                trend_txt = f"{pct:+.1f}% YoY"
                trend_dir2 = "up" if pct >= 0 else "down"
            animated_counter(
                "Avg. Salary", None, "annual, active in view", WHEAT_GOLD, round(avg_salary), prefix="Rs. ",
                delay=0.15, icon="💰", trend=trend_txt, trend_dir=trend_dir2,
            )

        c5, c6, c7, c8 = st.columns(4)
        with c5:
            animated_counter(
                "Total Payroll", None, "active + notice period, filtered", WATER_BLUE, total_payroll,
                prefix="Rs. ", decimals=0, delay=0.2, icon="🏦",
                trend=trend_txt, trend_dir=trend_dir2,
            )
        with c6:
            animated_counter(
                "On Notice Period", None, "serving 45-day notice", WHEAT_GOLD, notice, delay=0.25, icon="🕒",
                status=("Elevated" if total_emp and notice / total_emp > 0.1 else "Normal"),
                status_kind=("watch" if total_emp and notice / total_emp > 0.1 else "healthy"),
            )
        with c7:
            largest = filtered.groupby("department_name").size().idxmax() if not filtered.empty else "-"
            animated_counter(
                "Largest Dept (in view)", largest, "by headcount", DEEP_GREEN, delay=0.3, icon="🏢",
                status="In view", status_kind="neutral",
            )
        with c8:
            if not active_pool.empty:
                costliest = active_pool.groupby("department_name").base_salary.sum().idxmax()
            else:
                costliest = "-"
            animated_counter(
                "Highest Payroll Dept", costliest, "by annual cost, filtered", SOIL_BROWN, delay=0.35, icon="💵",
                status="In view", status_kind="neutral",
            )

        st.markdown('<div class="section-title">💧 Workforce Health</div>', unsafe_allow_html=True)
        left, right = st.columns([1.2, 1])
        with left:
            status_counts = filtered.employment_status.value_counts().reset_index()
            status_counts.columns = ["status", "count"]
            fig = px.pie(
                status_counts, names="status", values="count", hole=0.55,
                color="status",
                color_discrete_map={"Active": LEAF_GREEN, "Notice Period": WHEAT_GOLD, "Resigned": SOIL_BROWN},
            )
            fig.update_traces(textinfo="percent+label", pull=[0.03] * len(status_counts))
            fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), showlegend=True, height=340)
            st.plotly_chart(fig, use_container_width=True)
            chart_explainer(
                "How the currently filtered workforce splits across Active, Notice Period, and Resigned.",
                "n/a (donut chart)", "Share of filtered employees per status",
                f"{format_percent(active/total_emp*100 if total_emp else 0)} of the filtered group is Active today.",
                meaning="A shrinking Active slice relative to Resigned signals rising attrition pressure in this segment.",
                action="If Resigned exceeds ~15-20% of the ring, prioritize retention conversations in this view before the next cycle.",
            )
        with right:
            if attrition < 10:
                msg, color = "Stable — attrition is within a healthy range.", LEAF_GREEN
            elif attrition < 20:
                msg, color = "Watch — attrition is trending higher than ideal.", WHEAT_GOLD
            else:
                msg, color = "Action needed — attrition is materially elevated.", SOIL_BROWN
            st.markdown(
                _flat(f"""<div class="kpi-card" style="border-left:6px solid {color}; margin-top:1.6rem;">
                        <div class="kpi-label">Status (filtered view)</div>
                        <div class="kpi-value" style="font-size:1.2rem;">{msg}</div>
                        <div class="kpi-sub">Retention rate: {format_percent(100-attrition)}</div>
                    </div>"""),
                unsafe_allow_html=True,
            )
            progress_bar(100 - attrition)
            st.markdown("<br>", unsafe_allow_html=True)
            pending_res = resignations_f[resignations_f.status == "Pending"] if not resignations_f.empty else resignations_f
            st.markdown(
                _flat(f"""<div class="kpi-card">
                        <div class="kpi-label">Pending Relieving (filtered)</div>
                        <div class="kpi-value">{len(pending_res)}</div>
                        <div class="kpi-sub">employees currently serving notice, in view</div>
                    </div>"""),
                unsafe_allow_html=True,
            )

    safe_block("Dashboard", render_dashboard)

# =============================================================================
# TAB 2 - INTERACTIVE ANALYTICS — all charts use `filtered` + view toggles;
# every explainer now carries What / Insight / Business meaning / Action.
# =============================================================================
with tab_charts:

    def render_headcount_cost():
        st.markdown('<div class="section-title">🌾 Headcount & Payroll Cost</div>', unsafe_allow_html=True)
        if filtered.empty:
            st.info("No employees match the current filters.")
            return
        group_by = st.radio(
            "Group by", ["Department", "Org level"], horizontal=True, key="hc_groupby",
        )
        gcol = "department_name" if group_by == "Department" else "org_level"
        dept_stats = filtered.groupby(gcol).agg(headcount=("employee_id", "count")).reset_index()
        cost_stats = (
            filtered[filtered.employment_status != "Resigned"]
            .groupby(gcol).base_salary.sum().reset_index(name="cost")
        )
        dept_stats = dept_stats.merge(cost_stats, on=gcol, how="left").fillna(0)

        fig1 = go.Figure()
        fig1.add_bar(
            x=dept_stats[gcol], y=dept_stats.headcount, name="Headcount",
            marker_color=DEEP_GREEN, yaxis="y1",
            hovertemplate="%{x}<br>Headcount: %{y}<extra></extra>",
        )
        fig1.add_trace(go.Scatter(
            x=dept_stats[gcol], y=dept_stats.cost, name="Payroll cost",
            mode="lines+markers", marker_color=SOIL_BROWN, yaxis="y2",
            hovertemplate="%{x}<br>Cost: Rs. %{y:,.0f}<extra></extra>",
        ))
        fig1.update_layout(
            yaxis=dict(title="Headcount"),
            yaxis2=dict(title="Payroll cost (Rs.)", overlaying="y", side="right"),
            legend=dict(orientation="h", y=1.15),
            margin=dict(t=30, b=10, l=10, r=10), height=420, hovermode="x unified",
        )
        st.plotly_chart(fig1, use_container_width=True)
        top_dept = dept_stats.sort_values("headcount", ascending=False).iloc[0]
        top_cost = dept_stats.sort_values("cost", ascending=False).iloc[0]
        chart_explainer(
            f"Compares team size against payroll spend, by {group_by.lower()} (respects sidebar filters).",
            group_by,
            "Green bars = headcount (left scale) · Brown line = payroll cost in Rs. (right scale)",
            f"{top_dept[gcol]} has the most people ({int(top_dept.headcount)}) in the current view, but the "
            f"costliest group isn't always the largest one — hover each point to compare.",
            meaning=f"{top_cost[gcol]} carries the highest payroll cost in view, which may reflect seniority mix "
                    f"rather than headcount alone.",
            action=f"Review whether {top_cost[gcol]}'s pay bands are aligned with its output/headcount before the next budget cycle.",
        )
        chart_download_button(dept_stats, "Download this view as CSV", "headcount_cost_view.csv", "dl_hc")
        st.caption("Hover for exact figures · click a legend item to isolate it · drag to zoom · double-click to reset.")

    safe_block("Headcount & Payroll Cost chart", render_headcount_cost)

    def render_payroll_growth():
        st.markdown('<div class="section-title">💧 Payroll Growth Over Time</div>', unsafe_allow_html=True)
        if salary_history_f.empty:
            st.info("No salary history for the current filters/year range.")
            return
        metric = st.radio("View", ["Total payroll", "Average salary"], horizontal=True, key="pg_metric")
        by_year = (
            salary_history_f.groupby("salary_year").annual_salary.sum().reset_index()
            if metric == "Total payroll"
            else salary_history_f.groupby("salary_year").annual_salary.mean().reset_index()
        )
        by_year = by_year[(by_year.salary_year >= sel_year_range[0]) & (by_year.salary_year <= sel_year_range[1])]
        if by_year.empty:
            st.info("No salary history in the selected year range.")
            return
        fig2 = px.area(by_year, x="salary_year", y="annual_salary", markers=True, color_discrete_sequence=[LEAF_GREEN])
        fig2.update_traces(hovertemplate="Year %{x}<br>" + metric + ": Rs. %{y:,.0f}<extra></extra>")
        fig2.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=360,
                            xaxis=dict(dtick=1, title="Year"), yaxis_title=f"{metric} (Rs.)")
        st.plotly_chart(fig2, use_container_width=True)
        growth = ((by_year.annual_salary.iloc[-1] - by_year.annual_salary.iloc[0]) / by_year.annual_salary.iloc[0] * 100) if by_year.annual_salary.iloc[0] else 0
        chart_explainer(
            f"How {metric.lower()} for the filtered group has trended year over year.",
            "Salary year", f"{metric} that year (Rs.)",
            f"{metric} moved {growth:+.1f}% between {int(by_year.salary_year.iloc[0])} and {int(by_year.salary_year.iloc[-1])}, for the current filters.",
            meaning="Sustained double-digit growth usually reflects hiring + increments compounding together, not just raises.",
            action="If growth exceeds budget assumptions, cross-check against headcount growth in the Headcount & Payroll Cost chart above.",
        )
        chart_download_button(by_year, "Download this view as CSV", "payroll_growth_view.csv", "dl_pg")

    def render_org_pyramid():
        st.markdown('<div class="section-title">🌿 Organization Pyramid</div>', unsafe_allow_html=True)
        if filtered.empty:
            st.info("No employees match the current filters.")
            return
        level_counts = filtered.org_level.value_counts().reindex(level_order).dropna().reset_index()
        level_counts.columns = ["org_level", "count"]
        fig3 = px.bar(level_counts, x="count", y="org_level", orientation="h",
                      color="org_level", color_discrete_sequence=PALETTE, text="count")
        fig3.update_layout(showlegend=False, yaxis=dict(categoryorder="array", categoryarray=level_order[::-1]),
                            margin=dict(t=10, b=10, l=10, r=10), height=360, xaxis_title="Headcount", yaxis_title="")
        st.plotly_chart(fig3, use_container_width=True)
        biggest_level = level_counts.sort_values("count", ascending=False).iloc[0]
        chart_explainer(
            "Shows how the filtered headcount is distributed across reporting levels, CEO at the top.",
            "Number of employees at that level", "Organization level (CEO → Employee)",
            f"{biggest_level.org_level} is the largest layer in view ({int(biggest_level['count'])} people) — "
            f"a healthy pyramid narrows toward the top; a flat shape can signal too few managers per team.",
            meaning="A wide middle (Manager/Team Lead) relative to Employee count can mean thin spans of control "
                    "or too many management layers.",
            action="If the ratio of Employees to Managers/Team Leads is low, consider consolidating layers or "
                    "widening spans of control before the next org review.",
        )
        chart_download_button(level_counts, "Download this view as CSV", "org_pyramid_view.csv", "dl_pyr")

    col_a, col_b = st.columns(2)
    with col_a:
        safe_block("Payroll Growth chart", render_payroll_growth)
    with col_b:
        safe_block("Organization Pyramid chart", render_org_pyramid)

    def render_hiring_attrition():
        st.markdown('<div class="section-title">🚜 Hiring vs Attrition by Year</div>', unsafe_allow_html=True)
        if filtered.empty:
            st.info("No employees match the current filters.")
            return
        joins = filtered.copy()
        joins["join_year"] = pd.to_datetime(joins.joining_date).dt.year
        joins_by_year = joins.groupby("join_year").size().reset_index(name="joined")
        if resignations_f.empty:
            exits_by_year = pd.DataFrame(columns=["exit_year", "exited"])
        else:
            res = resignations_f.copy()
            res["exit_year"] = pd.to_datetime(res.resignation_date).dt.year
            exits_by_year = res.groupby("exit_year").size().reset_index(name="exited")
        flow = pd.merge(joins_by_year, exits_by_year, left_on="join_year", right_on="exit_year", how="outer")
        flow["year"] = flow["join_year"].combine_first(flow["exit_year"])
        flow = flow[["year", "joined", "exited"]].fillna(0).sort_values("year")
        fig4 = go.Figure()
        fig4.add_bar(x=flow.year, y=flow.joined, name="Joined", marker_color=LEAF_GREEN)
        fig4.add_bar(x=flow.year, y=flow.exited, name="Exited", marker_color=SOIL_BROWN)
        fig4.update_layout(barmode="group", margin=dict(t=10, b=10, l=10, r=10), height=360,
                            xaxis=dict(dtick=1, title="Year"), yaxis_title="Employees")
        st.plotly_chart(fig4, use_container_width=True)
        latest = flow.iloc[-1]
        net = int(latest.joined - latest.exited)
        chart_explainer(
            "Compares new hires against exits for each calendar year, within the current filters.",
            "Year", "Number of employees (green = joined, brown = exited)",
            f"In {int(latest.year)}, net headcount change for this view was {net:+d} "
            f"({'growing' if net > 0 else 'shrinking' if net < 0 else 'flat'}).",
            meaning="Consecutive years of negative net change usually precede visible capacity gaps in the "
                    "affected department(s).",
            action="If net change is negative for 2+ years running, open backfill requisitions now rather than "
                    "waiting for a resignation spike.",
        )
        chart_download_button(flow, "Download this view as CSV", "hiring_attrition_view.csv", "dl_ha")

    def render_tenure_distribution():
        st.markdown('<div class="section-title">🌱 Tenure Distribution</div>', unsafe_allow_html=True)
        if filtered.empty:
            st.info("No employees match the current filters.")
            return
        tenure_df = filtered.copy()
        end_map = resignations_f.set_index("employee_id").resignation_date.to_dict() if not resignations_f.empty else {}
        end_dates = tenure_df.employee_id.map(end_map)
        end_dates = pd.to_datetime(end_dates.fillna(pd.Timestamp(date.today())))
        tenure_df["tenure_years"] = (end_dates - pd.to_datetime(tenure_df.joining_date)).dt.days / 365.25
        fig5 = px.histogram(tenure_df, x="tenure_years", nbins=12, color_discrete_sequence=[WATER_BLUE])
        avg_tenure = tenure_df.tenure_years.mean()
        fig5.add_vline(x=avg_tenure, line_dash="dash", line_color=SOIL_BROWN,
                        annotation_text=f"Avg: {avg_tenure:.1f} yrs", annotation_position="top")
        fig5.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=360,
                            xaxis_title="Tenure (years)", yaxis_title="Employees")
        st.plotly_chart(fig5, use_container_width=True)
        chart_explainer(
            "How long the currently filtered employees have stayed, from joining date to today (or exit date).",
            "Years spent at the company (bucketed)", "Number of employees in that tenure bucket",
            f"Average tenure in this view is {avg_tenure:.1f} years — a cluster at the low end can flag onboarding or early-retention issues.",
            meaning="A heavy cluster under 1 year usually points to onboarding or early-manager issues rather than "
                    "company-wide dissatisfaction.",
            action="If the under-1-year bucket is the largest, review onboarding and first-90-days manager check-ins "
                    "for the affected teams.",
        )
        chart_download_button(tenure_df[["employee_code", "full_name", "tenure_years"]], "Download this view as CSV", "tenure_view.csv", "dl_ten")

    col_c, col_d = st.columns(2)
    with col_c:
        safe_block("Hiring vs Attrition chart", render_hiring_attrition)
    with col_d:
        safe_block("Tenure Distribution chart", render_tenure_distribution)

    def render_salary_tenure_scatter():
        st.markdown('<div class="section-title">💧 Salary vs Tenure</div>', unsafe_allow_html=True)
        if filtered.empty:
            st.info("No employees match the current sidebar filters — broaden your selection to see this chart.")
            return
        y_metric = st.radio("Compare tenure against", ["Base salary", "Joining year"], horizontal=True, key="scatter_metric")
        scatter_df = filtered.copy()
        end_map = resignations_f.set_index("employee_id").resignation_date.to_dict() if not resignations_f.empty else {}
        end_dates = scatter_df.employee_id.map(end_map)
        end_dates = pd.to_datetime(end_dates.fillna(pd.Timestamp(date.today())))
        scatter_df["tenure_years"] = (end_dates - pd.to_datetime(scatter_df.joining_date)).dt.days / 365.25
        scatter_df["joining_year"] = pd.to_datetime(scatter_df.joining_date).dt.year
        y_col = "base_salary" if y_metric == "Base salary" else "joining_year"

        fig6 = px.scatter(
            scatter_df, x="tenure_years", y=y_col, color="department_name",
            symbol="org_level", hover_data=["full_name", "designation", "employment_status"],
            color_discrete_sequence=PALETTE,
        )
        fig6.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=440,
                            xaxis_title="Tenure (years)",
                            yaxis_title="Base salary (Rs.)" if y_col == "base_salary" else "Joining year",
                            legend=dict(orientation="h", y=-0.25))
        st.plotly_chart(fig6, use_container_width=True)

        corr = scatter_df["tenure_years"].corr(scatter_df[y_col]) if len(scatter_df) > 1 else 0
        if corr > 0.4:
            corr_note = "there's a clear positive relationship"
        elif corr > 0.15:
            corr_note = "there's a mild upward trend"
        elif corr < -0.15:
            corr_note = "there's a mild inverse relationship"
        else:
            corr_note = "the two don't show a strong relationship"
        chart_explainer(
            "Plots every filtered employee by how long they've been here vs. the chosen metric — "
            "each dot is one person, colored by department and shaped by org level.",
            "Tenure in years (how long they've worked here)",
            "Base salary in Rs." if y_col == "base_salary" else "Year they joined",
            f"For the current filters, {corr_note} between tenure and {y_metric.lower()} (correlation ≈ {corr:.2f}). "
            f"Hover any dot for that person's name, role, and status.",
            meaning="A weak relationship between tenure and salary can indicate pay is driven more by role/level "
                    "than seniority — not necessarily a problem, but worth knowing.",
            action="If long-tenured employees cluster below market for their level, flag those departments for a "
                    "compression review.",
        )
        chart_download_button(
            scatter_df[["employee_code", "full_name", "department_name", "org_level", "tenure_years", y_col]],
            "Download this view as CSV", "salary_tenure_view.csv", "dl_st",
        )
        st.caption("Adjust the sidebar filters to narrow this down — e.g. pick one department to compare pay bands.")

    safe_block("Salary vs Tenure chart", render_salary_tenure_scatter)

# =============================================================================
# TAB 3 - ORGANIZATION — fully filter-driven
# =============================================================================
with tab_org:
    def render_org_tab():
        st.markdown('<div class="section-title">🌾 Department Portfolio (filtered)</div>', unsafe_allow_html=True)
        if filtered.empty:
            st.info("No employees match the current sidebar filters.")
        else:
            depts_in_view = departments[departments.department_name.isin(filtered.department_name.unique())]
            cols = st.columns(max(len(depts_in_view), 1))
            for col, (_, d) in zip(cols, depts_in_view.iterrows()):
                sub = filtered[filtered.department_id == d.department_id]
                head_row = sub[sub.org_level == "Department Head"]
                head = head_row.iloc[0].full_name if not head_row.empty else "Not assigned"
                cost = sub[sub.employment_status != "Resigned"].base_salary.sum()
                with col:
                    st.markdown(
                        _flat(f"""<div class="kpi-card">
                                <div class="kpi-label">{d.department_name}</div>
                                <div class="kpi-value" style="font-size:1.3rem;">{len(sub)} people</div>
                                <div class="kpi-sub">Head: {head}</div>
                                <div class="kpi-sub">Cost: {format_currency_short(cost)}</div>
                            </div>"""),
                        unsafe_allow_html=True,
                    )

        st.markdown('<div class="section-title">🌿 Filtered Employee Table</div>', unsafe_allow_html=True)
        st.caption("Reacts to the sidebar filters. Click a column header to sort.")
        if filtered.empty:
            st.info("No employees match the current sidebar filters.")
        else:
            st.dataframe(
                filtered[[
                    "employee_code", "full_name", "department_name", "designation",
                    "org_level", "manager_name", "employment_status", "joining_date", "base_salary",
                ]].rename(columns={
                    "employee_code": "Code", "full_name": "Name", "department_name": "Department",
                    "designation": "Designation", "org_level": "Level", "manager_name": "Manager",
                    "employment_status": "Status", "joining_date": "Joined", "base_salary": "Base Salary (Rs.)",
                }),
                use_container_width=True, height=420,
            )

    safe_block("Organization tab", render_org_tab)

# =============================================================================
# TAB 4 - CHATBOT (unchanged data logic — instantiated once per session,
# not rebuilt on every rerun)
# =============================================================================
with tab_chat:
    def render_chat_tab():
        st.markdown('<div class="section-title">💬 Ask the Data</div>', unsafe_allow_html=True)
        st.caption(
            "This runs entirely against the live HRMS tables — no external AI service or API key "
            "required, so it can't time out or run out of quota."
        )

        with st.expander("📋 What can I ask? (tap to see all categories)", expanded=False):
            st.markdown("""
**Headcount & departments**
- How many employees are in Sales?
- Which department is the largest?
- Which department has the highest payroll cost?

**Salary & payroll**
- What is the average salary in Finance?
- Who is the highest paid employee?
- Who is the lowest paid employee in Production?
- What is the total payroll?
- How has payroll grown over the years?
- What is Praveen Kumar's salary?

**People & hierarchy**
- Who is the CEO?
- Who is the head of Engineering?
- Who reports to Anil Iyer?
- Tell me about employee EMP0005

**Resignations & attrition**
- What is the attrition rate?
- Who resigned?
- Who is pending relieving?
- How many days remaining for [employee name]?

**Tenure & org structure**
- Who has the longest tenure?
- What is the average tenure?
- How many managers are there?
- When did [employee name] join the company?
            """)

        if "chat_history" not in st.session_state:
            st.session_state.chat_history = []

        # HRChatbot is built once per session (or once per explicit data
        # refresh, which pops "hr_chatbot" from session_state) instead of
        # being reconstructed on every single rerun.
        if "hr_chatbot" not in st.session_state:
            st.session_state.hr_chatbot = HRChatbot(employees, departments, salary_history, resignations)
        bot = st.session_state.hr_chatbot

        st.markdown("**Quick questions:**")
        quick = st.columns(3)
        quick_qs = [
            "What is the attrition rate?",
            "Who is the highest paid employee?",
            "How many employees are in Engineering?",
            "Who is pending relieving?",
            "Who has the longest tenure?",
            "Which department has the highest payroll cost?",
        ]
        for i, q in enumerate(quick_qs):
            col = quick[i % 3]
            if col.button(q, use_container_width=True, key=f"quick_{i}"):
                st.session_state.chat_history.append(("user", q))
                try:
                    ans, df = bot.answer(q)
                except Exception as e:
                    ans, df = f"⚠️ Something went wrong answering that ({e}). Try rephrasing.", None
                st.session_state.chat_history.append(("bot", ans, df))

        user_q = st.chat_input("Type your question about the HR data...")
        if user_q:
            st.session_state.chat_history.append(("user", user_q))
            try:
                ans, df = bot.answer(user_q)
            except Exception as e:
                ans, df = f"⚠️ Something went wrong answering that ({e}). Try rephrasing.", None
            st.session_state.chat_history.append(("bot", ans, df))

        for entry in st.session_state.chat_history:
            if entry[0] == "user":
                st.markdown(f'<div class="chat-bubble-user">{entry[1]}</div>', unsafe_allow_html=True)
            else:
                _, ans, df = entry
                st.markdown(f'<div class="chat-bubble-bot">{ans}</div>', unsafe_allow_html=True)
                if df is not None and not df.empty:
                    st.dataframe(df, use_container_width=True)

        if st.session_state.chat_history:
            if st.button("Clear conversation"):
                st.session_state.chat_history = []
                st.rerun()

    safe_block("Chatbot tab", render_chat_tab)

# =============================================================================
# TAB 5 - EXPORT CENTER — same download logic as before, now presented as
# report cards (icon + description + button) instead of plain headings.
# =============================================================================
with tab_download:
    def render_export_tab():
        st.markdown('<div class="section-title">⬇️ Export Center</div>', unsafe_allow_html=True)
        st.caption("Each export is generated fresh from the current database contents.")

        c1, c2, c3 = st.columns(3)

        with c1:
            report_card("🗂️", "Employee Directory",
                        "Full company: code, name, department, designation, level, manager, status, "
                        "joining date, salary.")
            dir_df = employees[[
                "employee_code", "full_name", "department_name", "designation",
                "org_level", "manager_name", "employment_status", "joining_date", "base_salary",
            ]]
            st.download_button("Download Directory CSV", to_csv_bytes(dir_df),
                                file_name="employee_directory.csv", mime="text/csv", use_container_width=True)

            report_card("🏢", "Department Summary",
                        "Full company: headcount, payroll cost, and department head per department.")
            dep_rows = []
            for _, d in departments.iterrows():
                sub = employees[employees.department_id == d.department_id]
                head_row = sub[sub.org_level == "Department Head"]
                head = head_row.iloc[0].full_name if not head_row.empty else "Not assigned"
                dep_rows.append({
                    "department": d.department_name, "headcount": len(sub),
                    "payroll_cost": sub[sub.employment_status != "Resigned"].base_salary.sum(),
                    "department_head": head,
                })
            dep_df = pd.DataFrame(dep_rows)
            st.download_button("Download Department Summary CSV", to_csv_bytes(dep_df),
                                file_name="department_summary.csv", mime="text/csv", use_container_width=True)

        with c2:
            report_card("💰", "Salary History",
                        "Full company: year-by-year salary record for every employee.")
            sal_df = salary_history.merge(
                employees[["employee_id", "employee_code", "full_name", "department_name"]],
                on="employee_id", how="left",
            )[["employee_code", "full_name", "department_name", "salary_year", "annual_salary", "effective_date"]]
            st.download_button("Download Salary History CSV", to_csv_bytes(sal_df),
                                file_name="salary_history.csv", mime="text/csv", use_container_width=True)

            report_card("📤", "Resignations",
                        "Full company: resignation date, notice period, relieving date, status.")
            if resignations.empty:
                st.info("No resignation records to export.")
            else:
                res_df = resignations.merge(
                    employees[["employee_id", "employee_code", "full_name", "department_name", "designation"]],
                    on="employee_id", how="left",
                )
                st.download_button("Download Resignations CSV", to_csv_bytes(res_df),
                                    file_name="resignations.csv", mime="text/csv", use_container_width=True)

        with c3:
            report_card("🎯", "Custom Filtered Export",
                        "Exactly what's currently shown after your sidebar filters.")
            if filtered.empty:
                st.info("No rows match the current filters.")
            else:
                st.download_button("Download Filtered Employees CSV", to_csv_bytes(filtered),
                                    file_name="filtered_employees.csv", mime="text/csv", use_container_width=True)

            report_card("🧭", "Executive Summary (text)",
                        "A plain-text recap of the current filtered view — health, payroll, attrition.")
            if filtered.empty:
                st.info("No rows match the current filters.")
            else:
                active_pool_f = filtered[filtered.employment_status != "Resigned"]
                resigned_ct = int((filtered.employment_status == "Resigned").sum())
                total_ct = len(filtered) or 1
                attrition_pct = resigned_ct / total_ct * 100
                summary_lines = [
                    f"{COMPANY_NAME} — Executive Summary, filtered view ({date.today():%d %b %Y})",
                    f"Filtered employees: {len(filtered)} of {len(employees)} total, across {filtered.department_name.nunique()} department(s).",
                    f"Total payroll (filtered): {format_currency(active_pool_f.base_salary.sum())}, "
                    f"average salary: {format_currency(active_pool_f.base_salary.mean() if not active_pool_f.empty else 0)}.",
                    f"Attrition rate (filtered): {attrition_pct:.1f}%, retention: {100-attrition_pct:.1f}%.",
                ]
                st.download_button("Download Executive Summary (.txt)",
                                    "\n".join(summary_lines).encode("utf-8"),
                                    file_name="executive_summary_filtered.txt", mime="text/plain", use_container_width=True)

    safe_block("Export Center tab", render_export_tab)

st.markdown("---")
st.caption(f"🌾 {COMPANY_NAME} · HR Intelligence Center · Data sourced live from the HRMS Postgres database.")

# Single count-up script for the whole page — injected last, height=0, so it
# never contributes any visible box/iframe of its own. See COUNTUP_SCRIPT
# definition above for how it finds and animates `.kpi-countup` elements.
st.components.v1.html(COUNTUP_SCRIPT, height=0)
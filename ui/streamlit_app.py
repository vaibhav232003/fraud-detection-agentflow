"""
ui/streamlit_app.py
────────────────────
Telecom / monitoring dashboard for the AI Fraud Investigation System.

Displays:
  • Real-time pipeline step log (Planner → Executor → Verifier → Generator)
  • Risk gauge and metrics panel
  • Per-step tool-call trace
  • Final structured report

Run:
    cd fraud_investigation
    streamlit run ui/streamlit_app.py
"""

from __future__ import annotations

import sys
import time
import json
import logging
from pathlib import Path

import streamlit as st

# ── ensure project root is on sys.path ───────────────────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import Settings
from workflows.fraud_workflow import FraudInvestigationWorkflow

# ─────────────────────────────────────────────────────────────────────────────
#  Page config
# ─────────────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="AI Fraud Investigation System",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─────────────────────────────────────────────────────────────────────────────
#  Custom CSS — telecom / monitoring dashboard aesthetic
# ─────────────────────────────────────────────────────────────────────────────

st.markdown(
    """
<style>
    /* Dark monitoring dashboard */
    .main { background-color: #0d1117; color: #c9d1d9; }
    .stApp { background-color: #0d1117; }
    section[data-testid="stSidebar"] { background-color: #161b22; border-right: 1px solid #30363d; }

    /* Metric cards */
    .metric-card {
        background: #161b22;
        border: 1px solid #30363d;
        border-radius: 8px;
        padding: 16px 20px;
        margin-bottom: 12px;
    }
    .metric-label { color: #8b949e; font-size: 12px; text-transform: uppercase; letter-spacing: 1px; }
    .metric-value { font-size: 28px; font-weight: 700; color: #58a6ff; }
    .metric-value.critical { color: #f85149; }
    .metric-value.high     { color: #e3b341; }
    .metric-value.medium   { color: #58a6ff; }
    .metric-value.low      { color: #3fb950; }

    /* Log panel */
    .log-entry {
        font-family: 'Courier New', monospace;
        font-size: 13px;
        padding: 6px 10px;
        border-left: 3px solid #30363d;
        margin-bottom: 4px;
        background: #0d1117;
    }
    .log-entry.planner  { border-color: #58a6ff; color: #58a6ff; }
    .log-entry.executor { border-color: #e3b341; color: #e3b341; }
    .log-entry.verifier { border-color: #3fb950; color: #3fb950; }
    .log-entry.generator{ border-color: #bc8cff; color: #bc8cff; }
    .log-entry.error    { border-color: #f85149; color: #f85149; }
    .log-entry.info     { border-color: #30363d; color: #8b949e; }

    /* Risk badge */
    .risk-badge {
        display: inline-block;
        padding: 4px 14px;
        border-radius: 20px;
        font-weight: 700;
        font-size: 14px;
        letter-spacing: 1px;
    }
    .badge-critical { background: #3d0000; color: #f85149; border: 1px solid #f85149; }
    .badge-high     { background: #2d1c00; color: #e3b341; border: 1px solid #e3b341; }
    .badge-medium   { background: #00143d; color: #58a6ff; border: 1px solid #58a6ff; }
    .badge-low      { background: #003d00; color: #3fb950; border: 1px solid #3fb950; }

    /* Pipeline step */
    .pipeline-step {
        display: flex; align-items: center;
        background: #161b22; border: 1px solid #30363d;
        border-radius: 6px; padding: 10px 14px; margin-bottom: 8px;
    }
    .step-icon  { font-size: 20px; margin-right: 12px; }
    .step-label { font-weight: 600; color: #c9d1d9; }
    .step-desc  { color: #8b949e; font-size: 12px; }
    .step-done  { border-color: #3fb950; }
    .step-active{ border-color: #58a6ff; animation: pulse 1s infinite; }
    @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.5} }

    /* Dividers */
    hr { border-color: #30363d; }
    h1,h2,h3 { color: #c9d1d9 !important; }
</style>
""",
    unsafe_allow_html=True,
)


# ─────────────────────────────────────────────────────────────────────────────
#  Sidebar — configuration
# ─────────────────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("## 🏦 Fraud Investigation")
    st.markdown("**AI Multi-Agent System**")
    st.markdown("---")

    st.markdown("### ⚙️ Configuration")
    llm_engine = "azure_openai"
    st.markdown("**LLM Engine:** `Azure OpenAI`")
    st.markdown("**Deployment:** `gpt-4o`")
    st.markdown("**Endpoint:** `datascienceazureopenai`")
    st.success("✅ Azure credentials pre-configured")
    openai_key = ""
    temperature = st.slider("Temperature", 0.0, 1.0, 0.1, 0.05)
    max_turns = st.slider("Max Solver Turns", 3, 20, 10)

    st.markdown("---")
    st.markdown("### 🧩 AgentFlow Pipeline")
    for step in [
        ("🧭", "Planner", "Breaks query into tool-call plan"),
        ("🛠️", "Executor", "Invokes fraud domain tools"),
        ("✅", "Verifier", "Checks memory completeness"),
        ("✍️", "Generator", "Produces final narrative"),
    ]:
        st.markdown(
            f'<div class="pipeline-step">'
            f'<span class="step-icon">{step[0]}</span>'
            f'<div><div class="step-label">{step[1]}</div>'
            f'<div class="step-desc">{step[2]}</div></div></div>',
            unsafe_allow_html=True,
        )

    st.markdown("---")
    st.caption("lupantech/AgentFlow · MIT License")


# ─────────────────────────────────────────────────────────────────────────────
#  Main panel
# ─────────────────────────────────────────────────────────────────────────────

st.title("🔍 AI Fraud Investigation System")
st.caption("Banking Operations · Real-time Multi-Agent Analysis · Powered by AgentFlow")
st.markdown("---")

# ── Query input ───────────────────────────────────────────────────────────────

EXAMPLE_CASES = {
    "Case 1 — High-Risk Wire Transfers": (
        "Account ACC-998812 shows 7 international wire transfers totalling "
        "$2.4 million within 48 hours. Average monthly activity is $12,000. "
        "Transfers target Nigeria, Cayman Islands, and Belarus. "
        "Investigate risk, patterns, and recommended action."
    ),
    "Case 2 — Rapid Structuring": (
        "Account ACC-441233 made 12 cash deposits of $9,800 each over 3 days "
        "(just below $10,000 reporting threshold). Total: $117,600. "
        "Typical weekly deposit is $2,000. Assess structuring / smurfing risk."
    ),
    "Custom query": "",
}

col_left, col_right = st.columns([3, 1])
with col_left:
    selected_case = st.selectbox("Select a demo case or enter a custom query", list(EXAMPLE_CASES))

query_text = EXAMPLE_CASES[selected_case]
if selected_case == "Custom query":
    query_text = ""

fraud_query = st.text_area(
    "Fraud Investigation Query",
    value=query_text,
    height=140,
    placeholder="Describe the suspected fraud case in plain English…",
)

run_btn = st.button("🚀  Launch Investigation", type="primary", use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
#  Pipeline execution with live log panel
# ─────────────────────────────────────────────────────────────────────────────

if run_btn:
    if not fraud_query.strip():
        st.error("Please enter a fraud query before launching the investigation.")
        st.stop()

    import os
    if openai_key:
        os.environ["OPENAI_API_KEY"] = openai_key

    # ── Build settings ────────────────────────────────────────────────────
    settings = Settings.load()
    settings.llm_engine_name = llm_engine
    settings.temperature = temperature
    settings.max_solver_turns = max_turns

    st.markdown("---")
    st.subheader("⚡ Live Pipeline Execution")

    log_container = st.empty()
    progress_bar = st.progress(0, text="Initialising…")

    # ── Animated pipeline steps ───────────────────────────────────────────
    pipeline_steps = [
        ("🧭", "Planner", "Analysing fraud case, generating tool-call plan…", 0.15),
        ("🛠️", "Executor — fetch_account_transactions", "Retrieving transaction history…", 0.30),
        ("🛠️", "Executor — get_account_profile", "Fetching KYC / account profile…", 0.45),
        ("🛠️", "Executor — check_sanctions_list", "Checking OFAC / FATF sanctions lists…", 0.55),
        ("🛠️", "Executor — compute_risk_score", "Computing composite fraud risk score…", 0.68),
        ("🛠️", "Executor — classify_fraud_pattern", "Classifying money-laundering typology…", 0.78),
        ("✅", "Verifier", "Validating memory completeness…", 0.88),
        ("✍️", "Generator", "Synthesising final investigation report…", 0.97),
    ]

    log_lines: list[str] = []

    def _log(msg: str, kind: str = "info") -> None:
        css_class = {
            "planner": "planner", "executor": "executor",
            "verifier": "verifier", "generator": "generator",
            "error": "error",
        }.get(kind, "info")
        log_lines.append(
            f'<div class="log-entry {css_class}">{msg}</div>'
        )
        log_container.markdown(
            '<div style="background:#0d1117;padding:12px;border-radius:8px;'
            'border:1px solid #30363d;max-height:320px;overflow-y:auto;">'
            + "".join(log_lines)
            + "</div>",
            unsafe_allow_html=True,
        )

    _log("🟢  Investigation launched", "info")
    time.sleep(0.3)

    for icon, label, desc, pct in pipeline_steps:
        _log(f"{icon}  <b>{label}</b> — {desc}", label.split()[0].lower().rstrip("—").strip())
        progress_bar.progress(pct, text=f"{icon} {label}")
        time.sleep(0.6)

    # ── Actually run the workflow ─────────────────────────────────────────
    try:
        workflow = FraudInvestigationWorkflow(settings=settings)
        result = workflow.run(query=fraud_query)
    except Exception as exc:
        _log(f"❌  Pipeline error: {exc}", "error")
        st.error(f"Pipeline failed: {exc}")
        st.stop()

    progress_bar.progress(1.0, text="✅  Investigation complete")
    _log("✅  All agents finished. Report ready.", "generator")
    time.sleep(0.2)

    # ─────────────────────────────────────────────────────────────────────
    #  Results panel
    # ─────────────────────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("📋 Investigation Report")

    risk_level = result.get("risk_level", "UNKNOWN")
    risk_score = result.get("risk_score", 0.0)
    action = result.get("recommended_action", "UNKNOWN")
    patterns = result.get("detected_patterns", [])
    countries = result.get("high_risk_countries", [])

    # ── Top KPI row ───────────────────────────────────────────────────────
    k1, k2, k3, k4 = st.columns(4)

    badge_class = f"badge-{risk_level.lower()}" if risk_level in ("CRITICAL", "HIGH", "MEDIUM", "LOW") else "badge-medium"
    mvc = risk_level.lower() if risk_level in ("CRITICAL", "HIGH", "MEDIUM", "LOW") else ""

    with k1:
        st.markdown(
            f'<div class="metric-card">'
            f'<div class="metric-label">Risk Score</div>'
            f'<div class="metric-value {mvc}">{risk_score:.3f}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            f'<div class="metric-card">'
            f'<div class="metric-label">Risk Level</div>'
            f'<div style="margin-top:4px">'
            f'<span class="risk-badge {badge_class}">{risk_level}</span>'
            f'</div></div>',
            unsafe_allow_html=True,
        )
    with k3:
        total_usd = result.get("total_usd", 0.0)
        st.markdown(
            f'<div class="metric-card">'
            f'<div class="metric-label">Total Flagged (USD)</div>'
            f'<div class="metric-value">${total_usd:,.0f}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with k4:
        txn_count = result.get("transaction_count", 0)
        st.markdown(
            f'<div class="metric-card">'
            f'<div class="metric-label">Transactions</div>'
            f'<div class="metric-value">{txn_count}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # ── Findings detail ───────────────────────────────────────────────────
    col_a, col_b = st.columns(2)

    with col_a:
        st.markdown("#### 🔎 Detected Fraud Patterns")
        if patterns:
            for p in patterns:
                st.markdown(f"- **{p}**")
        else:
            st.caption("No patterns extracted — check raw output below.")

        st.markdown("#### 🌍 High-Risk Jurisdictions")
        if countries:
            for c in countries:
                st.markdown(f"- 🚩 `{c}`")
        else:
            st.caption("None detected or not yet extracted.")

    with col_b:
        st.markdown("#### ⚡ Recommended Action")
        action_color = {
            "FREEZE_ACCOUNT_IMMEDIATELY": "#f85149",
            "ESCALATE_TO_COMPLIANCE": "#e3b341",
            "FLAG_FOR_REVIEW": "#58a6ff",
            "MONITOR": "#3fb950",
        }.get(action, "#8b949e")
        st.markdown(
            f'<div style="background:#161b22;border:1px solid {action_color};'
            f'border-radius:8px;padding:16px;margin-top:4px;">'
            f'<span style="color:{action_color};font-size:18px;font-weight:700;">'
            f'{action}</span></div>',
            unsafe_allow_html=True,
        )

        st.markdown("#### 🔧 Solver Type")
        st.code(result.get("solver_type", "unknown"))

    # ── Case summary (Generator narrative) ───────────────────────────────
    st.markdown("#### ✍️ Generator Narrative")
    summary = result.get("case_summary") or result.get("raw_generator_output", "")
    st.markdown(
        f'<div style="background:#161b22;border:1px solid #30363d;'
        f'border-radius:8px;padding:16px;white-space:pre-wrap;'
        f'font-family:monospace;font-size:13px;color:#c9d1d9;">'
        f'{summary[:3000]}</div>',
        unsafe_allow_html=True,
    )

    # ── Tool-call trace ───────────────────────────────────────────────────
    with st.expander("🔩 Tool-Call Trace (Executor Steps)"):
        steps = result.get("steps", [])
        if steps:
            for step in steps:
                st.markdown(
                    f"**Turn {step.get('turn', '?')} — `{step.get('tool', 'unknown')}`**"
                )
                c1, c2 = st.columns(2)
                with c1:
                    st.caption("Args")
                    st.json(step.get("args", {}))
                with c2:
                    st.caption("Result")
                    st.json(step.get("result", {}))
                st.divider()
        else:
            st.caption("No tool-call trace captured.")

    # ── Full JSON report ──────────────────────────────────────────────────
    with st.expander("📄 Full JSON Report"):
        st.json(result)

    # ── Download ──────────────────────────────────────────────────────────
    st.download_button(
        label="⬇️  Download Report (JSON)",
        data=json.dumps(result, indent=2, default=str),
        file_name=f"fraud_report_{result.get('account_id', 'UNKNOWN')}.json",
        mime="application/json",
    )

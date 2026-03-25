# AI Fraud Investigation System — Banking Operations
### Powered by the real [lupantech/AgentFlow](https://github.com/lupantech/AgentFlow)

---

## Architecture

```
User Query
    │
    ▼
FraudInvestigationWorkflow.run()
    │
    ▼
agentflow.agentflow.solver.construct_solver()   ← REAL AgentFlow import
    │
    │   internally orchestrates:
    │
    ├── 🧭 Planner   → breaks query into tool-call plan
    │
    ├── 🛠️ Executor  → calls domain tools:
    │       ├── fetch_account_transactions
    │       ├── get_account_profile
    │       ├── check_sanctions_list
    │       ├── compute_risk_score
    │       └── classify_fraud_pattern
    │
    ├── ✅ Verifier  → checks memory completeness; loops if needed
    │
    └── ✍️ Generator → produces final narrative report
    │
    ▼
FraudOutputParser → structured FraudResult
    │
    ▼
Streamlit Dashboard / JSON Report
```

---

## Project Structure

```
fraud_investigation/
│
├── agentflow/              ← cloned from lupantech/AgentFlow  (step 1 below)
│
├── agents/
│   ├── __init__.py
│   ├── agentflow_solver_wrapper.py   ← REAL AgentFlow integration
│   └── output_parser.py              ← FraudResult parsing
│
├── workflows/
│   ├── __init__.py
│   └── fraud_workflow.py             ← pipeline orchestrator
│
├── tools/
│   ├── __init__.py
│   └── fraud_tools.py                ← domain tools injected into AgentFlow
│
├── ui/
│   └── streamlit_app.py              ← monitoring dashboard
│
├── config/
│   ├── __init__.py
│   └── settings.py
│
├── logs/                             ← created at runtime
├── main.py
└── requirements.txt
```

---

## Setup

### 1. Clone AgentFlow (mandatory)

```bash
git clone https://github.com/lupantech/AgentFlow.git agentflow
cd agentflow
bash setup.sh
source .venv/bin/activate
cd ..
```

### 2. Configure API keys

```bash
cp agentflow/agentflow/.env.template agentflow/agentflow/.env
```

Edit `agentflow/agentflow/.env`:

```env
OPENAI_API_KEY=sk-...          # required for llm_engine_name="openai"
DASHSCOPE_API_KEY=...          # for Qwen via DashScope
TOGETHER_API_KEY=...           # alternative for Qwen (recommended outside China)
GOOGLE_API_KEY=...             # for google_search tool
```

Or export them as environment variables:

```bash
export OPENAI_API_KEY=sk-...
export AGENTFLOW_LLM_ENGINE=openai
```

### 3. Install project dependencies

```bash
pip install -r requirements.txt
```

### 4. Verify AgentFlow is working

```bash
python agentflow/quick_start.py
```

### 5. Run the investigation pipeline

**Command-line:**
```bash
python main.py
```

**Streamlit dashboard:**
```bash
streamlit run ui/streamlit_app.py
```

---

## Real AgentFlow Import

The canonical import used in this project:

```python
from agentflow.agentflow.solver import construct_solver

solver = construct_solver(
    llm_engine_name="openai",      # or "dashscope", "together", "gemini"
    temperature=0.1,
    verbose=True,
    root_cache_dir="logs/cache",
    custom_tools=FRAUD_TOOL_DEFINITIONS,  # our banking domain tools
)

output = solver.solve(query)
# output["direct_output"]  — Generator's final answer
# output["steps"]          — per-turn Executor tool-call log
# output["memory"]         — full evolving-memory object
```

---

## LLM Engine Options

| Engine string | Model | API Key env var |
|---|---|---|
| `openai` | GPT-4o | `OPENAI_API_KEY` |
| `dashscope` | Qwen-2.5-7B-Instruct | `DASHSCOPE_API_KEY` |
| `together` | Qwen-2.5-7B-Instruct | `TOGETHER_API_KEY` |
| `gemini` | Gemini-1.5-Flash | `GOOGLE_API_KEY` |

Set via env var `AGENTFLOW_LLM_ENGINE` or the Streamlit sidebar dropdown.

---

## Fallback Behaviour

If `agentflow` is not yet cloned/installed, the system automatically falls back
to a **stub solver** that replicates the same `solver.solve()` output schema
using direct OpenAI function-calling. This lets you test the full pipeline
(workflow → parser → UI) before the AgentFlow repo is available.

The stub is NOT a recreation of AgentFlow — it is a shim that keeps the same
output contract so everything downstream works identically.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `AGENTFLOW_LLM_ENGINE` | `openai` | LLM engine name |
| `AGENTFLOW_TEMPERATURE` | `0.1` | Sampling temperature |
| `AGENTFLOW_MAX_TURNS` | `10` | Max Planner→Executor turns |
| `AGENTFLOW_VERBOSE` | `true` | Verbose AgentFlow logging |
| `AGENTFLOW_CACHE_DIR` | `logs/cache` | Tool-call cache directory |
| `OPENAI_API_KEY` | — | OpenAI API key |
| `DASHSCOPE_API_KEY` | — | DashScope API key |
| `TOGETHER_API_KEY` | — | Together API key |
| `GOOGLE_API_KEY` | — | Google Search API key |

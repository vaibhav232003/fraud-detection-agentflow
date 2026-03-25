"""
agents/agentflow_solver_wrapper.py
Azure OpenAI patched version.

Azure credentials:
    AZURE_OPENAI_API_KEY      = b84ce0a66a9348428d0d19426ba8640c
    AZURE_OPENAI_ENDPOINT     = https://datascienceazureopenai.openai.azure.com/
    AZURE_OPENAI_API_VERSION  = 2025-01-01-preview
    AZURE_DEPLOYMENT_NAME     = gpt-4o
"""

from __future__ import annotations
import json
import logging
import os
from typing import Any

from config.settings import Settings
from tools.fraud_tools import get_tool_map, FRAUD_TOOL_DEFINITIONS

logger = logging.getLogger(__name__)

# ── Azure credentials (env var fallback → hardcoded) ─────────────────────────
AZURE_API_KEY     = os.getenv("AZURE_OPENAI_API_KEY",     "b84ce0a66a9348428d0d19426ba8640c")
AZURE_ENDPOINT    = os.getenv("AZURE_OPENAI_ENDPOINT",    "https://datascienceazureopenai.openai.azure.com/")
AZURE_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2025-01-01-preview")
AZURE_DEPLOYMENT  = os.getenv("AZURE_DEPLOYMENT_NAME",    "gpt-4o")

# Strip the full URL down to just the base endpoint the SDK needs
if "/openai/deployments" in AZURE_ENDPOINT:
    AZURE_ENDPOINT = AZURE_ENDPOINT.split("/openai/deployments")[0]
if not AZURE_ENDPOINT.endswith("/"):
    AZURE_ENDPOINT += "/"


def _import_agentflow(settings: Settings):
    try:
        from agentflow.agentflow.solver import construct_solver  # type: ignore
        logger.info("Real AgentFlow imported successfully.")
        return construct_solver
    except ImportError as exc:
        logger.warning("AgentFlow not found (%s). Using Azure OpenAI stub.", exc)
        return None


class _StubSolver:
    """Azure OpenAI stub — mirrors agentflow Solver.solve() output schema exactly."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._tool_map = get_tool_map()
        self._client = None
        try:
            from openai import AzureOpenAI
            self._client = AzureOpenAI(
                api_key=AZURE_API_KEY,
                azure_endpoint=AZURE_ENDPOINT,
                api_version=AZURE_API_VERSION,
            )
            logger.info(
                "Azure OpenAI client ready  endpoint=%s  deployment=%s  version=%s",
                AZURE_ENDPOINT, AZURE_DEPLOYMENT, AZURE_API_VERSION,
            )
        except ImportError:
            logger.error("openai package missing. Run: pip install openai")

    def solve(self, query: str) -> dict[str, Any]:
        if self._client is None:
            return self._mock_solve(query)

        messages: list[dict] = [
            {
                "role": "system",
                "content": (
                    "You are an expert banking fraud investigator. "
                    "Call tools in this order: "
                    "1) fetch_account_transactions  "
                    "2) get_account_profile  "
                    "3) check_sanctions_list  "
                    "4) compute_risk_score  "
                    "5) classify_fraud_pattern. "
                    "Then write a structured final report."
                ),
            },
            {"role": "user", "content": query},
        ]

        oai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["parameters"],
                },
            }
            for t in FRAUD_TOOL_DEFINITIONS
        ]

        steps: list[dict] = []

        for turn in range(self.settings.max_solver_turns):
            logger.info("Azure solver — turn %d", turn + 1)
            try:
                response = self._client.chat.completions.create(
                    model=AZURE_DEPLOYMENT,
                    messages=messages,  # type: ignore[arg-type]
                    tools=oai_tools,
                    tool_choice="auto",
                    temperature=self.settings.temperature,
                )
            except Exception as exc:
                logger.error("Azure API error: %s", exc)
                raise

            msg = response.choices[0].message
            messages.append(msg.model_dump(exclude_unset=True))

            if msg.tool_calls:
                for tc in msg.tool_calls:
                    fn_name = tc.function.name # type: ignore
                    fn_args = json.loads(tc.function.arguments)
                    logger.info("  Tool call: %s(%s)", fn_name, fn_args)
                    fn = self._tool_map.get(fn_name)
                    tool_result = fn(**fn_args) if fn else json.dumps({"error": f"Unknown tool: {fn_name}"})
                    logger.info("  Tool result: %s", str(tool_result)[:150])
                    steps.append({
                        "turn": turn + 1,
                        "tool": fn_name,
                        "args": fn_args,
                        "result": json.loads(tool_result),
                    })
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_result,
                    })
            else:
                final_text = msg.content or ""
                logger.info("Generator output (%d chars): %s", len(final_text), final_text[:200])
                return {
                    "direct_output": final_text,
                    "steps": steps,
                    "memory": {"messages": messages},
                    "solver_type": "stub_azure_openai",
                }

        return {
            "direct_output": "Max turns reached without resolution.",
            "steps": steps,
            "memory": {"messages": messages},
            "solver_type": "stub_azure_openai",
        }

    def _mock_solve(self, query: str) -> dict[str, Any]:
        logger.warning("MOCK mode — no API calls.")
        return {
            "direct_output": (
                "MOCK RESULT: Account ACC-998812 — 7 wire transfers $2.4M in 48h. "
                "Destinations: Nigeria, Cayman Islands, Belarus. "
                "Pattern: LAYERING+PLACEMENT. Risk: 0.94 CRITICAL. "
                "Action: FREEZE_ACCOUNT_IMMEDIATELY."
            ),
            "steps": [{"turn": 1, "tool": "mock", "args": {}, "result": {}}],
            "memory": {},
            "solver_type": "mock",
        }


class FraudSolver:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        construct_solver = _import_agentflow(settings)
        if construct_solver is not None:
            self._solver = construct_solver(
                llm_engine_name=settings.llm_engine_name,
                temperature=settings.temperature,
                verbose=settings.verbose,
                root_cache_dir=str(settings.cache_dir),
                custom_tools=FRAUD_TOOL_DEFINITIONS,
            )
            self._solver_type = "real_agentflow"
        else:
            self._solver = _StubSolver(settings)
            self._solver_type = "stub_azure_openai"
        logger.info("FraudSolver ready — type: %s", self._solver_type)

    @property
    def solver_type(self) -> str:
        return self._solver_type

    def solve(self, query: str) -> dict[str, Any]:
        enriched = self._build_enriched_query(query)
        logger.info("FraudSolver.solve() → %s", self._solver_type)
        raw = self._solver.solve(enriched)
        raw["solver_type"] = self._solver_type
        return raw

    @staticmethod
    def _build_enriched_query(query: str) -> str:
        return (
            "[BANKING FRAUD INVESTIGATION SYSTEM]\n"
            "You are a senior fraud analyst. Follow AML/BSA guidelines.\n"
            "Call tools in order:\n"
            "  1. fetch_account_transactions\n"
            "  2. get_account_profile\n"
            "  3. check_sanctions_list (each destination country)\n"
            "  4. compute_risk_score\n"
            "  5. classify_fraud_pattern\n\n"
            "Final report must include: risk_score, risk_level, "
            "detected_patterns, recommended_action, case_summary.\n\n"
            f"CASE: {query}"
        )

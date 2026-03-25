"""
workflows/fraud_workflow.py
────────────────────────────
FraudInvestigationWorkflow
  — the pipeline that wraps the real AgentFlow Solver.

Pipeline:
    Query
      │
      ▼
    FraudSolver.solve()      ← real agentflow.agentflow.solver.Solver
      │   internally runs:
      │     Planner   → breaks query into tool-call plan
      │     Executor  → calls fraud domain tools
      │     Verifier  → checks memory completeness
      │     Generator → produces final narrative
      │
      ▼
    FraudOutputParser.parse()   ← structures raw output into FraudResult
      │
      ▼
    FraudResult dict            ← returned to caller / Streamlit UI

Retry logic: if risk_level is still UNKNOWN after the first solve(), the
workflow re-runs with an explicit instruction to call compute_risk_score.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from config.settings import Settings
from agents.agentflow_solver_wrapper import FraudSolver
from agents.output_parser import FraudOutputParser, FraudResult

logger = logging.getLogger(__name__)


class FraudInvestigationWorkflow:
    """
    Orchestrates the fraud investigation pipeline using the real AgentFlow Solver.

    Parameters
    ----------
    settings : Settings
        Loaded application configuration.
    max_retries : int
        How many times to retry if the initial solve produces an incomplete result.
    """

    def __init__(self, settings: Settings, max_retries: int = 2) -> None:
        self.settings = settings
        self.max_retries = max_retries
        self._solver = FraudSolver(settings)
        self._parser = FraudOutputParser()
        logger.info(
            "FraudInvestigationWorkflow ready. Solver type: %s",
            self._solver.solver_type,
        )

    # ── Public entry point ────────────────────────────────────────────────

    def run(self, query: str) -> dict[str, Any]:
        """
        Execute the full fraud investigation pipeline.

        Returns
        -------
        dict
            Serialisable FraudResult plus pipeline metadata.
        """
        logger.info("=" * 60)
        logger.info("WORKFLOW START: Fraud Investigation Pipeline")
        logger.info("=" * 60)

        t0 = time.perf_counter()

        # ── Step 1: AgentFlow Planner → Executor(s) → Verifier → Generator
        logger.info("🧭 [1/3]  Invoking AgentFlow Solver (Planner→Executor→Verifier→Generator)…")
        raw_output = self._solver.solve(query)
        logger.info("   Solver returned %d step(s).", len(raw_output.get("steps", [])))

        # ── Step 2: Parse structured output
        logger.info("📊 [2/3]  Parsing and structuring solver output…")
        fraud_result = self._parser.parse(raw_output)

        # ── Step 3: Retry if result is incomplete
        logger.info("🔁 [3/3]  Validating result completeness…")
        fraud_result = self._retry_if_incomplete(fraud_result, query)

        elapsed = time.perf_counter() - t0
        logger.info("=" * 60)
        logger.info(
            "WORKFLOW COMPLETE in %.2f s — Risk: %s (%s)  Action: %s",
            elapsed,
            fraud_result.risk_level,
            fraud_result.risk_score,
            fraud_result.recommended_action,
        )
        logger.info("=" * 60)

        final = fraud_result.to_dict()
        final["pipeline_elapsed_seconds"] = round(elapsed, 3)
        return final

    # ── Private helpers ───────────────────────────────────────────────────

    def _retry_if_incomplete(
        self, result: FraudResult, original_query: str
    ) -> FraudResult:
        """
        If key fields are missing, re-run the solver with an explicit
        corrective prompt (up to self.max_retries times).
        """
        for attempt in range(1, self.max_retries + 1):
            if self._is_complete(result):
                logger.info("✅ Result is complete — no retry needed.")
                return result

            logger.warning(
                "⚠️  Result incomplete (attempt %d/%d). Re-running solver…",
                attempt, self.max_retries,
            )
            corrective_query = (
                f"{original_query}\n\n"
                "[IMPORTANT] The previous analysis is incomplete. "
                "You MUST call compute_risk_score and classify_fraud_pattern "
                "before generating the final report. Do not skip any tool."
            )
            raw = self._solver.solve(corrective_query)
            result = self._parser.parse(raw)

        if not self._is_complete(result):
            logger.error("Result still incomplete after %d retries.", self.max_retries)
            result.error = f"Incomplete after {self.max_retries} retries."
            result.success = False

        return result

    @staticmethod
    def _is_complete(result: FraudResult) -> bool:
        """Return True only if all mandatory fields are populated."""
        return (
            result.risk_score > 0.0
            and result.risk_level not in ("UNKNOWN", "")
            and result.recommended_action not in ("UNKNOWN", "")
        )

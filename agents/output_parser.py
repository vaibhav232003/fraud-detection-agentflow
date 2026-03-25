"""
agents/output_parser.py
────────────────────────
Parses the raw dict returned by Solver.solve() into a clean, typed
FraudResult that the workflow and UI can consume without knowing the
internals of AgentFlow's memory format.
"""

from __future__ import annotations

import json
import re
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class StepRecord:
    turn: int
    tool: str
    args: dict
    result: dict


@dataclass
class FraudResult:
    # Core findings
    account_id: str = "UNKNOWN"
    risk_score: float = 0.0
    risk_level: str = "UNKNOWN"
    detected_patterns: list[str] = field(default_factory=list)
    recommended_action: str = "UNKNOWN"
    high_risk_countries: list[str] = field(default_factory=list)

    # Metrics
    transaction_count: int = 0
    total_usd: float = 0.0
    avg_monthly_usd: float = 0.0

    # Narrative
    case_summary: str = ""
    raw_generator_output: str = ""

    # Pipeline metadata
    solver_type: str = "unknown"
    steps: list[StepRecord] = field(default_factory=list)
    investigated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    success: bool = True
    error: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class FraudOutputParser:
    """
    Parses a raw solver output dict into a FraudResult.

    Strategy:
      1. Walk the `steps` list to extract structured tool results.
      2. Fall back to regex-scanning the Generator's `direct_output` string
         for any values not captured from tool results.
    """

    def parse(self, raw: dict[str, Any]) -> FraudResult:
        result = FraudResult(
            raw_generator_output=raw.get("direct_output", ""),
            solver_type=raw.get("solver_type", "unknown"),
        )

        steps_raw = raw.get("steps", [])
        result.steps = [
            StepRecord(
                turn=s.get("turn", 0),
                tool=s.get("tool", ""),
                args=s.get("args", {}),
                result=s.get("result", {}),
            )
            for s in steps_raw
        ]

        self._extract_from_steps(result, result.steps)
        self._extract_from_text(result, result.raw_generator_output)

        return result

    # ── Private helpers ───────────────────────────────────────────────────

    def _extract_from_steps(self, result: FraudResult, steps: list[StepRecord]) -> None:
        for step in steps:
            tool = step.tool
            r = step.result

            if tool == "fetch_account_transactions":
                result.account_id = step.args.get("account_id", result.account_id)
                result.transaction_count = r.get("transaction_count", result.transaction_count)
                result.total_usd = r.get("total_usd", result.total_usd)
                txns = r.get("transactions", [])
                result.high_risk_countries = list({
                    t["country"] for t in txns
                    if t.get("country") in {
                        "Nigeria", "Cayman Islands", "Belarus", "Iran",
                        "North Korea", "Panama", "Vanuatu", "Marshall Islands",
                    }
                })

            elif tool == "get_account_profile":
                result.avg_monthly_usd = r.get("avg_monthly_volume_usd", result.avg_monthly_usd)
                result.account_id = r.get("account_id", result.account_id)

            elif tool == "compute_risk_score":
                result.risk_score = r.get("risk_score", result.risk_score)
                result.risk_level = r.get("risk_level", result.risk_level)
                result.recommended_action = r.get("recommended_action", result.recommended_action)

            elif tool == "classify_fraud_pattern":
                result.detected_patterns = r.get("detected_patterns", result.detected_patterns)

    def _extract_from_text(self, result: FraudResult, text: str) -> None:
        """Regex fallback for values the Generator mentioned in prose."""
        if not text:
            return

        # Risk score  e.g. "0.94", "risk score: 0.87"
        if result.risk_score == 0.0:
            m = re.search(r"risk[_\s]score[:\s]+([0-9]\.[0-9]+)", text, re.I)
            if m:
                result.risk_score = float(m.group(1))

        # Risk level
        if result.risk_level == "UNKNOWN":
            for lvl in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
                if lvl in text.upper():
                    result.risk_level = lvl
                    break

        # Recommended action
        if result.recommended_action == "UNKNOWN":
            for action in ("FREEZE_ACCOUNT_IMMEDIATELY", "ESCALATE_TO_COMPLIANCE",
                           "FLAG_FOR_REVIEW", "MONITOR"):
                if action in text.upper():
                    result.recommended_action = action
                    break

        # Case summary — use Generator's full output as the narrative
        result.case_summary = text.strip()

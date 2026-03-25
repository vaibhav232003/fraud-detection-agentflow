"""
config/settings.py
──────────────────
Centralised configuration for the Fraud Investigation System.
All environment variables are read here; nothing else imports os.getenv().
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    # ── AgentFlow / LLM ──────────────────────────────────────────────────
    llm_engine_name: str = "openai"          # "openai" | "dashscope" | "together" | "gemini"
    openai_api_key: str = ""
    dashscope_api_key: str = ""
    together_api_key: str = ""
    google_api_key: str = ""

    # ── AgentFlow runtime knobs ───────────────────────────────────────────
    temperature: float = 0.1                 # low temp → deterministic fraud analysis
    max_solver_turns: int = 10               # upper-bound on Planner→Executor→Verifier loops
    verbose: bool = True

    # ── Caching ───────────────────────────────────────────────────────────
    cache_dir: Path = field(default_factory=lambda: Path("logs/cache"))

    # ── Fraud-domain thresholds ───────────────────────────────────────────
    risk_score_high_threshold: float = 0.75
    risk_score_medium_threshold: float = 0.45
    velocity_anomaly_multiplier: float = 5.0   # flag if txn volume > N × monthly avg

    @classmethod
    def load(cls) -> "Settings":
        obj = cls(
            llm_engine_name=os.getenv("AGENTFLOW_LLM_ENGINE", "openai"),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            dashscope_api_key=os.getenv("DASHSCOPE_API_KEY", ""),
            together_api_key=os.getenv("TOGETHER_API_KEY", ""),
            google_api_key=os.getenv("GOOGLE_API_KEY", ""),
            temperature=float(os.getenv("AGENTFLOW_TEMPERATURE", "0.1")),
            max_solver_turns=int(os.getenv("AGENTFLOW_MAX_TURNS", "10")),
            verbose=os.getenv("AGENTFLOW_VERBOSE", "true").lower() == "true",
            cache_dir=Path(os.getenv("AGENTFLOW_CACHE_DIR", "logs/cache")),
        )
        obj.cache_dir.mkdir(parents=True, exist_ok=True)
        return obj

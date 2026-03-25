"""
AI Fraud Investigation System for Banking Operations
Entry point — orchestrates the full pipeline using the real AgentFlow solver.

Real AgentFlow import:
    from agentflow.agentflow.solver import construct_solver

The solver internally instantiates and coordinates:
    Planner  →  Executor(s)  →  Verifier  →  Generator
through a shared evolving memory object, exactly as documented in
https://github.com/lupantech/AgentFlow
"""

import sys
import json
import logging
from pathlib import Path

from config.settings import Settings
from workflows.fraud_workflow import FraudInvestigationWorkflow

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  [%(levelname)s]  %(name)s — %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/fraud_investigation.log"),
    ],
)
logger = logging.getLogger("main")


def main() -> None:
    logger.info("=" * 70)
    logger.info("  AI FRAUD INVESTIGATION SYSTEM  —  Banking Operations")
    logger.info("=" * 70)

    settings = Settings.load()
    logger.info("Configuration loaded. LLM engine: %s", settings.llm_engine_name)

    # ── Demo fraud case ───────────────────────────────────────────────────
    fraud_query = (
        "Investigate this banking fraud case: "
        "Account ACC-998812 shows 7 high-value international wire transfers "
        "totalling $2.4 million within 48 hours. The account holder's average "
        "monthly activity is $12,000. Transfers target jurisdictions flagged as "
        "high-risk (Nigeria, Cayman Islands, Belarus). "
        "Determine: (1) risk score, (2) transaction anomalies, "
        "(3) pattern classification, (4) recommended action."
    )

    logger.info("Fraud Query: %s", fraud_query)

    workflow = FraudInvestigationWorkflow(settings=settings)
    result = workflow.run(query=fraud_query)

    # ── Print structured final report ─────────────────────────────────────
    print("\n" + "=" * 70)
    print("  FINAL FRAUD INVESTIGATION REPORT")
    print("=" * 70)
    print(json.dumps(result, indent=2, default=str))
    print("=" * 70)

    logger.info("Investigation complete. Risk level: %s", result.get("risk_level", "N/A"))


if __name__ == "__main__":
    main()

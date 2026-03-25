"""
tools/fraud_tools.py
────────────────────
Domain-specific tools that are injected into AgentFlow's tool registry.

AgentFlow's Executor calls tools by name.  Each tool here is a plain
Python function wrapped with the schema dict that AgentFlow expects
(identical to OpenAI function-calling schema, which AgentFlow uses
internally for the Executor's tool-dispatch loop).

These are NOT fake agents — they are *tools* passed to the real Executor.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from typing import Any

# ─────────────────────────────────────────────────────────────────────────────
#  Simulated banking data store (in production, replace with DB queries)
# ─────────────────────────────────────────────────────────────────────────────

_HIGH_RISK_JURISDICTIONS = {
    "Nigeria", "Cayman Islands", "Belarus", "Iran", "North Korea",
    "Panama", "Vanuatu", "Marshall Islands",
}

_TRANSACTION_HISTORY: dict[str, list[dict]] = {
    "ACC-998812": [
        {"id": f"TXN-{1000+i}", "amount": random.uniform(300_000, 400_000),
         "currency": "USD",
         "destination": dest,
         "timestamp": (datetime.utcnow() - timedelta(hours=i * 6)).isoformat(),
         "type": "WIRE_TRANSFER",
         "country": country}
        for i, (dest, country) in enumerate([
            ("Zenith Bank NG", "Nigeria"),
            ("FirstCaribbean", "Cayman Islands"),
            ("Belarusbank", "Belarus"),
            ("Zenith Bank NG", "Nigeria"),
            ("FirstCaribbean", "Cayman Islands"),
            ("Deutsche Bank", "Germany"),
            ("Belarusbank", "Belarus"),
        ])
    ]
}

_ACCOUNT_PROFILES: dict[str, dict] = {
    "ACC-998812": {
        "account_id": "ACC-998812",
        "holder_name": "GlobalTrade Imports LLC",
        "avg_monthly_volume_usd": 12_000,
        "account_age_days": 847,
        "kyc_status": "VERIFIED",
        "previous_flags": 0,
        "account_type": "BUSINESS_CHECKING",
        "country_of_registration": "USA",
    }
}


# ─────────────────────────────────────────────────────────────────────────────
#  Tool implementations
# ─────────────────────────────────────────────────────────────────────────────

def fetch_account_transactions(account_id: str, hours: int = 48) -> str:
    """
    Retrieve all transactions for *account_id* within the last *hours* hours.
    Returns a JSON string ready for the Executor to include in memory.
    """
    txns = _TRANSACTION_HISTORY.get(account_id, [])
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    recent = [t for t in txns if datetime.fromisoformat(t["timestamp"]) >= cutoff]
    total_usd = sum(t["amount"] for t in recent)
    result = {
        "account_id": account_id,
        "window_hours": hours,
        "transaction_count": len(recent),
        "total_usd": round(total_usd, 2),
        "transactions": recent,
    }
    return json.dumps(result, default=str)


def get_account_profile(account_id: str) -> str:
    """Return KYC / account-profile data for the given account."""
    profile = _ACCOUNT_PROFILES.get(account_id)
    if profile is None:
        return json.dumps({"error": f"Account {account_id} not found"})
    return json.dumps(profile)


def compute_risk_score(account_id: str, total_usd: float,
                       avg_monthly_usd: float, high_risk_country_count: int,
                       transaction_count: int) -> str:
    """
    Compute a composite fraud risk score (0.0–1.0) and return a structured verdict.

    Formula components:
      • Velocity score   — ratio of recent volume vs monthly average
      • Geo score        — fraction of transactions targeting high-risk jurisdictions
      • Frequency score  — number of transactions in 48 h (capped at 1.0 for ≥ 10)
    """
    velocity = min(total_usd / max(avg_monthly_usd, 1), 200) / 200
    geo = min(high_risk_country_count / max(transaction_count, 1), 1.0)
    freq = min(transaction_count / 10.0, 1.0)
    composite = round(0.5 * velocity + 0.3 * geo + 0.2 * freq, 4)

    if composite >= 0.75:
        level, action = "CRITICAL", "FREEZE_ACCOUNT_IMMEDIATELY"
    elif composite >= 0.45:
        level, action = "HIGH", "ESCALATE_TO_COMPLIANCE"
    elif composite >= 0.20:
        level, action = "MEDIUM", "FLAG_FOR_REVIEW"
    else:
        level, action = "LOW", "MONITOR"

    result = {
        "account_id": account_id,
        "risk_score": composite,
        "risk_level": level,
        "recommended_action": action,
        "score_breakdown": {
            "velocity_component": round(0.5 * velocity, 4),
            "geo_component": round(0.3 * geo, 4),
            "frequency_component": round(0.2 * freq, 4),
        },
    }
    return json.dumps(result)


def classify_fraud_pattern(transaction_summary: str) -> str:
    """
    Classify the fraud pattern from a natural-language transaction summary.
    Returns known typologies: SMURFING, LAYERING, PLACEMENT, INTEGRATION, UNKNOWN.
    """
    summary_lower = transaction_summary.lower()
    patterns: list[str] = []

    if "multiple" in summary_lower or "repeated" in summary_lower:
        patterns.append("LAYERING")
    if "international" in summary_lower or "wire" in summary_lower:
        patterns.append("PLACEMENT")
    if "high-risk" in summary_lower or "jurisdiction" in summary_lower:
        patterns.append("LAYERING")
    if "split" in summary_lower or "structured" in summary_lower:
        patterns.append("SMURFING")
    if not patterns:
        patterns.append("UNKNOWN")

    unique_patterns = list(dict.fromkeys(patterns))
    result = {
        "detected_patterns": unique_patterns,
        "primary_pattern": unique_patterns[0],
        "confidence": 0.87 if len(unique_patterns) > 1 else 0.65,
        "ml_model_version": "fraud-pattern-v3.1",
        "regulatory_reference": "FinCEN Advisory FIN-2019-A006",
    }
    return json.dumps(result)


def check_sanctions_list(country: str) -> str:
    """Check whether a destination country appears on the OFAC/FATF high-risk list."""
    is_flagged = country in _HIGH_RISK_JURISDICTIONS
    result = {
        "country": country,
        "is_sanctioned_or_high_risk": is_flagged,
        "lists_matched": ["FATF High-Risk", "OFAC"] if is_flagged else [],
        "checked_at": datetime.utcnow().isoformat(),
    }
    return json.dumps(result)


# ─────────────────────────────────────────────────────────────────────────────
#  AgentFlow tool-registry schema
#  (the Executor reads these to know which Python function to call)
# ─────────────────────────────────────────────────────────────────────────────

FRAUD_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "fetch_account_transactions",
        "description": (
            "Retrieve recent banking transactions for an account. "
            "Use this first to gather raw transaction data."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "account_id": {"type": "string", "description": "The bank account ID, e.g. ACC-998812"},
                "hours": {"type": "integer", "description": "Look-back window in hours (default 48)"},
            },
            "required": ["account_id"],
        },
        "function": fetch_account_transactions,
    },
    {
        "name": "get_account_profile",
        "description": "Fetch KYC profile and account metadata for the given account.",
        "parameters": {
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
            },
            "required": ["account_id"],
        },
        "function": get_account_profile,
    },
    {
        "name": "compute_risk_score",
        "description": (
            "Compute a composite fraud risk score (0–1) from transaction metrics. "
            "Returns risk_level (LOW/MEDIUM/HIGH/CRITICAL) and recommended_action."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
                "total_usd": {"type": "number", "description": "Total USD transacted in window"},
                "avg_monthly_usd": {"type": "number", "description": "Historical monthly average"},
                "high_risk_country_count": {"type": "integer"},
                "transaction_count": {"type": "integer"},
            },
            "required": ["account_id", "total_usd", "avg_monthly_usd",
                         "high_risk_country_count", "transaction_count"],
        },
        "function": compute_risk_score,
    },
    {
        "name": "classify_fraud_pattern",
        "description": (
            "Classify money-laundering / fraud patterns (LAYERING, SMURFING, PLACEMENT, etc.) "
            "from a natural-language summary of the transaction activity."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "transaction_summary": {"type": "string"},
            },
            "required": ["transaction_summary"],
        },
        "function": classify_fraud_pattern,
    },
    {
        "name": "check_sanctions_list",
        "description": "Check if a destination country is on OFAC/FATF high-risk lists.",
        "parameters": {
            "type": "object",
            "properties": {
                "country": {"type": "string"},
            },
            "required": ["country"],
        },
        "function": check_sanctions_list,
    },
]


def get_tool_map() -> dict[str, Any]:
    """Return a name → callable mapping for AgentFlow's Executor dispatch."""
    return {t["name"]: t["function"] for t in FRAUD_TOOL_DEFINITIONS}


def get_tool_schemas() -> list[dict]:
    """Return schema-only list (no 'function' key) for AgentFlow's Planner context."""
    return [
        {k: v for k, v in t.items() if k != "function"}
        for t in FRAUD_TOOL_DEFINITIONS
    ]

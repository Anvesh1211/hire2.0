"""
Data Loader Utility for ProofSAR AI
Loads and transforms CSV test dataset cases for the AML workflow pipeline.
Enterprise-grade error handling with type safety.
"""

import pandas as pd
import logging
import os
from typing import Optional, Dict, List
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------- Constants ----------
_DEFAULT_DATASET_PATH = str(Path(__file__).parent.parent / "data" / "sar_test_dataset.csv")

_BOOLEAN_FIELDS = [
    "foreign_transfer",
    "structuring_flag",
    "rapid_movement_flag",
    "high_risk_country_flag",
]

_NUMERIC_FIELDS = [
    "age",
    "total_transactions",
    "total_amount_inr",
    "no_of_senders",
    "no_of_countries",
    "transaction_period_days",
]

_STRING_FIELDS = [
    "case_id",
    "customer_id",
    "customer_name",
    "occupation",
    "risk_rating",
    "account_number",
    "account_type",
    "kyc_status",
    "alert_type",
    "suspicion_reason",
]


# ---------- Core Functions ----------

def load_dataset(path: Optional[str] = None) -> pd.DataFrame:
    """
    Load the SAR test dataset from CSV.

    Args:
        path: Optional override path. Defaults to data/sar_test_dataset.csv
              relative to the project root.

    Returns:
        pd.DataFrame with cleaned and typed columns.

    Raises:
        FileNotFoundError: If the CSV file does not exist at the resolved path.
        pd.errors.EmptyDataError: If the CSV file is empty.
    """
    resolved_path = path or _DEFAULT_DATASET_PATH

    # Also try relative to cwd if the default doesn't exist
    if not os.path.exists(resolved_path):
        alt_path = os.path.join(os.getcwd(), "data", "sar_test_dataset.csv")
        if os.path.exists(alt_path):
            resolved_path = alt_path
        else:
            # Try from project root (hire-main)
            project_root = Path(__file__).parent.parent
            alt_path2 = project_root / "data" / "sar_test_dataset.csv"
            if alt_path2.exists():
                resolved_path = str(alt_path2)
            else:
                raise FileNotFoundError(
                    f"Dataset not found at '{resolved_path}', '{alt_path}', or '{alt_path2}'"
                )

    logger.info(f"Loading dataset from: {resolved_path}")
    df = pd.read_csv(resolved_path)

    if df.empty:
        raise pd.errors.EmptyDataError("Dataset CSV is empty")

    # ---------- Type conversions ----------
    for col in _BOOLEAN_FIELDS:
        if col in df.columns:
            df[col] = df[col].apply(_safe_bool)

    for col in _NUMERIC_FIELDS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    for col in _STRING_FIELDS:
        if col in df.columns:
            df[col] = df[col].astype(str).fillna("")

    logger.info(f"Dataset loaded: {len(df)} cases, {len(df.columns)} fields")
    return df


def get_case(case_id: str, path: Optional[str] = None) -> Optional[Dict]:
    """
    Retrieve a single case by its case_id.

    Args:
        case_id: The case identifier (e.g. "CASE001").
        path: Optional override path for the dataset CSV.

    Returns:
        Dictionary of the case row, or None if not found.
    """
    try:
        df = load_dataset(path)
        row = df[df["case_id"] == case_id]
        if row.empty:
            logger.warning(f"Case not found: {case_id}")
            return None
        return row.iloc[0].to_dict()
    except Exception as e:
        logger.error(f"Error retrieving case {case_id}: {e}")
        return None


def get_case_ids(path: Optional[str] = None) -> List[str]:
    """
    Return a list of all case_id values in the dataset.
    """
    try:
        df = load_dataset(path)
        return df["case_id"].tolist()
    except Exception as e:
        logger.error(f"Error loading case IDs: {e}")
        return []


def get_case_summary(path: Optional[str] = None) -> List[Dict]:
    """
    Return a list of case summaries (case_id, customer_name, alert_type, risk_rating)
    for populating a selection dropdown.
    """
    try:
        df = load_dataset(path)
        summary_cols = ["case_id", "customer_name", "alert_type", "risk_rating"]
        available_cols = [c for c in summary_cols if c in df.columns]
        return df[available_cols].to_dict(orient="records")
    except Exception as e:
        logger.error(f"Error loading case summaries: {e}")
        return []


def case_to_customer_profile(case_data: Dict) -> Dict:
    """
    Transform a case row dict into the customer_profile format expected
    by the GuiltReasoningEngine and AIGenerator.

    Provides safe defaults for every field to prevent KeyError downstream.
    """
    return {
        "customer_name": case_data.get("customer_name", "Unknown"),
        "account_number": case_data.get("account_number", "N/A"),
        "customer_id": case_data.get("customer_id", "N/A"),
        "pan": case_data.get("pan", "N/A"),
        "account_type": case_data.get("account_type", "Savings"),
        "account_opening_date": case_data.get("account_opening_date", "N/A"),
        "occupation": case_data.get("occupation", "N/A"),
        "annual_income": int(case_data.get("total_amount_inr", 0) * 0.3),  # Estimate
        "income_source": case_data.get("occupation", "N/A"),
        "address": case_data.get("address", "N/A"),
        "phone": case_data.get("phone", "N/A"),
        "kyc_status": case_data.get("kyc_status", "Verified"),
        "risk_category": case_data.get("risk_rating", "Medium"),
        "reporting_bank": "Barclays Bank India",
        "age": int(case_data.get("age", 0)),
    }


def case_to_detection_context(case_data: Dict) -> Dict:
    """
    Build a synthetic detection-results-like dict from the case-level metadata.
    This allows the reasoning engine and SAR generator to function even when
    there is no transaction-level CSV uploaded.
    """
    patterns = []
    evidence = []
    red_flags = []
    detections = {
        "structuring": {"detected": False, "confidence": 0.0, "patterns": [], "evidence": []},
        "smurfing": {"detected": False, "confidence": 0.0, "patterns": [], "evidence": []},
        "layering": {"detected": False, "confidence": 0.0, "patterns": [], "evidence": []},
    }

    # --- Structuring ---
    if case_data.get("structuring_flag"):
        detections["structuring"]["detected"] = True
        detections["structuring"]["confidence"] = 0.88
        detections["structuring"]["patterns"].append("Multiple transactions below CTR threshold")
        detections["structuring"]["evidence"].append({
            "pattern": "Near-threshold clustering",
            "count": int(case_data.get("total_transactions", 0)),
            "transactions": [],
            "amounts": [],
            "threshold_percentage": 95.0,
        })
        detections["structuring"]["red_flags"] = [
            f"{int(case_data.get('total_transactions', 0))} transactions within 15% below CTR limit"
        ]
        patterns.append("Multiple transactions 85-99% of CTR threshold")
        evidence.extend(detections["structuring"]["evidence"])
        red_flags.extend(detections["structuring"].get("red_flags", []))

    # --- Rapid movement ---
    if case_data.get("rapid_movement_flag"):
        detections["structuring"]["detected"] = True
        detections["structuring"]["confidence"] = max(
            detections["structuring"]["confidence"], 0.82
        )
        detections["structuring"]["patterns"].append("Rapid sequential transactions")
        detections["structuring"]["evidence"].append({
            "pattern": "Temporal clustering",
            "rapid_sequence_count": int(case_data.get("total_transactions", 0)),
            "average_gap_days": max(1, int(case_data.get("transaction_period_days", 30)) // max(int(case_data.get("total_transactions", 1)), 1)),
        })
        patterns.append("Rapid sequential transactions")
        evidence.append(detections["structuring"]["evidence"][-1])
        red_flags.append(
            f"Rapid fund movement over {int(case_data.get('transaction_period_days', 0))} days"
        )

    # --- Layering / foreign ---
    if case_data.get("foreign_transfer"):
        detections["layering"]["detected"] = True
        detections["layering"]["confidence"] = 0.78
        detections["layering"]["patterns"].append(
            "International wire transfers following cash deposits"
        )
        detections["layering"]["evidence"].append({
            "pattern": "Layering via international transfers",
            "international_count": int(case_data.get("no_of_countries", 0)),
            "destinations": [],
            "total_amount": float(case_data.get("total_amount_inr", 0)),
        })
        patterns.append("International wire transfers following cash deposits")
        evidence.append(detections["layering"]["evidence"][-1])

    # --- High-risk country ---
    if case_data.get("high_risk_country_flag"):
        red_flags.append("Transactions involving high-risk jurisdictions")
        patterns.append("High-risk country involvement")

    # --- Risk score ---
    risk_map = {"Low": 0.15, "Medium": 0.45, "High": 0.72, "Critical": 0.92}
    risk_score = risk_map.get(case_data.get("risk_rating", "Medium"), 0.45)
    detected_count = sum(1 for d in detections.values() if d["detected"])
    risk_score = min(risk_score + detected_count * 0.03, 1.0)

    overall_risk = "LOW"
    if risk_score >= 0.75:
        overall_risk = "CRITICAL"
    elif risk_score >= 0.50:
        overall_risk = "HIGH"
    elif risk_score >= 0.30:
        overall_risk = "MEDIUM"

    return {
        "overall_risk": overall_risk,
        "risk_score": risk_score,
        "detections": detections,
        "all_patterns": patterns,
        "all_evidence": evidence,
        "all_red_flags": red_flags,
        "transaction_summary": {
            "total_count": int(case_data.get("total_transactions", 0)),
            "total_amount": float(case_data.get("total_amount_inr", 0)),
            "date_range": {
                "start": "N/A",
                "end": "N/A",
            },
            "unique_locations": int(case_data.get("no_of_countries", 1)),
        },
    }


# ---------- Helpers ----------

def _safe_bool(value) -> bool:
    """Convert various truthy/falsy representations to Python bool."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes", "y")
    return False

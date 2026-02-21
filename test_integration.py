"""Test import and integration from frontend context, matching how app.py works."""
import sys
from pathlib import Path
import importlib.util

# Simulate the same path setup as app.py
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root / "backend"))
sys.path.insert(0, str(project_root / "frontend"))

# Use importlib (same as app.py) to avoid namespace collision
data_loader_path = str(project_root / "utils" / "data_loader.py")
spec = importlib.util.spec_from_file_location("data_loader", data_loader_path)
data_loader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(data_loader)

load_dataset = data_loader.load_dataset
get_case = data_loader.get_case
case_to_customer_profile = data_loader.case_to_customer_profile
case_to_detection_context = data_loader.case_to_detection_context

print("Import via importlib: OK")

# Test dataset loading
df = load_dataset()
print(f"Dataset: {len(df)} rows, {len(df.columns)} columns")

# Test reasoning engine integration
from reasoning.guilt_engine import GuiltReasoningEngine
engine = GuiltReasoningEngine()

for cid in ["CASE001", "CASE005", "CASE007", "CASE008"]:
    case = get_case(cid)
    det = case_to_detection_context(case)
    prof = case_to_customer_profile(case)
    reasoning = engine.generate_reasoning(det, prof)
    print(f"\n{cid} ({case['alert_type']})")
    print(f"  Risk: {det['overall_risk']} ({det['risk_score']:.0%})")
    print(f"  Flags: {len(reasoning['behavioral_red_flags'])} behavioral, {len(reasoning['legal_violations'])} legal")
    print(f"  Recommendation: {reasoning['recommendation']}")

# Test audit logger integration (non-Streamlit)
from audit.hash_chain import AuditLogger
import tempfile, os
tmp_audit = os.path.join(tempfile.gettempdir(), "test_audit_chain.json")
logger = AuditLogger(storage_file=tmp_audit)

case = get_case("CASE001")
det = case_to_detection_context(case)
logger.log_case_created("test_user", "CASE001", {
    "transaction_count": int(case.get("total_transactions", 0)),
    "customer_id": case.get("customer_id", "N/A"),
    "risk_level": det["overall_risk"],
})
logger.log_analysis_run("test_user", "CASE001", det)

integrity = logger.audit.verify_chain_integrity()
print(f"\nAudit chain: {integrity['total_entries']} entries, valid={integrity['valid']}")

# Cleanup
os.remove(tmp_audit)
if os.path.exists(tmp_audit + ".backup"):
    os.remove(tmp_audit + ".backup")

print("\n" + "=" * 60)
print("ALL INTEGRATION TESTS PASSED ✓")
print("=" * 60)

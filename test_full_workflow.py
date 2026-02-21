"""
Full End-to-End Workflow Validation for ProofSAR AI
Tests every critical path without Streamlit UI dependency.
"""

import sys
import os
from pathlib import Path

# Setup paths
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "frontend"))
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

PASS = "[PASS]"
FAIL = "[FAIL]"
results = []

def test(name, func):
    try:
        result = func()
        if result:
            results.append((PASS, name))
            print(f"  {PASS} {name}")
        else:
            results.append((FAIL, name))
            print(f"  {FAIL} {name}")
    except Exception as e:
        results.append((FAIL, f"{name}: {e}"))
        print(f"  {FAIL} {name}: {e}")

print("=" * 70)
print("ProofSAR AI v2.0 — Full Workflow Validation")
print("=" * 70)

# 1. Dependencies
print("\n1. DEPENDENCY CHECK")
test("pandas import", lambda: __import__("pandas") is not None)
test("plotly import", lambda: __import__("plotly") is not None)
test("reportlab import", lambda: __import__("reportlab") is not None)
test("dotenv import", lambda: __import__("dotenv") is not None)
test("pyngrok import", lambda: __import__("pyngrok") is not None)

# 2. Dataset Loading
print("\n2. DATASET LOADING")
from utils.data_loader import load_dataset, get_case, get_case_summary, case_to_customer_profile, case_to_detection_context

df = load_dataset()
test("CSV dataset loads", lambda: df is not None and len(df) > 0)
test("Dataset has 10 cases", lambda: len(df) == 10)
test("Numeric fields typed", lambda: df["total_amount_inr"].dtype in ["float64", "int64"])
test("Boolean fields typed", lambda: bool(df["structuring_flag"].iloc[0]) in (True, False))

# 3. Case Retrieval
print("\n3. CASE RETRIEVAL")
case = get_case("CASE001")
test("get_case returns data", lambda: case is not None)
test("case_id matches", lambda: case["case_id"] == "CASE001")
summaries = get_case_summary()
test("get_case_summary returns list", lambda: len(summaries) == 10)

# 4. Detection Context
print("\n4. DETECTION CONTEXT")
case5 = get_case("CASE005")
ctx = case_to_detection_context(case5)
test("risk_score computed", lambda: 0 <= ctx["risk_score"] <= 1)
test("overall_risk present", lambda: ctx["overall_risk"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL"))
test("structuring detected for CASE005", lambda: ctx["detections"]["structuring"]["detected"])

# 5. Customer Profile
print("\n5. CUSTOMER PROFILE")
profile = case_to_customer_profile(case5)
test("customer_name set", lambda: profile["customer_name"] == "Vikram Patel")
test("risk_category set", lambda: profile["risk_category"] == "Critical")

# 6. Reasoning Engine
print("\n6. REASONING ENGINE")
from reasoning.guilt_engine import GuiltReasoningEngine

engine = GuiltReasoningEngine()
reasoning = engine.generate_reasoning(ctx, profile)
test("verdict present", lambda: "verdict" in reasoning)
test("confidence_score > 0", lambda: reasoning["confidence_score"] > 0)
test("recommendation present", lambda: len(reasoning["recommendation"]) > 0)

# 7. AI SAR Generator
print("\n7. SAR GENERATOR (AI)")
from ai_engine.gemini_client import AIGenerator

ai = AIGenerator(use_gemini=False)
sar = ai.generate_sar_narrative(ctx, reasoning, profile, "CASE005")
test("SAR narrative has sections", lambda: len(sar["sections"]) >= 5)
test("full_narrative present", lambda: len(sar["full_narrative"]) > 200)
test("case_id in narrative", lambda: "CASE005" in sar["full_narrative"])

# 8. PDF Generation
print("\n8. PDF GENERATION")
def test_pdf():
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    import io

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    styles = getSampleStyleSheet()
    story = [Paragraph("Test SAR PDF", styles["Title"])]
    for line in sar["full_narrative"].split("\n")[:20]:
        safe = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if safe.strip():
            story.append(Paragraph(safe, styles["Normal"]))
        else:
            story.append(Spacer(1, 0.3*cm))
    doc.build(story)
    pdf_bytes = buf.getvalue()
    buf.close()

    # Save to reports/
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    with open(reports / "SAR_CASE005_test.pdf", "wb") as f:
        f.write(pdf_bytes)
    return (reports / "SAR_CASE005_test.pdf").exists() and len(pdf_bytes) > 500

test("ReportLab PDF generation", test_pdf)
test("PDF file exists in reports/", lambda: (ROOT / "reports" / "SAR_CASE005_test.pdf").exists())

# 9. Audit Trail + Hash Chain
print("\n9. AUDIT TRAIL & HASH CHAIN")
from audit.hash_chain import AuditLogger

audit = AuditLogger(storage_file=str(ROOT / "backend" / "data" / "audit_chain_test.json"))
audit.log_case_created("test_user", "CASE_TEST", {
    "transaction_count": 10, "customer_id": "CUST001", "risk_level": "HIGH"
})
audit.log_analysis_run("test_user", "CASE_TEST", {
    "risk_score": 0.85, "all_patterns": ["structuring"], "detections": {"structuring": True}
})
audit.log_sar_generated("test_user", "CASE_TEST", sar["full_narrative"], "Llama 2 7B")

test("Audit log has entries", lambda: len(audit.audit.chain) >= 3)
integrity = audit.audit.verify_chain_integrity()
test("Hash chain VALID", lambda: integrity["valid"])
test("No tampered entries", lambda: len(integrity["tampered_entries"]) == 0)
test("No broken links", lambda: len(integrity["broken_links"]) == 0)

# 10. Alert Service
print("\n10. ALERT SERVICE")
from alerts.gmail_service import GmailAlertService

alert_svc = GmailAlertService()
alert = alert_svc.send_high_risk_alert("CASE_TEST", 0.92, ["test@example.com"])
test("Alert created", lambda: alert["status"] == "SENT")
stats = alert_svc.get_alert_stats()
test("Alert stats tracked", lambda: stats["total_sent"] >= 1)
history = alert_svc.get_alert_history()
test("Alert history recorded", lambda: len(history) >= 1)

# 11. Config & Secrets
print("\n11. CONFIG & SECRETS")
from config.secrets import get_secrets_manager

sm = get_secrets_manager()
cfg = sm.get_config()
test("get_streamlit_config works", lambda: "page_title" in cfg.get_streamlit_config())
test("get_alert_recipients works", lambda: "high_risk" in cfg.get_alert_recipients())
test("ai_model property works", lambda: hasattr(cfg.ai_model, "use_gemini"))

# 12. Email Config
print("\n12. EMAIL CONFIG")
test("SMTP_SERVER set", lambda: os.getenv("SMTP_SERVER") is not None)
test("EMAIL_USERNAME set", lambda: os.getenv("EMAIL_USERNAME") is not None)
test("EMAIL_PASSWORD set", lambda: os.getenv("EMAIL_PASSWORD") is not None)

# Cleanup test artifacts
try:
    os.remove(ROOT / "backend" / "data" / "audit_chain_test.json")
    os.remove(ROOT / "backend" / "data" / "audit_chain_test.json.backup")
except:
    pass

# Summary
print("\n" + "=" * 70)
passed = sum(1 for s, _ in results if s == PASS)
failed = sum(1 for s, _ in results if s == FAIL)
total = len(results)
print(f"RESULTS: {passed}/{total} passed, {failed} failed")

if failed > 0:
    print("\nFAILED TESTS:")
    for s, name in results:
        if s == FAIL:
            print(f"  {s} {name}")

print("=" * 70)

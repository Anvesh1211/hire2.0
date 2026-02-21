"""Targeted import test."""
import sys, os, traceback
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
load_dotenv()
sys.path.insert(0, "backend")
sys.path.insert(0, "frontend")

print("=== Backend Modules ===")

tests = {
    "detection": lambda: __import__("detection.structuring", fromlist=["ComprehensiveDetectionEngine"]),
    "reasoning": lambda: __import__("reasoning.guilt_engine", fromlist=["GuiltReasoningEngine"]),
    "ai_engine": lambda: __import__("ai_engine.gemini_client", fromlist=["AIGenerator"]),
    "audit": lambda: __import__("audit.hash_chain", fromlist=["AuditLogger"]),
    "alerts.gmail": lambda: __import__("alerts.gmail_service", fromlist=["GmailAlertService"]),
    "alert_manager": lambda: __import__("alert_manager", fromlist=["AlertManager"]),
}

for name, fn in tests.items():
    try:
        fn()
        print(f"  [OK] {name}")
    except Exception as e:
        print(f"  [FAIL] {name}: {e}")

print("\n=== Frontend email_sender ===")
try:
    from utils import email_sender
    print("  [OK] email_sender")
except Exception as e:
    print(f"  [FAIL] email_sender: {type(e).__name__}: {e}")

print("\n=== Config secrets ===")
try:
    from config.secrets import get_secrets_manager
    sm = get_secrets_manager()
    print(f"  [OK] secrets manager: {type(sm).__name__}")
except Exception as e:
    print(f"  [FAIL/WARN] config.secrets: {type(e).__name__}: {e}")

print("\nDone.")

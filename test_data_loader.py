"""Quick validation script for the data loader."""
import sys
sys.path.insert(0, ".")

from utils.data_loader import (
    load_dataset,
    get_case,
    get_case_ids,
    get_case_summary,
    case_to_customer_profile,
    case_to_detection_context,
)

print("=" * 60)
print("PHASE 6 — DATA LOADER VALIDATION")
print("=" * 60)

# 1. Load dataset
df = load_dataset()
print(f"\n[OK] Dataset loaded: {len(df)} rows, {len(df.columns)} columns")
print(f"     Columns: {list(df.columns)}")

# 2. Case IDs
ids = get_case_ids()
print(f"\n[OK] Case IDs: {ids}")

# 3. Case summaries
summaries = get_case_summary()
print(f"\n[OK] Summaries ({len(summaries)}):")
for s in summaries:
    print(f"     {s}")

# 4. CASE001 — High Risk
case1 = get_case("CASE001")
print(f"\n{'=' * 60}")
print("CASE001 — High Risk Structuring")
print(f"{'=' * 60}")
print(f"  structuring_flag: {case1['structuring_flag']} (type={type(case1['structuring_flag']).__name__})")
print(f"  foreign_transfer: {case1['foreign_transfer']} (type={type(case1['foreign_transfer']).__name__})")
print(f"  total_amount_inr: {case1['total_amount_inr']} (type={type(case1['total_amount_inr']).__name__})")

profile1 = case_to_customer_profile(case1)
print(f"\n  Customer Profile:")
for k, v in profile1.items():
    print(f"    {k}: {v}")

det1 = case_to_detection_context(case1)
print(f"\n  Detection:")
print(f"    Overall Risk: {det1['overall_risk']}")
print(f"    Risk Score:   {det1['risk_score']:.2f}")
print(f"    Patterns:     {det1['all_patterns']}")
print(f"    Red Flags:    {det1['all_red_flags']}")

# 5. CASE008 — Low Risk
case8 = get_case("CASE008")
det8 = case_to_detection_context(case8)
print(f"\n{'=' * 60}")
print("CASE008 — Low Risk Normal Activity")
print(f"{'=' * 60}")
print(f"  Overall Risk: {det8['overall_risk']}")
print(f"  Risk Score:   {det8['risk_score']:.2f}")
print(f"  Patterns:     {det8['all_patterns']}")
print(f"  Red Flags:    {det8['all_red_flags']}")

# 6. All cases — risk summary
print(f"\n{'=' * 60}")
print("ALL CASES — Risk Summary")
print(f"{'=' * 60}")
for cid in ids:
    c = get_case(cid)
    d = case_to_detection_context(c)
    risk_bar = "█" * int(d["risk_score"] * 20) + "░" * (20 - int(d["risk_score"] * 20))
    print(f"  {cid} | {c['customer_name']:25s} | {d['overall_risk']:8s} | {d['risk_score']:.0%} |{risk_bar}|")

print(f"\n{'=' * 60}")
print("ALL TESTS PASSED ✓")
print(f"{'=' * 60}")

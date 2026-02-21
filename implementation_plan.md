# ProofSAR AI — CSV Dataset Integration: Implementation Plan

**Author**: Antigravity (AI Systems Engineer)  
**Date**: 2026-02-21  
**Status**: In Progress  

---

## 1. Objective

Integrate a structured CSV test dataset into the existing ProofSAR AI system to enable:
- One-click demo-ready case selection
- Automated population of session data from CSV rows
- End-to-end workflow validation without manual data entry

---

## 2. Current Architecture Analysis

### Case Input Flow (existing)
1. User navigates to **📊 Case Analysis** page
2. `EnterpriseUploadZone.render_upload_interface()` renders CSV upload + Demo Data button
3. Uploaded/Demo CSV is validated against `required_columns`: `transaction_id`, `account_id`, `amount`, `timestamp`
4. Data is stored in `st.session_state.uploaded_df`
5. Detection runs via `ComprehensiveDetectionEngine.analyze_all(df)` on transaction-level data
6. Results stored via `session_manager.set_case_data(case_id, detection_results, reasoning_results)`

### Key Insight
The **existing detection engine** operates on **transaction-level data** (individual transactions with amounts, dates, types). The **new CSV dataset** provides **case-level metadata** (customer info, alert type, aggregated stats). These serve **different purposes** and must coexist.

---

## 3. Data Mapping Strategy

### New CSV Fields → Session/Case Data Schema

| CSV Field | Maps To | Purpose |
|---|---|---|
| `case_id` | `st.session_state.case_id` | Unique case identifier |
| `customer_id` | `customer_profile['customer_id']` | Customer reference |
| `customer_name` | `customer_profile['customer_name']` | Customer name |
| `age` | `customer_profile['age']` | Demographics |
| `occupation` | `customer_profile['occupation']` | Employment info |
| `risk_rating` | `customer_profile['risk_category']` | Pre-assessed risk |
| `account_number` | `customer_profile['account_number']` | Account reference |
| `account_type` | `customer_profile['account_type']` | Account classification |
| `kyc_status` | `customer_profile['kyc_status']` | KYC verification status |
| `alert_type` | Detection context | Alert classification |
| `total_transactions` | Transaction summary | Count |
| `total_amount_inr` | Transaction summary | Volume |
| `no_of_senders` | Transaction summary | Sender count |
| `no_of_countries` | Transaction summary | Geographic spread |
| `foreign_transfer` | Boolean flag | International activity |
| `structuring_flag` | Boolean flag | Structuring indicator |
| `rapid_movement_flag` | Boolean flag | Rapid movement indicator |
| `high_risk_country_flag` | Boolean flag | Jurisdiction risk |
| `transaction_period_days` | Transaction summary | Time window |
| `suspicion_reason` | Reasoning context | Narrative seed |

---

## 4. File Changes

### New Files
| File | Purpose |
|---|---|
| `data/sar_test_dataset.csv` | 10-row AML test dataset |
| `utils/data_loader.py` | Dataset loading + case retrieval utility |

### Modified Files
| File | Change | Risk |
|---|---|---|
| `frontend/app.py` | Add case selector dropdown in analysis page | **Low** — additive only |
| `frontend/utils/session_manager.py` | Add `set_case_from_dataset()` method | **Low** — new method |
| `frontend/components/upload_zone.py` | Add dataset case selector section | **Low** — additive, below existing upload |

---

## 5. Risk Analysis

| Risk | Mitigation |
|---|---|
| Missing CSV fields crash detection | Default value fallback for all fields |
| Boolean string → Python bool conversion | Explicit `str.lower() == 'true'` conversion |
| Numeric field type mismatch | `pd.to_numeric(errors='coerce')` with fallback |
| UI layout change | Selector added WITHIN existing card, no nav changes |
| Session overwrite | Merge strategy — update only non-None fields |
| Import path issues | Use relative imports consistent with existing code |

---

## 6. Execution Order

1. ✅ Create `data/sar_test_dataset.csv`
2. ✅ Create `utils/data_loader.py`
3. ✅ Update `session_manager.py` — add `set_case_from_dataset()`
4. ✅ Update `app.py` — add dataset case selector in analysis page
5. ✅ Validate end-to-end workflow
6. ✅ Create `walkthrough.md`

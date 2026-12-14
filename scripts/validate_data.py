#!/usr/bin/env python3
"""Data-quality validation for the Healthcare Power BI v3 project.

Runs every check from audit section 6 of
~/workspace/powerbi-healthcare-v2/audit/AUDIT_REPORT.md (2026-11-09)
against the prepared CSVs, prints a pass/fail summary to stdout, and
writes machine-readable results to ../docs/validation_results.json and
../docs/validation_results.csv (paths relative to this script, i.e.
the v3 project folder).

DATA LOCATION
-------------
The script searches for the prepared CSVs in this order and uses the
first folder that contains Fact_Admissions.csv:
  1. ../data/ relative to this script (<v3>/data/) — the layout the
     brief assumed;
  2. ../HealthcarePowerBI.SemanticModel/data/ — where the v3 data
     actually ships (flat layout: all 12 CSVs in one folder, no
     data/synpuf/ subfolder). This is where the model builder put the
     audited tables on 2026-11-09, and where the DataFolder parameter
     must point on first open in Power BI Desktop;
  3. --data-dir PATH, if given explicitly (checked first, before 1-2);
  4. FALLBACK: the audited v1 tables at
     ~/workspace/powerbi-healthcare/data/ (+ data/synpuf/).
The run of 2026-11-09 first used the v1 fallback (v3/data/ did not
exist yet); the same day, after the model builder delivered the v3
CSVs, it was re-run against location 2 and passed there too. The
resolved path is recorded in the JSON/CSV output (field: data_dir)
and printed at the top of every run. Re-run the script whenever the
CSVs move; the fallback is only a stop-gap.

Usage:
    python scripts/validate_data.py [--data-dir PATH]

Exit code: 0 if every CRITICAL check passes, 1 otherwise.
CRITICAL = row counts, duplicates, referential integrity, financial
reconciliation, and the recomputed corrected follow-up / adjusted
readmission rates. A critical check FAILS only when its actual count
differs from the audit's known count (i.e. the data changed) or a
reconciliation difference is not $0.00. INFO checks (missing values,
outliers, inventory anomalies, sampling and coverage notes) report
their actual counts and never change the exit code: they describe
known characteristics of this data, not regressions.

Every check prints its ACTUAL count from this run, not the audit's
count. If a count differs from the audit, the check is marked FAIL
(critical) or DIFFERS (info) and the difference is shown.

Reference numbers: audit report 2026-11-09, sections 3-6.
Snapshot date for pharmacy expiry checks is read from
Fact_Inventory[Snapshot_Date] (2026-11-04), never TODAY().
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
DEFAULT_DATA_DIR = PROJECT_DIR / "data"
SEMANTIC_MODEL_DATA_DIR = PROJECT_DIR / "HealthcarePowerBI.SemanticModel" / "data"
FALLBACK_DATA_DIR = Path.home() / "workspace" / "powerbi-healthcare" / "data"

# Audit-known values (AUDIT_REPORT.md 2026-11-09, sections 3 and 6).
EXPECTED_ROWS = {
    "Dim_Patient": 112754, "Fact_Admissions": 66773, "Dim_Hospital": 2675,
    "Fact_FollowUp": 54507, "Fact_Prescriptions": 200000,
    "Fact_DrugCost_Monthly": 36, "Fact_Inventory": 106,
    "Fact_Sales_Monthly": 1272, "Dim_Medication": 106, "Dim_Supplier": 8,
}
EXPECTED = {
    "claim_total": 639260180.0,
    "avg_claim_payment": 9573.63,
    "avg_cost_per_admitted_patient": 16920.60,
    "total_drug_cost_sample": 12220640.0,
    "total_patient_pay_sample": 2051590.0,
    "inventory_value": 1813120.25,
    "pharmacy_revenue": 20030677.72,
    "pharmacy_cost": 12932980.25,
    "dup_claim_ids": 68,
    "dup_patient_admit": 160,
    "dup_patient_discharge_adm": 264,
    "dup_patient_discharge_fu": 236,
    "missing_primary_dx": 95,
    "missing_admitting_dx": 599,
    "null_days_to_next": 37780,
    "los_zero": 2266,
    "los_ne_calendar": 3596,
    "payments_le_zero": 2215,
    "payments_zero": 2160,
    "payments_negative": 55,
    "payment_min": -8000.0,
    "payments_at_cap_57000": 679,
    "negative_gaps": 1875,
    "zero_gaps": 290,
    "adm_missing_patient_rows": 818,
    "adm_missing_patient_distinct": 482,
    "fu_missing_patient_rows": 602,
    "rx_missing_patient_rows": 2063,
    "rx_missing_patient_distinct": 1013,
    "fu_days_gt_90": 16157,
    "skus_needing_reorder": 14,
    "skus_below_reorder": 29,
    "skus_expiring_90d": 9,
    "expiring_value_90d": 89036.77,
    "stock_health": {"Healthy": 62, "Low Stock": 24, "Expiring Soon": 8,
                     "Slow Moving": 9, "Stockout": 3},
    "eligible_discharges": 66460,
    "followup_corrected_numerator": 20569,
    "followup_corrected_rate_pct": 30.9,
    "readm7_adj_pct": 3.20, "readm14_adj_pct": 5.62, "readm30_adj_pct": 10.10,
    "pde_sample_rows": 200000, "pde_raw_rows": 5552421,
}
RAW_OUTPATIENT_BY_YEAR = {2008: 282896, 2009: 322358, 2010: 173971}

results = []  # each: dict(check_id, category, description, actual, expected, unit, severity, status, detail)


def record(check_id, category, description, actual, expected, unit, severity, detail=""):
    if expected is None:
        status = "INFO"
    elif isinstance(actual, float) or isinstance(expected, float):
        status = "PASS" if abs(float(actual) - float(expected)) < 0.005 else "FAIL"
    else:
        status = "PASS" if actual == expected else "FAIL"
    if severity == "info" and status == "FAIL":
        status = "DIFFERS"
    results.append({
        "check_id": check_id, "category": category, "description": description,
        "actual": actual, "expected": expected, "unit": unit,
        "severity": severity, "status": status, "detail": detail,
    })
    return status


def _find_csv(data_dir, sub, name):
    """Resolve a table CSV: v1 layout keeps SynPUF tables in a synpuf/
    subfolder; the v3 shipped layout is flat (all 12 CSVs in one folder)."""
    for candidate in (data_dir / sub / name if sub else data_dir / name,
                      data_dir / name):
        if candidate.exists():
            return candidate
    return data_dir / sub / name if sub else data_dir / name


def load(data_dir, sub, name, **kw):
    return pd.read_csv(_find_csv(data_dir, sub, name), **kw)


def _has_fact_admissions(data_dir):
    return (_find_csv(data_dir, "synpuf", "Fact_Admissions.csv").exists())


def main():
    ap = argparse.ArgumentParser(description="Validate v3 healthcare Power BI data.")
    ap.add_argument("--data-dir", default=None, help="Folder holding the prepared CSVs")
    args = ap.parse_args()

    if args.data_dir:
        data_dir = Path(args.data_dir).expanduser().resolve()
        source_note = "explicit --data-dir"
    elif _has_fact_admissions(DEFAULT_DATA_DIR):
        data_dir = DEFAULT_DATA_DIR
        source_note = "v3 data folder (../data relative to this script)"
    elif _has_fact_admissions(SEMANTIC_MODEL_DATA_DIR):
        data_dir = SEMANTIC_MODEL_DATA_DIR
        source_note = ("v3 shipped data folder "
                       "(../HealthcarePowerBI.SemanticModel/data, flat layout)")
    elif _has_fact_admissions(FALLBACK_DATA_DIR):
        data_dir = FALLBACK_DATA_DIR
        source_note = ("FALLBACK: v3/data/ not populated yet; ran against the "
                       "audited v1 tables at ~/workspace/powerbi-healthcare/data/")
    else:
        print("ERROR: no data found. Expected CSVs in ../data/, "
              "../HealthcarePowerBI.SemanticModel/data/, or "
              "~/workspace/powerbi-healthcare/data/.", file=sys.stderr)
        return 1
    print(f"Data dir: {data_dir}  ({source_note})")

    adm = load(data_dir, "synpuf", "Fact_Admissions.csv",
               parse_dates=["Admit_Date", "Discharge_Date"])
    pat = load(data_dir, "synpuf", "Dim_Patient.csv", dtype=str)
    fu = load(data_dir, "synpuf", "Fact_FollowUp.csv",
              parse_dates=["Discharge_Date", "FollowUp_Date"])
    rx = load(data_dir, "synpuf", "Fact_Prescriptions.csv",
              parse_dates=["Service_Date"], low_memory=False)
    dcm = load(data_dir, "synpuf", "Fact_DrugCost_Monthly.csv")
    dd = load(data_dir, "synpuf", "Dim_Date.csv", parse_dates=["Date"])
    hosp = load(data_dir, "synpuf", "Dim_Hospital.csv")
    inv = load(data_dir, "", "Fact_Inventory.csv",
               parse_dates=["Expiry_Date", "Snapshot_Date"])
    sales = load(data_dir, "", "Fact_Sales_Monthly.csv")
    med = load(data_dir, "", "Dim_Medication.csv")
    sup = load(data_dir, "", "Dim_Supplier.csv")

    # ---------------------------------------------------------------- row counts
    tables = {"Dim_Patient": pat, "Fact_Admissions": adm, "Dim_Hospital": hosp,
              "Fact_FollowUp": fu, "Fact_Prescriptions": rx,
              "Fact_DrugCost_Monthly": dcm, "Fact_Inventory": inv,
              "Fact_Sales_Monthly": sales, "Dim_Medication": med,
              "Dim_Supplier": sup}
    for name, df in tables.items():
        record(f"rows_{name}", "row_counts", f"Row count: {name}",
               len(df), EXPECTED_ROWS[name], "rows", "critical")
    # Dim_Date: expected = (max-min).days + 1, so the v3 extension to
    # 2007-11-01 changes the expected count legitimately (v1: 6,940 rows,
    # 2008-01-01 -> 2026-12-31; v3: 7,001 rows, 2007-11-01 -> 2026-12-31).
    dd_expected = (dd["Date"].max() - dd["Date"].min()).days + 1
    record("rows_Dim_Date", "row_counts",
           f"Row count: Dim_Date ({dd['Date'].min().date()} -> "
           f"{dd['Date'].max().date()})", len(dd), dd_expected, "rows",
           "critical", detail="Expected = calendar days in range, inclusive.")
    record("dim_date_starts_2007", "row_counts",
           "Dim_Date starts 2007-11-01 or earlier (v3 fix for the 226 "
           "pre-2008 admissions)", str(dd["Date"].min().date()),
           "2007-11-01", "date", "info",
           detail="v1 Dim_Date started 2008-01-01, orphaning 226 admissions. "
                  "Expect DIFFERS on v1 data; PASS once the v3 extended "
                  "Dim_Date (2007-11-01 -> 2026-12-31, 7,001 rows) is in place.")
    # Dim_Month (v3 addition): present once the model builder delivers it.
    dim_month_path = _find_csv(data_dir, "synpuf", "Dim_Month.csv")
    if dim_month_path.exists():
        dm = pd.read_csv(dim_month_path)
        dm_expected = len(pd.period_range(dd["Date"].min(), dd["Date"].max(), freq="M"))
        record("rows_Dim_Month", "row_counts", "Row count: Dim_Month",
               len(dm), dm_expected, "rows", "critical")
    else:
        record("rows_Dim_Month", "row_counts",
               "Dim_Month.csv not present yet (v3 model addition; expected "
               "once the model builder delivers it)", 0, None, "rows", "info")

    # ------------------------------------------------------------- duplicates
    record("dup_claim_id", "duplicates",
           "Duplicate Claim_ID values in Fact_Admissions (extra rows)",
           int(adm["Claim_ID"].duplicated().sum()), EXPECTED["dup_claim_ids"],
           "ids", "critical",
           detail="Same Claim_ID, different provider/dates/payments: split/ "
                  "transfer claim segments. Grain is NOT one row per Claim_ID.")
    record("dup_patient_admit", "duplicates",
           "Duplicate (Patient_ID, Admit_Date) pairs in Fact_Admissions",
           int(adm.duplicated(subset=["Patient_ID", "Admit_Date"]).sum()),
           EXPECTED["dup_patient_admit"], "pairs", "critical",
           detail="Same patient admitted twice on the same date "
                  "(overlapping/transfer stays).")
    record("dup_patient_discharge_adm", "duplicates",
           "Duplicate (Patient_ID, Discharge_Date) keys in Fact_Admissions",
           int(adm.duplicated(subset=["Patient_ID", "Discharge_Date"]).sum()),
           EXPECTED["dup_patient_discharge_adm"], "keys", "critical",
           detail="Breaks the only available follow-up join key.")
    record("dup_patient_discharge_fu", "duplicates",
           "Duplicate (Patient_ID, Discharge_Date) keys in Fact_FollowUp",
           int(fu.duplicated(subset=["Patient_ID", "Discharge_Date"]).sum()),
           EXPECTED["dup_patient_discharge_fu"], "keys", "critical",
           detail="54,507 rows -> 54,271 unique keys; table is not unique "
                  "on its stated grain.")
    record("dup_patient_dim", "duplicates", "Duplicate Patient_ID in Dim_Patient",
           int(pat["Patient_ID"].duplicated().sum()), 0, "ids", "critical")
    record("dup_provider_dim", "duplicates",
           "Duplicate Provider_Number in Dim_Hospital",
           int(hosp["Provider_Number"].duplicated().sum()), 0, "ids", "critical")
    record("dup_sku", "duplicates", "Duplicate SKU_ID in Fact_Inventory",
           int(inv["SKU_ID"].duplicated().sum()), 0, "ids", "critical")
    record("dup_med_month", "duplicates",
           "Duplicate (Medication_ID, Month) in Fact_Sales_Monthly",
           int(sales.duplicated(subset=["Medication_ID", "Month"]).sum()),
           0, "pairs", "critical")
    record("dup_date", "duplicates", "Duplicate Date in Dim_Date",
           int(dd["Date"].duplicated().sum()), 0, "dates", "critical")

    # ----------------------------------------------------------- missing values
    record("missing_primary_dx", "missing_values",
           "NULL Primary_Diagnosis in Fact_Admissions",
           int(adm["Primary_Diagnosis"].isna().sum()),
           EXPECTED["missing_primary_dx"], "rows", "info",
           detail=f"{100 * (1 - adm['Primary_Diagnosis'].isna().mean()):.2f}% complete.")
    record("missing_admitting_dx", "missing_values",
           "NULL Admitting_Diagnosis in Fact_Admissions",
           int(adm["Admitting_Diagnosis"].isna().sum()),
           EXPECTED["missing_admitting_dx"], "rows", "info",
           detail=f"{100 * (1 - adm['Admitting_Diagnosis'].isna().mean()):.2f}% complete.")
    record("null_days_to_next", "missing_values",
           "NULL Days_To_Next_Admission in Fact_Admissions",
           int(adm["Days_To_Next_Admission"].isna().sum()),
           EXPECTED["null_days_to_next"], "rows", "info",
           detail="STRUCTURAL, not a defect: last admission per patient "
                  "(37,780 rows = distinct-patient count). DAX treats them "
                  "as 'not readmitted'.")
    for name, df in tables.items():
        others = [c for c in df.columns
                  if c not in ("Primary_Diagnosis", "Admitting_Diagnosis",
                               "Days_To_Next_Admission")]
        missing = int(df[others].isna().sum().sum()) if others else 0
        record(f"missing_other_{name}", "missing_values",
               f"NULLs in all other columns of {name}", missing, 0,
               "cells", "critical" if name != "Fact_Admissions" else "info",
               detail="Only Fact_Admissions has any missing values at all.")
    # Completeness per table (for docs/VALIDATION_REPORT.md).
    completeness = {}
    for name, df in tables.items():
        completeness[name] = {
            "rows": len(df),
            "columns": list(df.columns),
            "cells_missing": int(df.isna().sum().sum()),
            "pct_cells_complete": round(100 * (1 - df.isna().sum().sum() / df.size), 4),
            "pct_rows_fully_complete": round(100 * (1 - df.isna().any(axis=1).mean()), 2),
            "per_column_missing": {c: int(df[c].isna().sum()) for c in df.columns
                                   if int(df[c].isna().sum()) > 0},
        }

    # ------------------------------------------------- invalid dates and values
    record("discharge_before_admit", "dates_values",
           "Discharge_Date < Admit_Date", int((adm["Discharge_Date"] < adm["Admit_Date"]).sum()),
           0, "rows", "critical")
    record("los_negative", "dates_values", "LOS_Days < 0",
           int((adm["LOS_Days"] < 0).sum()), 0, "rows", "critical")
    record("los_zero", "dates_values", "LOS_Days = 0 (utilization days)",
           int((adm["LOS_Days"] == 0).sum()), EXPECTED["los_zero"], "rows", "info",
           detail="Only 261 of these have a calendar date difference of 0; "
                  "2,005 claim 0 utilization days for multi-day stays.")
    cal_days = (adm["Discharge_Date"] - adm["Admit_Date"]).dt.days
    record("los_ne_calendar", "dates_values",
           "LOS_Days != calendar days (Discharge - Admit)",
           int((adm["LOS_Days"] != cal_days).sum()), EXPECTED["los_ne_calendar"],
           "rows", "info",
           detail="LOS is CLM_UTLZTN_DAY_CNT (utilization days), not calendar "
                  "days. Mean LOS 5.61 utilization vs 5.72 calendar days.")
    record("payments_le_zero", "dates_values", "Claim_Payment <= $0",
           int((adm["Claim_Payment"] <= 0).sum()), EXPECTED["payments_le_zero"],
           "rows", "info", detail="2,160 exactly $0; 55 negative.")
    record("payments_zero", "dates_values", "Claim_Payment = $0 exactly",
           int((adm["Claim_Payment"] == 0).sum()), EXPECTED["payments_zero"], "rows", "info")
    record("payments_negative", "dates_values", "Claim_Payment < $0",
           int((adm["Claim_Payment"] < 0).sum()), EXPECTED["payments_negative"],
           "rows", "info",
           detail="Minimum -$8,000 (1 row). Probably adjustments/denied "
                  "claims - undocumented. Finance review required.")
    record("payment_min", "dates_values", "Minimum Claim_Payment",
           float(adm["Claim_Payment"].min()), EXPECTED["payment_min"], "USD", "info")
    record("payments_at_cap", "dates_values",
           "Claim_Payment = $57,000 (maximum = p99: point mass at the cap)",
           int((adm["Claim_Payment"] == 57000).sum()),
           EXPECTED["payments_at_cap_57000"], "rows", "info",
           detail="Payments look top-coded at $57,000. p50 $7,000, p90 "
                  "$19,000, p95 $29,000.")
    # Admissions outside the Dim_Date range: 226 in v1 (Dim_Date starts
    # 2008-01-01); 0 expected once v3 extends Dim_Date to 2007-11-01.
    outside = int((adm["Admit_Date"] < dd["Date"].min()).sum()
                  + (adm["Admit_Date"] > dd["Date"].max()).sum())
    expected_outside = 226 if dd["Date"].min() > pd.Timestamp("2007-11-27") else 0
    record("admit_outside_dim_date", "dates_values",
           "Admissions with Admit_Date outside the Dim_Date range",
           outside, expected_outside, "rows", "critical",
           detail="The 226 late-2007 admissions (min Admit_Date 2007-11-27) "
                  "are systematically different: avg payment $12,473, avg LOS "
                  "11.9 utilization days. v3 fixes this by extending Dim_Date.")
    record("fu_after_discharge", "dates_values",
           "FollowUp_Date <= Discharge_Date",
           int((fu["FollowUp_Date"] <= fu["Discharge_Date"]).sum()), 0, "rows", "critical")
    record("fu_days_gt_90", "dates_values",
           "Days_To_FollowUp > 90 days (prep comment said 'within 90 days', "
           "but v1 code enforced no cap)",
           int((fu["Days_To_FollowUp"] > 90).sum()), EXPECTED["fu_days_gt_90"],
           "rows", "info",
           detail=f"Mean {fu['Days_To_FollowUp'].mean():.1f} days, median "
                  f"{int(fu['Days_To_FollowUp'].median())} days, max "
                  f"{int(fu['Days_To_FollowUp'].max())} days.")
    record("los_max", "dates_values", "Maximum LOS_Days (utilization days)",
           int(adm["LOS_Days"].max()), 136, "days", "info",
           detail="Long tail; p99 = 32 days, median = 4 days.")

    # ------------------------------------------------------ referential integrity
    pat_ids = set(pat["Patient_ID"])
    adm_missing = adm[~adm["Patient_ID"].isin(pat_ids)]
    record("ri_adm_patient", "referential_integrity",
           "Admissions whose Patient_ID is not in Dim_Patient",
           len(adm_missing), EXPECTED["adm_missing_patient_rows"], "rows", "critical",
           detail=f"{adm_missing['Patient_ID'].nunique()} distinct patients. "
                  "Patients in the claims files but absent from the 2010 "
                  "Beneficiary Summary. Their readmission rate is 12.22%, "
                  "the highest of any group, and DAX chronic measures "
                  "silently exclude them from both sides.")
    record("ri_adm_patient_distinct", "referential_integrity",
           "Distinct missing patients in Fact_Admissions",
           int(adm_missing["Patient_ID"].nunique()),
           EXPECTED["adm_missing_patient_distinct"], "patients", "critical")
    record("ri_fu_patient", "referential_integrity",
           "Follow-ups whose Patient_ID is not in Dim_Patient",
           int((~fu["Patient_ID"].isin(pat_ids)).sum()),
           EXPECTED["fu_missing_patient_rows"], "rows", "critical")
    rx_missing = rx[~rx["Patient_ID"].isin(pat_ids)]
    record("ri_rx_patient", "referential_integrity",
           "Prescriptions whose Patient_ID is not in Dim_Patient",
           len(rx_missing), EXPECTED["rx_missing_patient_rows"], "rows", "critical")
    record("ri_rx_patient_distinct", "referential_integrity",
           "Distinct missing patients in Fact_Prescriptions",
           int(rx_missing["Patient_ID"].nunique()),
           EXPECTED["rx_missing_patient_distinct"], "patients", "critical")
    record("ri_sales_med", "referential_integrity",
           "Sales rows with Medication_ID not in Dim_Medication",
           int((~sales["Medication_ID"].isin(set(med["Medication_ID"]))).sum()),
           0, "rows", "critical")
    record("ri_inv_med", "referential_integrity",
           "Inventory rows with Medication_ID not in Dim_Medication",
           int((~inv["Medication_ID"].isin(set(med["Medication_ID"]))).sum()),
           0, "rows", "critical")
    record("ri_inv_supplier", "referential_integrity",
           "Inventory rows with Supplier not in Dim_Supplier",
           int((~inv["Supplier"].isin(set(sup["Supplier"]))).sum()), 0, "rows", "critical")
    fu_keys = set(map(tuple, fu[["Patient_ID", "Discharge_Date"]]
                      .drop_duplicates().values))
    adm_keys = set(map(tuple, adm[["Patient_ID", "Discharge_Date"]]
                       .drop_duplicates().values))
    record("ri_fu_keys_in_adm", "referential_integrity",
           "Follow-up (Patient_ID, Discharge_Date) keys with no matching "
           "admission", len(fu_keys - adm_keys), 0, "keys", "critical")

    # ------------------------------------------------- financial reconciliation
    record("recon_claim_total", "reconciliation",
           "Total Claim_Payment", round(float(adm["Claim_Payment"].sum()), 2),
           EXPECTED["claim_total"], "USD", "critical")
    record("recon_avg_claim", "reconciliation",
           "Average Claim_Payment", round(float(adm["Claim_Payment"].mean()), 2),
           EXPECTED["avg_claim_payment"], "USD", "critical")
    record("recon_avg_per_admitted_patient", "reconciliation",
           "Avg claim cost per ADMITTED patient (total / 37,780)",
           round(float(adm["Claim_Payment"].sum() / adm["Patient_ID"].nunique()), 2),
           EXPECTED["avg_cost_per_admitted_patient"], "USD", "critical")
    record("recon_drug_total", "reconciliation",
           "Total Drug Cost (SAMPLE: 3.6% of PDE rows)",
           round(float(rx["Total_Drug_Cost"].sum()), 2),
           EXPECTED["total_drug_cost_sample"], "USD (sample)", "critical")
    record("recon_patient_pay", "reconciliation",
           "Total Patient Pay (Sample)",
           round(float(rx["Patient_Pay"].sum()), 2),
           EXPECTED["total_patient_pay_sample"], "USD (sample)", "critical")
    record("recon_dcm_fills", "reconciliation",
           "Fact_DrugCost_Monthly Fills minus Fact_Prescriptions rows",
           int(dcm["Fills"].sum()) - len(rx), 0, "rows", "critical",
           detail="Fact_DrugCost_Monthly duplicates Fact_Prescriptions "
                  "aggregates; keep it only as a Dim_Month-related summary.")
    record("recon_dcm_cost", "reconciliation",
           "Fact_DrugCost_Monthly Total_Cost minus Fact_Prescriptions "
           "Total_Drug_Cost", round(float(dcm["Total_Cost"].sum() - rx["Total_Drug_Cost"].sum()), 2),
           0.0, "USD", "critical")
    record("recon_dcm_pay", "reconciliation",
           "Fact_DrugCost_Monthly Patient_Pay minus Fact_Prescriptions "
           "Patient_Pay", round(float(dcm["Patient_Pay"].sum() - rx["Patient_Pay"].sum()), 2),
           0.0, "USD", "critical")
    inv["StockValue"] = inv["Current_Stock"] * inv["Unit_Cost"]
    record("recon_inventory_value", "reconciliation",
           "Inventory value (Current_Stock x Unit_Cost)",
           round(float(inv["StockValue"].sum()), 2),
           EXPECTED["inventory_value"], "USD", "critical")
    record("recon_pharmacy_revenue", "reconciliation",
           "Total pharmacy revenue (Fact_Sales_Monthly)",
           round(float(sales["Revenue"].sum()), 2),
           EXPECTED["pharmacy_revenue"], "USD", "critical")
    record("recon_pharmacy_cost", "reconciliation",
           "Total pharmacy cost (Fact_Sales_Monthly)",
           round(float(sales["Cost"].sum()), 2),
           EXPECTED["pharmacy_cost"], "USD", "critical")

    # ------------------------------------------------- readmission / follow-up
    gaps = adm["Days_To_Next_Admission"]
    record("readm_negative_gaps", "readmission",
           "Admissions with a NEGATIVE Days_To_Next_Admission (next stay "
           "starts before this discharge: overlapping stays / transfers)",
           int((gaps < 0).sum()), EXPECTED["negative_gaps"], "rows", "info",
           detail="The readmission flag requires gap >= 0, so all 1,875 are "
                  "counted as NOT readmitted.")
    record("readm_zero_gaps", "readmission",
           "Admissions with a 0-day gap (readmitted on discharge day)",
           int((gaps == 0).sum()), EXPECTED["zero_gaps"], "rows", "info",
           detail="Counted as readmitted. Same-day transfers and true "
                  "readmissions are conflated.")
    max_discharge = adm["Discharge_Date"].max()
    for window, key in ((7, "readm7_adj_pct"), (14, "readm14_adj_pct"),
                        (30, "readm30_adj_pct")):
        cutoff = max_discharge - pd.Timedelta(days=window)
        denom = adm[adm["Discharge_Date"] <= cutoff]
        numer = int(((gaps >= 0) & (gaps <= window)).sum())
        rate = round(100 * numer / len(denom), 2)
        record(f"readm{window}_adjusted", "readmission",
               f"Censoring-adjusted {window}-day readmission rate "
               f"({numer}/{len(denom)} eligible discharges)",
               rate, EXPECTED[key], "%", "critical",
               detail=f"Denominator restricted to Discharge_Date <= "
                      f"{cutoff.date()} so every counted discharge had a "
                      f"full {window}-day window inside the data.")
    naive30 = round(100 * float(adm["Readmitted_30d"].mean()), 2)
    record("readm30_naive", "readmission",
           "Naive 30-day readmission rate (stored flag, all discharges)",
           naive30, 10.05, "%", "info",
           detail="v3 reports the adjusted 10.10%, not this naive figure.")
    # Corrected follow-up rate (audit section 4 method).
    eligible = adm[adm["Discharge_Date"] <= pd.Timestamp("2010-12-01")]
    eligible_keys = set(map(tuple, eligible[["Patient_ID", "Discharge_Date"]]
                            .drop_duplicates().values))
    fu30_keys = set(map(tuple, fu[fu["FollowUp_Within_30d"] == 1]
                        [["Patient_ID", "Discharge_Date"]]
                        .drop_duplicates().values))
    numer = len(fu30_keys & eligible_keys)
    record("fu_eligible_discharges", "follow_up",
           "Eligible discharges (Discharge_Date <= 2010-12-01)",
           len(eligible), EXPECTED["eligible_discharges"], "discharges", "critical")
    record("fu_corrected_numerator", "follow_up",
           "Eligible discharges with a within-30-day follow-up "
           "(deduplicated join keys)",
           numer, EXPECTED["followup_corrected_numerator"], "discharges", "critical")
    fu_rate = round(100 * numer / len(eligible), 1) if len(eligible) else 0.0
    record("fu_corrected_rate", "follow_up",
           "CORRECTED 30-day follow-up rate (headline v3 KPI)",
           fu_rate, EXPECTED["followup_corrected_rate_pct"], "%", "critical",
           detail="Exact value 30.95% (20,569/66,460), reported as 30.9% "
                  "at one decimal place, matching the audit. "
                  "Old 37.9% used COUNTROWS(Fact_FollowUp) = 54,507 as the "
                  "denominator (only discharges with ANY later visit). "
                  "Correct denominator = all eligible discharges (66,460).")
    record("fu_naive_rate", "follow_up",
           "Naive follow-up rate as the old DAX computed it "
           "(20,683 / 54,507)", round(100 * int((fu["FollowUp_Within_30d"] == 1).sum()) / len(fu), 2),
           37.95, "%", "info",
           detail="Reproduces the old (wrong) 37.9%. Shown only to prove "
                  "the bug; do not ship.")
    # Follow-up grain flaw: visits on/after the next admission.
    adm_sorted = adm.sort_values(["Patient_ID", "Admit_Date"])
    next_adm = adm_sorted.groupby("Patient_ID")["Admit_Date"].shift(-1)
    adm_sorted = adm_sorted.assign(Next_Admit_Date=next_adm.values)
    fu_m = fu.merge(
        adm_sorted[["Patient_ID", "Discharge_Date", "Next_Admit_Date"]],
        on=["Patient_ID", "Discharge_Date"], how="left")
    has_next = fu_m["Next_Admit_Date"].notna()
    after = fu_m[has_next & (fu_m["FollowUp_Date"] >= fu_m["Next_Admit_Date"])]
    record("fu_after_readmission", "follow_up",
           "Follow-up rows whose visit falls on/after the patient's next "
           "admission date (grain flaw: the 'follow-up' may be a visit "
           "during/after a readmission)",
           len(after), None, "rows", "info",
           detail=f"Audit: 10,464 of 26,561 unique follow-ups with a "
                  f"subsequent admission (39.4%). This run counts rows, not "
                  f"unique keys; see docs/METHODOLOGY.md.")

    # ------------------------------------------------- inventory anomalies
    snapshot = inv["Snapshot_Date"].max()
    inv["DaysOfStock"] = inv["Current_Stock"] / inv["Avg_Daily_Sales"]
    inv["DaysToExpiry"] = (inv["Expiry_Date"] - snapshot).dt.days
    inv["ReorderQty"] = (inv["Avg_Daily_Sales"] * 30 - inv["Current_Stock"]).clip(lower=0)
    record("inv_negative_stock", "inventory",
           "SKUs with negative Current_Stock", int((inv["Current_Stock"] < 0).sum()),
           0, "SKUs", "critical")
    record("inv_zero_daily_sales", "inventory",
           "SKUs with zero Avg_Daily_Sales", int((inv["Avg_Daily_Sales"] == 0).sum()),
           0, "SKUs", "critical")
    record("inv_expired", "inventory",
           f"SKUs already expired as of snapshot {snapshot.date()}",
           int((inv["DaysToExpiry"] < 0).sum()), 0, "SKUs", "info")
    record("inv_needing_reorder", "inventory",
           "SKUs Needing Reorder (DaysOfStock < 7 and stock > 0)",
           int(((inv["DaysOfStock"] < 7) & (inv["Current_Stock"] > 0)).sum()),
           EXPECTED["skus_needing_reorder"], "SKUs", "critical",
           detail="v2 build guide said 4; the measure returns 14. 4 is the "
                  "top-4 by urgency, not the measure result.")
    record("inv_below_reorder", "inventory",
           "SKUs Below Reorder Level (Current_Stock < Reorder_Level)",
           int((inv["Current_Stock"] < inv["Reorder_Level"]).sum()),
           EXPECTED["skus_below_reorder"], "SKUs", "info",
           detail="The DAX ReorderQty ignores Reorder_Level (it uses "
                  "Avg_Daily_Sales x 30). Two competing reorder logics.")
    record("inv_expiring_90d", "inventory",
           "SKUs expiring within 90 days of snapshot",
           int((inv["DaysToExpiry"] <= 90).sum()),
           EXPECTED["skus_expiring_90d"], "SKUs", "critical",
           detail="One of the 9 (Zinc 50mg) is already a stockout (stock 0, "
                  "$0 at risk).")
    record("inv_expiring_value_90d", "inventory",
           "Stock value expiring within 90 days",
           round(float(inv.loc[inv["DaysToExpiry"] <= 90, "StockValue"].sum()), 2),
           EXPECTED["expiring_value_90d"], "USD", "critical")
    record("inv_reorder_value", "inventory",
           "Reorder Value (ReorderQty x Unit_Cost, 30 days of cover)",
           round(float((inv["ReorderQty"] * inv["Unit_Cost"]).sum()), 2),
           None, "USD", "info")
    record("inv_stockouts", "inventory", "Stockout SKUs (Current_Stock = 0)",
           int((inv["Current_Stock"] == 0).sum()), 3, "SKUs", "info")
    health = inv.apply(
        lambda r: ("Stockout" if r["Current_Stock"] == 0 else
                   "Expiring Soon" if r["DaysToExpiry"] <= 90 else
                   "Low Stock" if r["DaysOfStock"] < 14 else
                   "Slow Moving" if r["DaysOfStock"] > 90 else "Healthy"),
        axis=1).value_counts().to_dict()
    for status_name, expected_n in EXPECTED["stock_health"].items():
        record(f"inv_health_{status_name.lower().replace(' ', '_')}", "inventory",
               f"Stock health: {status_name} (snapshot {snapshot.date()})",
               int(health.get(status_name, 0)), expected_n, "SKUs", "info",
               detail="Anchored to Snapshot_Date. v1/v2 used TODAY(), so "
                      "these counts drifted on every refresh (Low Stock "
                      "24 -> 23 between 2026-11-04 and 2026-11-09).")

    # ------------------------------------------------- PDE sampling + coverage
    sample_frac = round(100 * EXPECTED["pde_sample_rows"] / EXPECTED["pde_raw_rows"], 2)
    record("pde_sample_fraction", "sampling_coverage",
           "Prescription table as a share of raw PDE rows "
           "(200,000 / 5,552,421)", sample_frac, 3.6, "%", "info",
           detail="Total Drug Cost $12,220,640 is a SAMPLE total. Implied "
                  "full-population total ~$339M (estimate only: "
                  "$12.22M / 0.036). Label every drug-cost figure '(Sample)'.")
    record("rx_zero_cost_rows", "sampling_coverage",
           "Sampled Rx rows with Total_Drug_Cost = $0",
           int((rx["Total_Drug_Cost"] == 0).sum()), 19866, "rows", "info",
           detail="9.9% of sampled fills cost $0 in the data.")
    rx_by_year = rx["Service_Date"].dt.year.value_counts()
    record("rx_2010_thinning", "sampling_coverage",
           "Sampled Rx rows in 2010 (vs 77,839 in 2009)",
           int(rx_by_year.get(2010, 0)), 50410, "rows", "info",
           detail="2010 thins out in every source file. Do not present "
                  "2010 trends as real trends.")
    dec2010 = int(((adm["Admit_Date"].dt.year == 2010)
                   & (adm["Admit_Date"].dt.month == 12)).sum())
    record("adm_dec2010", "sampling_coverage",
           "Admissions in Dec 2010 (vs 1,535-2,588/month in 2008)",
           dec2010, 257, "admissions", "info",
           detail="Raw outpatient volume falls every month in 2010 "
                  "(Jan 22,594 -> Dec 6,812 claims). Coverage artefact, "
                  "not a care pattern.")
    fu_cov = {}
    for year in (2008, 2009, 2010):
        elig_y = eligible[eligible["Discharge_Date"].dt.year == year]
        any_fu = elig_y.set_index(["Patient_ID", "Discharge_Date"]).index.isin(fu_keys)
        fu_cov[str(year)] = round(100 * float(any_fu.mean()), 1) if len(elig_y) else None
    record("fu_coverage_2010", "sampling_coverage",
           "Share of eligible 2010 discharges with ANY later follow-up "
           "record (2008: 96.0%, 2009: 86.5%)",
           fu_cov.get("2010"), 45.4, "%", "info",
           detail="The 2010 follow-up collapse (18.1% rate) is a coverage "
                  "artefact. 2008-2009 only: 34.5% (18,208/52,843).")

    # ------------------------------------------------- outputs
    docs_dir = PROJECT_DIR / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    summary = {
        "data_dir": str(data_dir),
        "data_source_note": source_note,
        "audit_reference": "powerbi-healthcare-v2/audit/AUDIT_REPORT.md (2026-11-09)",
        "snapshot_date": str(snapshot.date()),
        "max_discharge_date": str(max_discharge.date()),
        "completeness": completeness,
        "follow_up_coverage_by_year_pct": fu_cov,
        "checks": results,
    }
    (docs_dir / "validation_results.json").write_text(
        json.dumps(summary, indent=2, default=str))
    pd.DataFrame(results).to_csv(docs_dir / "validation_results.csv", index=False)

    # ------------------------------------------------- stdout summary
    crit = [r for r in results if r["severity"] == "critical"]
    failed = [r for r in crit if r["status"] == "FAIL"]
    differs = [r for r in results if r["status"] == "DIFFERS"]
    print(f"\n{'CHECK':<34}{'ACTUAL':>18}{'EXPECTED':>18}  STATUS")
    print("-" * 80)
    for r in results:
        print(f"{r['check_id']:<34}{str(r['actual'])[:18]:>18}"
              f"{str(r['expected'])[:18]:>18}  {r['status']}")
    print("-" * 80)
    print(f"CRITICAL: {len(crit) - len(failed)}/{len(crit)} passed; "
          f"{len(failed)} failed.")
    if differs:
        print(f"INFO checks differing from audit: "
              + ", ".join(f"{r['check_id']} (actual {r['actual']} vs audit "
                          f"{r['expected']})" for r in differs))
    for r in failed:
        print(f"  FAIL: {r['check_id']}: actual {r['actual']} vs expected "
              f"{r['expected']} — {r['description']}")
    print(f"Results written to {docs_dir / 'validation_results.json'} and "
          f"{docs_dir / 'validation_results.csv'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

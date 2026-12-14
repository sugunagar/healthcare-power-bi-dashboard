"""Build Power BI-ready tables from CMS DE-SynPUF Sample 1 (free, synthetic).
v3 — corrected prep script (audit fixes, 2026-11-09).

IMPORTANT HEADER NOTE: the v3 prepared CSVs were NOT regenerated from this
script. They are the audited v1/v2 tables (see docs/VALIDATION_REPORT.md).
This script is the CORRECTED, reproducible prep for future refreshes: if
you re-run it, the output tables will DIFFER from the audited v1/v2 tables
on purpose (smaller Fact_FollowUp, deduplicated Claim_IDs, extended
Dim_Date, new Dim_Month.csv). After any regeneration, re-run
scripts/validate_data.py and update docs/VALIDATION_REPORT.md before
publishing the numbers.

Fixes vs v1 (audit section 9.2), each marked FIX in the code:
  FIX 1 — Claim_ID is carried into Fact_FollowUp, so every follow-up row
          joins to exactly one admission.
  FIX 2 — the documented 90-day follow-up window is ENFORCED: a first
          outpatient contact more than 90 days after discharge is dropped
          and counted (v1 enforced no cap; max Days_To_FollowUp was 970).
  FIX 3 — a follow-up visit must fall BEFORE the patient's next admission
          (v1 counted visits during/after a readmission as follow-ups;
          39.4% of v1 follow-ups with a subsequent admission fell on or
          after that admission date).
  FIX 4 — duplicate Claim_IDs are deduplicated (68 in v1: split/transfer
          claim segments sharing one Claim_ID) and counted.
  FIX 5 — the 226 pre-2008 admissions (min Admit_Date 2007-11-27) are
          kept: Dim_Date now starts 2007-11-01 instead of 2008-01-01.
          They are NOT dropped.
  FIX 6 — the $57,000 payment cap and negative/zero payments are
          documented in the emitted DQ report (rows are kept, not dropped).
  FIX 7 — a DQ report (dq_report.json) is emitted next to the tables.
  FIX 8 — Dim_Month.csv is emitted (one row per calendar month) for the
          v3 model: it replaces the invalid Dim_Date[Year_Month] ->
          Fact_Sales_Monthly[Month] relationship. The key column is
          named Year_Month to match the model contract
          (Dim_Month[Year_Month]).

Download these four files from the CMS Sample 1 page first (no sign-in):
  https://www.cms.gov/data-research/statistics-trends-and-reports/medicare-claims-synthetic-public-use-files/cms-2008-2010-data-entrepreneurs-synthetic-public-use-file-de-synpuf/de10-sample-1
  - DE1.0 Sample 1 2010 Beneficiary Summary File (ZIP)
  - DE1.0 Sample 1 2008-2010 Inpatient Claims (ZIP)
  - DE1.0 Sample 1 2008-2010 Outpatient Claims (ZIP)
  - DE1.0 Sample 1 2008-2010 Prescription Drug Events (ZIP)

Usage:
  python synpuf_prep_v3.py <folder-with-the-4-unzipped-CSVs> <output-folder>

Outputs: Dim_Date.csv, Dim_Month.csv, Dim_Patient.csv, Dim_Hospital.csv,
Fact_Admissions.csv, Fact_FollowUp.csv, Fact_Prescriptions.csv (sampled
to 200k rows if larger), Fact_DrugCost_Monthly.csv, dq_report.json.

Honesty rules baked in:
  - SynPUF rows are SYNTHETIC people, not real patients. Never present them
    as real. Appointment scheduling is NOT in claims data: the "journey"
    starts at first contact (first carrier/outpatient claim), not at booking.
  - The script reads headers dynamically and only uses columns that exist;
    if a column is missing it prints the actual headers and stops, instead
    of silently inventing data.
"""
import json
import os
import sys

import pandas as pd

SAMPLE_CAP = 200_000
FOLLOWUP_WINDOW_DAYS = 90  # FIX 2: the documented follow-up window, now enforced.


def find(folder, *fragments):
    for f in sorted(os.listdir(folder)):
        if f.lower().endswith(".csv") and all(x in f for x in fragments):
            return os.path.join(folder, f)
    raise FileNotFoundError(f"No CSV in {folder} matching {fragments}")


def need(df, cols, label):
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise SystemExit(
            f"{label}: missing columns {missing}. Actual headers: {list(df.columns)}")
    return True


def main(src, out):
    os.makedirs(out, exist_ok=True)
    dq = {"script": "synpuf_prep_v3.py", "fixes_applied": "audit 9.2 (FIX 1-8)"}

    bene = pd.read_csv(find(src, "Beneficiary_Summary", "2010"),
                       dtype=str, low_memory=False)
    need(bene, ["DESYNPUF_ID"], "Beneficiary")
    bene["Patient_ID"] = bene["DESYNPUF_ID"]
    sex_map = {"1": "Male", "2": "Female"}
    race_map = {"1": "White", "2": "Black", "3": "Other", "5": "Hispanic"}
    pat = pd.DataFrame({
        "Patient_ID": bene["Patient_ID"],
        "Sex": bene.get("BENE_SEX_IDENT_CD", pd.Series(["Unknown"] * len(bene))).map(
            lambda v: sex_map.get(str(v), "Unknown")),
        "Race": bene.get("BENE_RACE_CD", pd.Series(["Unknown"] * len(bene))).map(
            lambda v: race_map.get(str(v), "Unknown")),
        "Birth_Year": pd.to_datetime(
            bene.get("BENE_BIRTH_DT"), errors="coerce").dt.year,
        "Death_Flag": bene.get("BENE_DEATH_DT", pd.Series([""] * len(bene))).notna().astype(int),
        "State_Code": bene.get("SP_STATE_CODE", "Unknown"),
        "County_Code": bene.get("BENE_COUNTY_CD", "Unknown"),
    })
    for col in ["SP_ALZHDMTA", "SP_CHF", "SP_CHRNKIDN", "SP_CNCR", "SP_COPD",
                "SP_DEPRESSN", "SP_DIABETES", "SP_ISCHMCHT", "SP_OSTEOPRS",
                "SP_RA_OA", "SP_STRKETIA"]:
        if col in bene.columns:
            pat[col.replace("SP_", "Chronic_")] = bene[col].fillna("0").astype(str)
    pat["Age_Group_2010"] = pd.cut(
        2010 - pat["Birth_Year"],
        [-1, 64, 74, 84, 200],
        labels=["Under 65", "65-74", "75-84", "85+"]).astype(str)
    pat.to_csv(os.path.join(out, "Dim_Patient.csv"), index=False)
    print("Dim_Patient:", len(pat))

    ip = pd.read_csv(find(src, "Inpatient_Claims"), dtype=str, low_memory=False)
    need(ip, ["DESYNPUF_ID", "CLM_ID", "CLM_FROM_DT", "CLM_THRU_DT"], "Inpatient")
    # Real SynPUF column names (verified against the Sample 1 headers):
    # admission = CLM_ADMSN_DT, discharge = NCH_BENE_DSCHRG_DT,
    # primary diagnosis = ICD9_DGNS_CD_1, admitting = ADMTNG_ICD9_DGNS_CD.
    # Fall back to the claim window dates if an admit/discharge date is blank.
    admit = pd.to_datetime(ip.get("CLM_ADMSN_DT"), errors="coerce")
    admit = admit.fillna(pd.to_datetime(ip["CLM_FROM_DT"], errors="coerce"))
    discharge = pd.to_datetime(ip.get("NCH_BENE_DSCHRG_DT"), errors="coerce")
    discharge = discharge.fillna(pd.to_datetime(ip["CLM_THRU_DT"], errors="coerce"))
    adm = pd.DataFrame({
        "Patient_ID": ip["DESYNPUF_ID"],
        "Claim_ID": ip["CLM_ID"],
        "Provider_Number": ip.get("PRVDR_NUM", "Unknown"),
        "Admit_Date": admit,
        "Discharge_Date": discharge,
        "Claim_Payment": pd.to_numeric(ip.get("CLM_PMT_AMT"), errors="coerce"),
        "Primary_Diagnosis": ip.get("ICD9_DGNS_CD_1", "Unknown"),
        "Admitting_Diagnosis": ip.get("ADMTNG_ICD9_DGNS_CD", "Unknown"),
        "DRG": ip.get("CLM_DRG_CD", "Unknown"),
        "LOS_Days": pd.to_numeric(ip.get("CLM_UTLZTN_DAY_CNT"), errors="coerce"),
    })
    adm = adm.dropna(subset=["Admit_Date", "Discharge_Date"])
    adm["LOS_Days"] = adm["LOS_Days"].fillna(
        (adm["Discharge_Date"] - adm["Admit_Date"]).dt.days)
    adm = adm.sort_values(["Patient_ID", "Admit_Date"])
    # FIX 4 — deduplicate Claim_ID. Audit: 68 Claim_IDs appear twice in v1
    # (split/transfer claim segments: same patient + same Claim_ID, different
    # provider, different admit dates, different payments — e.g. Claim_ID
    # 196011176996883). The grain is NOT "one row per Claim_ID", so a
    # duplicate cannot be resolved by dropping "the wrong one" on content:
    # keep the earliest admission per Claim_ID, drop the rest, and LOG it.
    # The dropped rows are claim segments, not data errors, and the count
    # goes into dq_report.json. Re-check the dropped segments by hand
    # before trusting any per-claim analysis.
    n_before_dedup = len(adm)
    adm = adm.drop_duplicates(subset=["Claim_ID"], keep="first")
    dq["duplicate_claim_ids_dropped"] = int(n_before_dedup - len(adm))
    dq["duplicate_claim_ids_note"] = (
        "Split/transfer claim segments sharing one Claim_ID; kept the "
        "earliest admission per Claim_ID. v1 audit count: 68.")
    # FIX 6 (part 1) — document the payment cap and negative/zero payments.
    # Rows are KEPT: these are real values in the source, and dropping them
    # would silently change the $639,260,180 claim total. Finance must
    # review them; see dq_report.json and docs/VALIDATION_REPORT.md.
    dq["claim_payments_zero"] = int((adm["Claim_Payment"] == 0).sum())
    dq["claim_payments_negative"] = int((adm["Claim_Payment"] < 0).sum())
    dq["claim_payment_min"] = float(adm["Claim_Payment"].min())
    dq["claim_payments_at_57000_cap"] = int((adm["Claim_Payment"] == 57000).sum())
    dq["claim_payment_cap_note"] = (
        "p99 = $57,000 = max: a point mass at the cap, i.e. payments look "
        "top-coded at $57,000 (679 rows in v1). Negative/zero payments are "
        "probably adjustments/denied claims — undocumented in the source.")
    dq["los_zero_rows"] = int((adm["LOS_Days"] == 0).sum())
    dq["los_ne_calendar_days"] = int(
        (adm["LOS_Days"] != (adm["Discharge_Date"] - adm["Admit_Date"]).dt.days).sum())
    dq["los_note"] = (
        "LOS_Days is CLM_UTLZTN_DAY_CNT (utilization days), not calendar "
        "days; it differs from Discharge-Admit in 5.4% of v1 rows. Label "
        "it 'utilization days' everywhere.")
    adm["Days_To_Next_Admission"] = (
        adm.groupby("Patient_ID")["Admit_Date"].shift(-1) - adm["Discharge_Date"]
    ).dt.days
    adm["Readmitted_30d"] = ((adm["Days_To_Next_Admission"] >= 0)
                             & (adm["Days_To_Next_Admission"] <= 30)).astype(int)
    # FIX 6 (part 2) — negative/zero readmission gaps are a definition
    # problem, not a data error: 1,875 v1 admissions have a negative gap
    # (next stay starts before this discharge — overlapping stays /
    # transfers) and are counted as NOT readmitted; 290 have a 0-day gap
    # and ARE counted. Log both; the v3 DAX uses censoring-adjusted rates.
    dq["readmission_negative_gaps"] = int((adm["Days_To_Next_Admission"] < 0).sum())
    dq["readmission_zero_day_gaps"] = int((adm["Days_To_Next_Admission"] == 0).sum())
    dq["admissions_missing_from_dim_patient"] = int(
        (~adm["Patient_ID"].isin(set(pat["Patient_ID"]))).sum())
    adm.to_csv(os.path.join(out, "Fact_Admissions.csv"), index=False)
    print("Fact_Admissions:", len(adm))

    hosp = (adm.groupby("Provider_Number").agg(
        Admissions=("Claim_ID", "count"),
        Avg_Payment=("Claim_Payment", "mean")).reset_index())
    hosp.to_csv(os.path.join(out, "Dim_Hospital.csv"), index=False)
    print("Dim_Hospital:", len(hosp))

    op = pd.read_csv(find(src, "Outpatient_Claims"), dtype=str, low_memory=False)
    need(op, ["DESYNPUF_ID", "CLM_FROM_DT"], "Outpatient")
    opd = pd.DataFrame({
        "Patient_ID": op["DESYNPUF_ID"],
        "Service_Date": pd.to_datetime(op["CLM_FROM_DT"], errors="coerce"),
    }).dropna()
    opd = opd.sort_values(["Patient_ID", "Service_Date"])
    visits_by_patient = {pid: g["Service_Date"].values
                         for pid, g in opd.groupby("Patient_ID")}
    # FIX 1 — carry Claim_ID into Fact_FollowUp: every follow-up row now
    # joins to exactly one admission. FIX 2 — enforce the 90-day window
    # the v1 comment promised but the code never applied (v1 max
    # Days_To_FollowUp was 970 days; 16,157 v1 rows were > 90 days).
    # FIX 3 — the visit must fall BEFORE the patient's next admission;
    # a visit on/after a readmission is not post-discharge follow-up
    # (39.4% of v1 follow-ups with a subsequent admission failed this).
    # Grain: one row per discharge that has a qualifying follow-up visit.
    # NOTE: the join key for the corrected follow-up rate is still
    # (Patient_ID, Discharge_Date), which is not unique in Fact_Admissions
    # (264 duplicate keys in v1) — the rate therefore deduplicates keys,
    # as documented in docs/METHODOLOGY.md. Carrying Claim_ID fixes the
    # row-level join; it does not make the date key unique.
    adm["Next_Admit_Date"] = (
        adm.groupby("Patient_ID")["Admit_Date"].shift(-1))
    dis = adm[["Patient_ID", "Claim_ID", "Discharge_Date",
               "Next_Admit_Date"]].copy()
    fu_rows = []
    dq["followup_discharges_no_later_visit"] = 0
    dq["followup_dropped_after_90d_cap"] = 0
    dq["followup_dropped_on_or_after_next_admission"] = 0
    dq["followup_duplicate_discharge_date_keys"] = int(
        dis.duplicated(subset=["Patient_ID", "Discharge_Date"]).sum())
    for pid, group in dis.groupby("Patient_ID"):
        visits = visits_by_patient.get(pid)
        if visits is None or len(visits) == 0:
            dq["followup_discharges_no_later_visit"] += len(group)
            continue
        for row in group.itertuples(index=False):
            d = pd.Timestamp(row.Discharge_Date)
            later = visits[visits > d]
            if len(later) == 0:
                dq["followup_discharges_no_later_visit"] += 1
                continue
            first = pd.Timestamp(later[0])
            if (first - d).days > FOLLOWUP_WINDOW_DAYS:
                # FIX 2: first contact is outside the 90-day window.
                dq["followup_dropped_after_90d_cap"] += 1
                continue
            if pd.notna(row.Next_Admit_Date) and first >= pd.Timestamp(row.Next_Admit_Date):
                # FIX 3: the visit is during/after a readmission.
                dq["followup_dropped_on_or_after_next_admission"] += 1
                continue
            fu_rows.append((pid, row.Claim_ID, d, first))
    fu = pd.DataFrame(fu_rows, columns=["Patient_ID", "Claim_ID",
                                        "Discharge_Date", "FollowUp_Date"])
    fu["Days_To_FollowUp"] = (fu["FollowUp_Date"] - fu["Discharge_Date"]).dt.days
    fu["FollowUp_Within_30d"] = (fu["Days_To_FollowUp"] <= 30).astype(int)
    dq["followup_rows_written"] = int(len(fu))
    dq["followup_note"] = (
        "Fact_FollowUp is SMALLER than the v1 54,507 rows by design: "
        "v1 rows > 90 days after discharge and v1 rows on/after the next "
        "admission are dropped here. Re-run scripts/validate_data.py "
        "after regenerating and update the follow-up rate accordingly.")
    fu.to_csv(os.path.join(out, "Fact_FollowUp.csv"), index=False)
    print("Fact_FollowUp:", len(fu))

    pde = pd.read_csv(find(src, "Prescription_Drug_Events"), dtype=str, low_memory=False)
    need(pde, ["DESYNPUF_ID", "SRVC_DT"], "PDE")
    rx = pd.DataFrame({
        "Patient_ID": pde["DESYNPUF_ID"],
        "Service_Date": pd.to_datetime(pde["SRVC_DT"], errors="coerce"),
        "Product_Service_ID": pde.get("PROD_SRVC_ID", "Unknown"),
        "Qty_Dispensed": pd.to_numeric(pde.get("QTY_DSPNSD_NUM"), errors="coerce"),
        "Days_Supply": pd.to_numeric(pde.get("DAYS_SUPLY_NUM"), errors="coerce"),
        "Patient_Pay": pd.to_numeric(pde.get("PTNT_PAY_AMT"), errors="coerce").fillna(0),
        "Total_Drug_Cost": pd.to_numeric(
            pde.get("TOT_RX_CST_AMT"), errors="coerce").fillna(0),
    }).dropna(subset=["Service_Date"])
    if len(rx) > SAMPLE_CAP:
        rx = rx.sample(SAMPLE_CAP, random_state=42)
    rx.to_csv(os.path.join(out, "Fact_Prescriptions.csv"), index=False)
    print("Fact_Prescriptions:", len(rx))
    monthly = (rx.assign(Month=rx["Service_Date"].dt.strftime("%Y-%m"))
                 .groupby("Month").agg(Fills=("Patient_ID", "count"),
                                       Total_Cost=("Total_Drug_Cost", "sum"),
                                       Patient_Pay=("Patient_Pay", "sum")).reset_index())
    monthly.to_csv(os.path.join(out, "Fact_DrugCost_Monthly.csv"), index=False)
    print("Fact_DrugCost_Monthly:", len(monthly))

    # FIX 5 — Dim_Date starts 2007-11-01, not 2008-01-01. The 226
    # late-2007 admissions (min Admit_Date 2007-11-27) had no date row in
    # v1 and showed as blank in every time visual. They are kept here,
    # not dropped: they are systematically different (v1: avg payment
    # $12,473 vs $9,574 overall, avg LOS 11.9 vs 5.6 utilization days),
    # so dropping them would bias the data. 7,001 rows (2007-11-01 ->
    # 2026-12-31) vs 6,940 in v1.
    dates = pd.date_range("2007-11-01", "2026-12-31")
    dim_date = pd.DataFrame({
        "Date": dates.date, "Year": dates.year, "Month": dates.month,
        "Month_Name": dates.strftime("%B"), "Quarter": dates.quarter,
        "Year_Month": dates.strftime("%Y-%m"),
    })
    dim_date.to_csv(os.path.join(out, "Dim_Date.csv"), index=False)
    print("Dim_Date:", len(dim_date))
    # FIX 8 — Dim_Month: one row per calendar month in the Dim_Date range.
    # This is the "one" side for the v3 month relationships
    # (Dim_Month[Year_Month] -> Fact_Sales_Monthly[Month] and
    # Dim_Month[Year_Month] -> Fact_DrugCost_Monthly[Month], plus
    # Dim_Date[Year_Month] -> Dim_Month[Year_Month]), replacing the
    # invalid Dim_Date[Year_Month] relationship (Year_Month is not unique
    # in Dim_Date: 228 distinct values over 6,940 rows). The key column
    # is named Year_Month to match the model contract.
    months = pd.period_range(dates.min(), dates.max(), freq="M")
    dim_month = pd.DataFrame({
        "Year_Month": months.strftime("%Y-%m"),
        "Year": months.year,
        "Month": months.month,
        "Month_Name": months.strftime("%B"),
        "Quarter": months.quarter,
    })
    dim_month.to_csv(os.path.join(out, "Dim_Month.csv"), index=False)
    print("Dim_Month:", len(dim_month))

    # FIX 7 — emit the DQ report. Counts only; no rows are dropped for
    # these issues (except the documented FIX 2/3/4 drops above).
    dq["rows"] = {
        "Dim_Patient": int(len(pat)), "Fact_Admissions": int(len(adm)),
        "Dim_Hospital": int(len(hosp)), "Fact_FollowUp": int(len(fu)),
        "Fact_Prescriptions": int(len(rx)),
        "Fact_DrugCost_Monthly": int(len(monthly)),
        "Dim_Date": int(len(dim_date)), "Dim_Month": int(len(dim_month)),
    }
    dq["claim_total_usd"] = round(float(adm["Claim_Payment"].sum()), 2)
    dq["followup_missing_patient_rows"] = int(
        (~fu["Patient_ID"].isin(set(pat["Patient_ID"]))).sum())
    dq["prescription_missing_patient_rows"] = int(
        (~rx["Patient_ID"].isin(set(pat["Patient_ID"]))).sum())
    dq["prescription_sample"] = {
        "sampled_rows": int(len(rx)),
        "raw_pde_rows": 5552421,
        "sample_fraction_pct": round(100 * len(rx) / 5552421, 2),
        "note": "Total Drug Cost is a SAMPLE total (~$339M implied "
                "population total, estimate only). Label '(Sample)'.",
    }
    with open(os.path.join(out, "dq_report.json"), "w") as fh:
        json.dump(dq, fh, indent=2, default=str)
    print("dq_report.json written. Key counts:")
    for key in ("duplicate_claim_ids_dropped",
                "followup_dropped_after_90d_cap",
                "followup_dropped_on_or_after_next_admission",
                "claim_payments_at_57000_cap", "claim_payments_negative"):
        print(f"  {key}: {dq[key]}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: python synpuf_prep_v3.py <csv-folder> <output-folder>")
    main(sys.argv[1], sys.argv[2])

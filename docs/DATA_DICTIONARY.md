# Data Dictionary — Healthcare Power BI v3

Source of every fact here: the audit of the v1/v2 tables
(~/workspace/powerbi-healthcare-v2/audit/AUDIT_REPORT.md`, 2026-11-09)
and the headers of the CSVs in `~/workspace/powerbi-healthcare/data/`
(the v3 tables are the audited v1/v2 tables, shipped in
`HealthcarePowerBI.SemanticModel/data/` — flat layout, all 12 CSVs in
one folder, no `data/synpuf/` subfolder; see the note at the end of
this file). Column lists below were verified against those CSV headers.

## The two halves — read this first

This model holds **two subject areas that share only `Dim_Date` /
`Dim_Month`**. They are **NOT joined at patient level**:

| Half | Source | What it is | Rows |
|---|---|---|---|
| Patient journey | CMS DE-SynPUF Sample 1 — **SYNTHETIC Medicare** beneficiaries, claims 2008–2010 | Inpatient admissions, outpatient follow-ups, prescription drug events | 66,773 admissions from 37,780 distinct admitted patients |
| Pharmacy | Independently **GENERATED synthetic** data (`scripts/generate_pharmacy_data.py`, seed 42) | Store inventory snapshot + monthly sales | 106 SKUs, 12 months of sales |

Joining pharmacy stock to these patients would be fabricated. The
report brings the halves together on pages, not on joins. Every
patient figure is synthetic; label the report "Synthetic data".

**Grain warnings that affect the whole model:** `Claim_ID` is **not
unique** in `Fact_Admissions` (68 duplicate IDs — split/transfer claim
segments). `Fact_FollowUp` has **no `Claim_ID`** in the shipped v3
tables, so its only join to admissions is (`Patient_ID`,
`Discharge_Date`), which is not unique in either table (264 / 236
duplicate keys). See `docs/METHODOLOGY.md`.

## Conventions used in the tables below

- **Type** is the type Power BI must use on import. Where the CSV
  stores something else, the mismatch is called out as a known issue.
- **Synthetic** = every row is synthetic data (SynPUF) or generated
  synthetic data (pharmacy). Nothing here is a real patient, a real
  hospital, or a real pharmacy.
- Money is USD for claims; pharmacy values are illustrative
  sample-data currency.

---

## Dim_Patient — one row per beneficiary in the 2010 Beneficiary Summary

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Dim_Patient.csv` — 112,754 rows, 0 duplicate `Patient_ID`, 0 missing values in any column.
- **Grain:** one row per `Patient_ID` (beneficiary).
- **Synthetic:** yes — CMS DE-SynPUF Sample 1.
- **Known issue:** 482 patients who appear in the claims files are **missing** from this table (818 admissions, 602 follow-ups, 2,063 prescriptions reference them). They have no sex, age, or chronic flags, so DAX chronic measures silently exclude them from both the "with" and "without" sides, and their readmission rate (12.22%) is the highest of any group. See `docs/VALIDATION_REPORT.md`.

| Column | Type | Meaning | Notes / known issues |
|---|---|---|---|
| Patient_ID | Text | Beneficiary ID (`DESYNPUF_ID`) | Key. Unique here; not a complete list of claimants (see above). |
| Sex | Text | Male / Female | Mapped from `BENE_SEX_IDENT_CD` (1/2). No "Unknown" values in the data. |
| Race | Text | White / Black / Other / Hispanic | Mapped from `BENE_RACE_CD` (1/2/3/5). No "Unknown" values. |
| Birth_Year | Whole Number | Year of birth | Complete. Age is derived, not stored. |
| Death_Flag | Whole Number (0/1) | 1 = a death date exists in the 2010 summary | 1,863 patients (1.7%). |
| State_Code | Text | State code | Complete. |
| County_Code | Text | County code | Complete. |
| Chronic_ALZHDMTA | Whole Number (import!) | Alzheimer's flag: 1 = yes, 2 = no | See chronic-flag note below. |
| Chronic_CHF | Whole Number (import!) | Congestive heart failure flag: 1 = yes, 2 = no | |
| Chronic_CHRNKIDN | Whole Number (import!) | Chronic kidney disease flag: 1 = yes, 2 = no | |
| Chronic_CNCR | Whole Number (import!) | Cancer flag: 1 = yes, 2 = no | |
| Chronic_COPD | Whole Number (import!) | COPD flag: 1 = yes, 2 = no | |
| Chronic_DEPRESSN | Whole Number (import!) | Depression flag: 1 = yes, 2 = no | |
| Chronic_DIABETES | Whole Number (import!) | Diabetes flag: 1 = yes, 2 = no | |
| Chronic_ISCHMCHT | Whole Number (import!) | Ischemic heart disease flag: 1 = yes, 2 = no | |
| Chronic_OSTEOPRS | Whole Number (import!) | Osteoporosis flag: 1 = yes, 2 = no | |
| Chronic_RA_OA | Whole Number (import!) | Rheumatoid arthritis / osteoarthritis flag: 1 = yes, 2 = no | |
| Chronic_STRKETIA | Whole Number (import!) | Stroke / TIA flag: 1 = yes, 2 = no | |
| Age_Group_2010 | Text | Under 65 / 65-74 / 75-84 / 85+ (age in 2010) | Derived from `Birth_Year`. NULL for the 818 admissions whose patient is missing from this table (they show as blank in age visuals). |

**Chronic-flag import warning (silent failure mode):** the CSV stores
the flags as **TEXT `"1"` / `"2"`** (confirmed: no `0` and no missing
values in any of the 11 flag columns). The DAX chronic measures filter
`Dim_Patient[Chronic_*] = 1` / `= 2`, which only works if the column
imports as **Whole Number**. If Power BI infers Text, every chronic
measure returns blank with no error. Set the type explicitly in Power
Query on every refresh. Verified readmission splits: Diabetes 10.71%
vs 9.21%; CHF 11.29% vs 8.66%; COPD 11.44% vs 9.59%.

---

## Fact_Admissions — one row per inpatient claim

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv` — 66,773 rows.
- **Grain:** one row per inpatient claim (NOT one row per `Claim_ID` — see below).
- **Synthetic:** yes — CMS DE-SynPUF Sample 1, inpatient claims 2008–2010.
- **Date range:** Admit_Date 2007-11-27 → 2010-12-31; Discharge_Date max 2010-12-31. By Admit_Date year: 2007: 226; 2008: 27,701; 2009: 25,264; 2010: 13,582.

| Column | Type | Meaning | Notes / known issues |
|---|---|---|---|
| Patient_ID | Text | Beneficiary ID | 37,780 distinct admitted patients. 818 rows reference patients missing from `Dim_Patient`. |
| Claim_ID | Text | Claim ID (`CLM_ID`) | **NOT UNIQUE: 68 IDs appear twice (136 rows).** Same patient + same Claim_ID, different provider, dates, payments (e.g. `196011176996883`: 2009-02-07→03-14, provider 36016V, $9,000, dx NULL, DRG 000, LOS 35; and 2009-03-05→03-14, provider 3602GC, $34,000, dx 0389, DRG 864, LOS 9). These look like split/transfer claim segments. Never use `Claim_ID` as a key without deduplicating. `scripts/synpuf_prep_v3.py` (FIX 4) deduplicates it for future refreshes. |
| Provider_Number | Text | Hospital identifier (`PRVDR_NUM`) | 2,675 distinct providers. No hospital name, city, state, or bed count in the data. |
| Admit_Date | Date | Admission date (`CLM_ADMSN_DT`, falls back to `CLM_FROM_DT`) | 226 admissions are Nov–Dec 2007. v3 `Dim_Date` starts 2007-11-01 so they have date rows; v1 `Dim_Date` started 2008-01-01 and they showed as blank. |
| Discharge_Date | Date | Discharge date (`NCH_BENE_DSCHRG_DT`, falls back to `CLM_THRU_DT`) | Max 2010-12-31. The inactive discharge relationship in the model is activated with `USERELATIONSHIP` for discharge-based measures. |
| Claim_Payment | Decimal | Claim payment, USD (`CLM_PMT_AMT`) | Total $639,260,180; mean $9,573.63. **Known issues:** 2,160 rows are exactly $0; 55 are negative (min −$8,000); 679 rows sit exactly at the $57,000 maximum (p99 = max — a point mass at the cap, i.e. payments look top-coded at $57,000). Probably adjustments/denied claims — undocumented. Finance review required; rows are kept, not dropped. |
| Primary_Diagnosis | Text | Primary diagnosis, ICD-9 (`ICD9_DGNS_CD_1`) | **95 NULLs (0.14%) — 99.86% complete.** Top diagnoses by 30-day readmissions: 486 Pneumonia 265; 41401 Coronary atherosclerosis 179; 0389 Septicemia 178; V5789 Rehabilitation care 174; 4280 Heart failure 161. |
| Admitting_Diagnosis | Text | Admitting diagnosis, ICD-9 (`ADMTNG_ICD9_DGNS_CD`) | **599 NULLs (0.90%) — 99.10% complete.** |
| DRG | Text | Diagnosis-related group (`CLM_DRG_CD`) | Complete. |
| LOS_Days | Whole Number | Length of stay (`CLM_UTLZTN_DAY_CNT`) | **Utilization days, NOT calendar days.** Mean 5.61, median 4, p99 32, max 136. Differs from calendar days (Discharge − Admit, mean 5.72) in 3,596 rows (5.4%): LOS > diff in 1,171 rows, LOS < diff in 2,425. **2,266 rows (3.4%) have LOS = 0**, but only 261 of those have a calendar difference of 0 — 2,005 rows claim 0 utilization days for multi-day stays. Label every LOS figure "utilization days". |
| Days_To_Next_Admission | Whole Number | Days from this discharge to the patient's next admission | **37,780 NULLs (56.6%) — structural, not a defect:** the last admission per patient (exactly the distinct-patient count) has no next admission. **1,875 rows (2.8%) are NEGATIVE** — the next stay starts before this discharge (overlapping stays, almost certainly inter-hospital transfers). **290 rows are 0** (readmitted on the discharge day). The readmission flag requires gap ≥ 0, so all 1,875 negative-gap rows count as *not* readmitted, and 0-day gaps count as readmitted — same-day transfers and true readmissions are conflated. |
| Readmitted_30d | Whole Number (0/1) | 1 = next admission 0–30 days after discharge | Naive flag. 6,713 rows = 1 (10.05% naive). v3 reports the censoring-adjusted 10.10% instead. Last admission per patient is always 0 (unobserved future treated as "not readmitted"). |

---

## Fact_FollowUp — one row per discharge with a later outpatient contact

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Fact_FollowUp.csv` — 54,507 rows.
- **Grain:** one row per discharge that has ANY later outpatient visit (81.6% of 66,773 discharges). 30,114 distinct patients; max 14 rows per patient; 12,792 patients have > 1 row.
- **Synthetic:** yes — CMS DE-SynPUF Sample 1, outpatient claims.
- **Known issues (this table is the reason the old follow-up rate was wrong):**
  - **No `Claim_ID`** in the shipped v3 table, so the only join to admissions is (`Patient_ID`, `Discharge_Date`), which is **not unique in either table** (264 duplicate keys in admissions, 236 here; 54,507 rows → 54,271 unique keys). `scripts/synpuf_prep_v3.py` (FIX 1) carries `Claim_ID` into this table for future refreshes.
  - **No 90-day cap was enforced** when this table was built, although the prep comment said "first outpatient contact within 90 days": `Days_To_FollowUp` mean 87.6 days, median 46, max **970** days; 16,157 rows (29.6%) are > 90 days and 2,164 (4.0%) are > 365 days. The corrected prep (FIX 2) enforces the cap.
  - **Grain flaw:** 10,464 of 26,561 unique follow-ups that have a subsequent admission (**39.4%**) occurred **on or after that next admission's date** — the "follow-up" may be a visit during or after a readmission, not post-discharge follow-up. The corrected prep (FIX 3) requires the visit to fall before the next admission. The strict follow-up rate (28.1%) applies this rule.
  - 602 rows reference patients missing from `Dim_Patient`.

| Column | Type | Meaning | Notes / known issues |
|---|---|---|---|
| Patient_ID | Text | Beneficiary ID | |
| Discharge_Date | Date | Discharge the follow-up belongs to | Part of the (non-unique) join key. |
| FollowUp_Date | Date | First later outpatient service date | Always strictly after `Discharge_Date` (0 violations). |
| Days_To_FollowUp | Whole Number | FollowUp_Date − Discharge_Date, days | Mean 87.6, median 46, max 970. Use the **median** in the report, not the mean — the tail to 970 days drags the mean. |
| FollowUp_Within_30d | Whole Number (0/1) | 1 = Days_To_FollowUp ≤ 30 | 20,683 rows = 1. This is the numerator of the OLD (wrong) 37.9% rate. The corrected rate uses eligible discharges as the denominator (see `docs/METHODOLOGY.md`). |

---

## Fact_Prescriptions — one row per prescription drug event (3.6% SAMPLE)

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Fact_Prescriptions.csv` — 200,000 rows.
- **Grain:** one row per sampled prescription drug event.
- **Synthetic:** yes — CMS DE-SynPUF Sample 1, Prescription Drug Events.
- **Sampling — the most important fact about this table:** it is a **random sample of 200,000 rows from 5,552,421 raw PDE rows (3.6%)**. Every drug-cost total from it is a **sample total**, not a population total. Total Drug Cost $12,220,640 (Sample); the implied full-population total is ≈ $339M, which is an **estimate only** (sample total ÷ 0.036). Label every drug-cost figure **"(Sample)"**. By year: 2008: 71,751; 2009: 77,839; 2010: 50,410 (2010 thins out, same coverage artefact as outpatient). Service dates 2008-01-01 → 2010-12-31. 60,937 distinct sampled patients; 3.28 fills per patient (Sample).
- **Known issues:** 19,866 rows (9.9%) have `Total_Drug_Cost` = $0. 2,063 rows (1,013 distinct patients) reference patients missing from `Dim_Patient`. No missing values. Product IDs are NDC-like codes, not drug names — mapping them to names needs the FDA NDC directory and is not part of this build.

| Column | Type | Meaning | Notes |
|---|---|---|---|
| Patient_ID | Text | Beneficiary ID | |
| Service_Date | Date | Prescription service date (`SRVC_DT`) | |
| Product_Service_ID | Text | Product/service ID (NDC-like code) | Mixed-type column in the CSV; import as Text. Not a drug name. |
| Qty_Dispensed | Decimal | Quantity dispensed | Complete. |
| Days_Supply | Whole Number | Days' supply | Complete. |
| Patient_Pay | Decimal | Patient-paid amount, USD (Sample) | Total $2,051,590 (Sample), 16.79% of drug cost. |
| Total_Drug_Cost | Decimal | Total drug cost, USD (Sample) | Total $12,220,640 (Sample). 9.9% of rows are $0. |

---

## Fact_DrugCost_Monthly — one row per month (REDUNDANT summary)

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Fact_DrugCost_Monthly.csv` — 36 rows (2008-01 → 2010-12).
- **Grain:** one row per calendar month.
- **Synthetic:** yes — derived from `Fact_Prescriptions` (the 3.6% sample), so its totals are sample totals too.
- **Known issue — redundant table:** its totals match `Fact_Prescriptions` aggregates to **exactly $0.00** (fills 200,000; Total_Cost $12,220,640; Patient_Pay $2,051,590). In v1/v2 it was an **orphan table with no relationship**, so year/month slicers could not filter it. In v3 it is related via `Dim_Month[Year_Month]` → `Fact_DrugCost_Monthly[Month]`. Prefer aggregating `Fact_Prescriptions` in DAX; keep this table only as a related monthly summary, and never present its figures as independent of the sample.

| Column | Type | Meaning |
|---|---|---|
| Month | Text | Month key, `YYYY-MM` (joins to `Dim_Month[Year_Month]`) |
| Fills | Whole Number | Prescription fills in the month (Sample) |
| Total_Cost | Decimal | Total drug cost in the month, USD (Sample) |
| Patient_Pay | Decimal | Patient-paid amount in the month, USD (Sample) |

---

## Dim_Hospital — one row per provider

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Dim_Hospital.csv` — 2,675 rows, 0 duplicate `Provider_Number`, 0 missing values.
- **Grain:** one row per `Provider_Number`.
- **Synthetic:** yes — provider numbers are the hospital identifiers in the claims files.
- **Known issues:**
  - The table is **derived from the same admissions it describes** (circular): a provider can never be "missing" from it, so the 0-missing referential check is not an independent check.
  - `Admissions` and `Avg_Payment` are **pre-aggregated columns baked into the dimension**. They do **not** respond to slicers/filters (a year slicer leaves them unchanged) and duplicate what DAX measures should compute. v3 replaces them with the measures `Hospital Admissions` and `Hospital Avg Payment` (see `docs/KPI_DOCUMENTATION.md`); the model **drops both columns on load**, so they exist only in the CSV as a cross-check (audit verified them exactly: 0 mismatches on admissions count and average payment for all 2,675 providers).
  - No hospital attributes exist at all — no name, city, state, or bed count.

| Column | Type | Meaning |
|---|---|---|
| Provider_Number | Text | Hospital identifier (key) |
| Admissions | Whole Number | Pre-aggregated admission count for the provider (static — see above) |
| Avg_Payment | Decimal | Pre-aggregated mean claim payment for the provider, USD (static — see above) |

Top 5 hospitals by admissions: 23006G 772; 1000AH 634; 3600NG 537; 1401RR 431; 2600ZT 422.

---

## Dim_Date — one row per calendar day (v3 EXTENDED)

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Dim_Date.csv` — **7,001 rows in v3** (2007-11-01 → 2026-12-31). v1 had 6,940 rows (2008-01-01 → 2026-12-31); the v3 extension adds the 61 days of Nov–Dec 2007 so the 226 late-2007 admissions have date rows.
- **Grain:** one row per date. 0 duplicate dates.
- **Known issue:** 19 years of dates for ~3 years of claims data (2007-11-27 → 2010-12-31). Trimming it to the data range was considered; it is kept long so the pharmacy half (sales Nov 2025 – Oct 2026, snapshot 2026-11-04) also has date rows.

| Column | Type | Meaning |
|---|---|---|
| Date | Date | Calendar date (key) |
| Year | Whole Number | Year |
| Month | Whole Number | Month number (1–12) |
| Month_Name | Text | January … December |
| Quarter | Whole Number | Quarter (1–4) |
| Year_Month | Text | Month key, `YYYY-MM` |

**Do NOT use `Year_Month` as a relationship key:** it is **not unique** in this table (228 distinct values over 6,940 v1 rows — one per month, repeated for every day). The v1/v2 relationship `Dim_Date[Year_Month]` → `Fact_Sales_Monthly[Month]` is invalid in Power BI and is replaced in v3 by `Dim_Month`. `Year_Month` remains as a label/sort column only.

---

## Dim_Month — one row per calendar month (v3 NEW)

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Dim_Month.csv` — 230 rows (2007-11 → 2026-12), emitted by `scripts/synpuf_prep_v3.py` (FIX 8) and delivered by the model builder. Verified present by `scripts/validate_data.py` (65/65 critical checks pass against the shipped v3 data).
- **Grain:** one row per calendar month. This is the proper "one" side for month relationships.
- **Purpose:** replaces the invalid `Dim_Date[Year_Month]` relationship. `Dim_Month[Year_Month]` → `Fact_Sales_Monthly[Month]` and `Dim_Month[Year_Month]` → `Fact_DrugCost_Monthly[Month]`.

| Column | Type | Meaning |
|---|---|---|
| Year_Month | Text | Month key, `YYYY-MM` (key — named `Year_Month` to match the model contract, not `Month_Key`) |
| Year | Whole Number | Year |
| Month | Whole Number | Month number (1–12) |
| Month_Name | Text | January … December |
| Quarter | Whole Number | Quarter (1–4) |

---

## Fact_Inventory — one row per SKU (snapshot 2026-11-04)

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Fact_Inventory.csv` — 106 rows, 0 duplicate `SKU_ID`, 0 missing values.
- **Grain:** one row per SKU at the snapshot date.
- **Synthetic:** yes — independently generated (`scripts/generate_pharmacy_data.py`, seed 42). Drug names are generic names; suppliers are fictional.
- **Snapshot:** all expiry and stock-health figures are anchored to `Snapshot_Date` = **2026-11-04**. The v1/v2 calculated columns used `TODAY()`, so the counts drifted on every refresh (proven: Low Stock 24 → 23 and Expiring Soon 8 → 9 between 2026-11-04 and 2026-11-09). v3 anchors to `Snapshot_Date`.
- **Known issues:** none found in the audit (no negative stock, no zero `Avg_Daily_Sales`, no expired stock as of the snapshot). Two competing reorder logics exist in the model and must not be mixed: `Reorder_Level` = `Avg_Daily_Sales` × 14 (set by the generator), while the DAX `ReorderQty` uses `Avg_Daily_Sales` × 30 − `Current_Stock` and ignores `Reorder_Level`. 29 SKUs sit below their `Reorder_Level`; 14 need reorder under the DAX rule.

| Column | Type | Meaning | Notes |
|---|---|---|---|
| SKU_ID | Text | SKU identifier (`SKU-0001` …) | Key. |
| Medication_ID | Text | Medication identifier (`M0001` …) | Joins to `Dim_Medication`. |
| Medication | Text | Generic drug name | Note: "Vitamin C 1000mg" names **two** SKUs (stock 121 @ 3.1 days and 471 @ 3.6 days) — label reorder lists by SKU_ID, not name alone. |
| Category | Text | Therapeutic category | Top stock-value category: Antidiabetic $930,508.47. |
| Form | Text | Tablets / Capsules / Syrup / Injection / Cream / Ointment / Inhaler / Eye Drops / Sachets | |
| Strength | Text | e.g. `500mg`, `100IU/ml`, `standard` | Part of the SKU identity with name + pack. |
| Pack_Size | Text | e.g. `10s strip`, `100s bottle`, `3ml pen` | |
| Supplier | Text | Fictional supplier name | 8 suppliers; all resolve to `Dim_Supplier`. |
| Unit_Cost | Decimal | Unit cost, sample currency | |
| Unit_Price | Decimal | Unit price, sample currency | |
| Current_Stock | Whole Number | Units on hand at the snapshot | 3 SKUs are 0 (stockouts). |
| Reorder_Level | Whole Number | Generator-set reorder point (= Avg_Daily_Sales × 14) | 29 SKUs are below it. The DAX reorder measure ignores this column. |
| Avg_Daily_Sales | Decimal | Average units sold per day | Never 0 in the data. |
| Expiry_Date | Date | Expiry date of the current stock | 9 SKUs expire within 90 days of the snapshot; first = Clotrimazole 1%, 2026-11-13. One of the 9 (Zinc 50mg) is already a stockout (stock 0, $0 at risk). |
| Snapshot_Date | Date | Inventory snapshot date (2026-11-04 for all rows) | Anchor for all expiry/stock-health calculations. |

Derived columns (calculated in the model, not in the CSV): `DaysOfStock` = Current_Stock / Avg_Daily_Sales; `DaysToExpiry` = Expiry_Date − Snapshot_Date (days); `StockValue` = Current_Stock × Unit_Cost; `StockStatus` (priority order: Stockout → Expiring Soon → Low Stock → Slow Moving → Healthy); `ReorderQty` = MAX(0, Avg_Daily_Sales × 30 − Current_Stock).

---

## Fact_Sales_Monthly — one row per medication × month

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Fact_Sales_Monthly.csv` — 1,272 rows (106 medications × 12 months, Nov 2025 – Oct 2026), 0 duplicate (`Medication_ID`, `Month`) pairs.
- **Grain:** one row per medication × month.
- **Synthetic:** yes — generated (seed 42). Monthly quantities carry seasonality + noise from the generator.
- **Known issues:** none found (no negative/zero quantities, no orphan medications).

| Column | Type | Meaning |
|---|---|---|
| Medication_ID | Text | Medication identifier (joins to `Dim_Medication`) |
| Medication | Text | Generic drug name (denormalised copy — must match `Dim_Medication`; 0 mismatches) |
| Month | Text | Month key, `YYYY-MM` (joins to `Dim_Month[Year_Month]`) |
| Qty_Sold | Whole Number | Units sold in the month |
| Revenue | Decimal | Revenue in the month, sample currency (total $20,030,677.72) |
| Cost | Decimal | Cost in the month, sample currency (total $12,932,980.25) |

---

## Dim_Medication — one row per medication

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Dim_Medication.csv` — 106 rows, 0 duplicate `Medication_ID`.
- **Grain:** one row per medication (name + form + strength + pack size).
- **Synthetic:** yes — generated.

| Column | Type | Meaning |
|---|---|---|
| Medication_ID | Text | Medication identifier (key) |
| Medication | Text | Generic drug name |
| Category | Text | Therapeutic category |
| Form | Text | Dosage form |
| Strength | Text | Strength |
| Pack_Size | Text | Pack size |

## Dim_Supplier — one row per supplier

- **Source file:** `HealthcarePowerBI.SemanticModel/data/Dim_Supplier.csv` — 8 rows (MediCore Distributors, NovaPharm Supply, HealthLine Traders, CureWell Logistics, PrimeMed Distributors, VitalSource Pharma, Apex Drug House, CarePoint Supplies).
- **Grain:** one row per supplier name. **Synthetic:** yes — fictional suppliers.

| Column | Type | Meaning |
|---|---|---|
| Supplier | Text | Supplier name (key) |

---

## _Measures — measure table (no CSV; DAX only)

- **What it is:** a Power BI measure table holding the model's measures (no data rows). It is a modelling container, not a source table, and has no relationships.
- **Contents:** all measures documented in `docs/KPI_DOCUMENTATION.md`, including the corrected follow-up and censoring-adjusted readmission measures, the time-intelligence measures (YoY, YTD), the DQ measures, the Follow-Up Target Value / Gap to Target, and the Reorder Qty (What-If) measure.
- **Naming:** measure names in `docs/KPI_DOCUMENTATION.md` are the canonical names. Drug-cost measures are labelled "(Sample)" in their display names wherever they appear on a page.

---

## Relationships (v3)

| From | To | Cardinality | Direction | Notes |
|---|---|---|---|---|
| Dim_Patient[Patient_ID] | Fact_Admissions[Patient_ID] | 1–* | Single | Filters admissions by patient. 818 admissions have no patient row (they show as blank). |
| Dim_Patient[Patient_ID] | Fact_FollowUp[Patient_ID] | 1–* | Single | 602 follow-ups have no patient row. |
| Dim_Patient[Patient_ID] | Fact_Prescriptions[Patient_ID] | 1–* | Single | 2,063 prescriptions have no patient row. |
| Dim_Hospital[Provider_Number] | Fact_Admissions[Provider_Number] | 1–* | Single | Circular derivation — see Dim_Hospital. |
| Dim_Date[Date] | Fact_Admissions[Admit_Date] | 1–* | Single | **Active** relationship. Time trends by admission date. |
| Dim_Date[Date] | Fact_Admissions[Discharge_Date] | 1–* | Single | **Inactive.** Activated with `USERELATIONSHIP` by discharge-based measures (readmissions, follow-up, Admissions by Discharge Date). v1/v2 documented this but no measure used it; v3 measures do. |
| Dim_Date[Date] | Fact_FollowUp[Discharge_Date] | 1–* | Single | Follow-up timing by discharge date. |
| Dim_Date[Date] | Fact_Prescriptions[Service_Date] | 1–* | Single | Drug-cost trends by service date (Sample). |
| Dim_Medication[Medication_ID] | Fact_Inventory[Medication_ID] | 1–* | Single | Filters SKUs by medication. |
| Dim_Medication[Medication_ID] | Fact_Sales_Monthly[Medication_ID] | 1–* | Single | Filters monthly sales by medication. |
| Dim_Supplier[Supplier] | Fact_Inventory[Supplier] | 1–* | Single | Filters SKUs by supplier. |
| Dim_Month[Year_Month] | Fact_Sales_Monthly[Month] | 1–* | Single | **v3 fix** — replaces the invalid `Dim_Date[Year_Month]` relationship. |
| Dim_Month[Year_Month] | Fact_DrugCost_Monthly[Month] | 1–* | Single | **v3 fix** — the orphan table is now related. |
| Dim_Date[Year_Month] | Dim_Month[Year_Month] | *–1 | Single | **v3 addition** — lets date slicers flow to the monthly tables. |

**Deliberately absent:** no relationship connects the patient half to the pharmacy half at patient level. The two halves share only `Dim_Date` / `Dim_Month`.

---

## What the v3 tables are — and what they are not

- The shipped v3 CSVs are the **audited v1/v2 tables** (md5-verified identical between v1 and v2, except v2 did not copy `data/synpuf_raw/`). They were **not regenerated** from `scripts/synpuf_prep_v3.py`.
- `scripts/synpuf_prep_v3.py` is the corrected prep for **future refreshes**. Regenerating from it changes the tables on purpose: `Fact_FollowUp` gets `Claim_ID` and loses the >90-day and post-readmission rows, `Claim_ID` duplicates are removed (68 rows), `Dim_Date` starts 2007-11-01 (7,001 rows), and `Dim_Month.csv` is emitted. After any regeneration, re-run `scripts/validate_data.py` and update `docs/VALIDATION_REPORT.md` before publishing numbers.
- Raw source files (`data/synpuf_raw/`, 618 MB: Inpatient 66,773 rows, Outpatient 790,790 rows, PDE 5,552,421 rows, Beneficiary Summary 112,754 rows) are **not** loaded into Power BI. They are the download source only.
- **Not in the model, on purpose:** appointment scheduling (claims have no booking dates — the journey starts at first contact, not scheduling); real patients (every SynPUF row is fictional); drug names on PDE rows (PDE carries product service IDs, not names); hospital attributes (no name/city/state/beds in the source).

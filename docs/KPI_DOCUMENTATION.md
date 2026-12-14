# KPI Documentation — Healthcare Power BI v3

Every measure in the v3 model: its DAX formula, denominator, date
range, audit-verified value, and verification status. Verification
statuses: **Verified** = recomputed exactly from the CSVs by the audit
(2026-11-09) and re-checked by `scripts/validate_data.py`;
**Computed** = derived by arithmetic from audit-verified counts (the
arithmetic is shown); **Design** = a parameter or target with no source
value — the value is a choice, stated as such.

Rules that apply to the whole page set:

- Drug-cost measures are labelled **"(Sample)"** in their display
  names — the prescription table is a 3.6% sample (see
  `docs/METHODOLOGY.md` §5.1).
- LOS figures are labelled **"utilization days"**, not calendar days.
- "Avg Cost per Patient" always reads **"per admitted patient"**.
- The follow-up headline is the **corrected 30.9%**, never the old
  37.9%. The naive 37.95% is documented here only so nobody
  re-introduces it.
- Date ranges: patient journey 2007-11-27 → 2010-12-31 (claims
  2008–2010 plus 226 late-2007 admissions); pharmacy sales Nov 2025 –
  Oct 2026; inventory snapshot 2026-11-04.

---

## 1. Patient journey — volume and stay

| Measure | DAX formula | Denominator / date range | Audit-verified value | Status |
|---|---|---|---|---|
| Total Patients | `DISTINCTCOUNT(Fact_Admissions[Patient_ID])` | Distinct admitted patients, 2007-11-27 → 2010-12-31 | **37,780** | Verified |
| Total Admissions | `COUNTROWS(Fact_Admissions)` | All inpatient claims, 2007-11-27 → 2010-12-31 | **66,773** | Verified |
| Avg Length of Stay (Days) | `AVERAGE(Fact_Admissions[LOS_Days])` | All admissions. LOS is **utilization days** | **5.61 days** (calendar-day mean 5.72) | Verified |
| Median Length of Stay (Days) | `MEDIAN(Fact_Admissions[LOS_Days])` | All admissions, utilization days | **4 days** (p99 32, max 136) | Verified |
| Total Claim Payments | `SUM(Fact_Admissions[Claim_Payment])` | All admissions | **$639,260,180** | Verified |
| Avg Claim Payment | `AVERAGE(Fact_Admissions[Claim_Payment])` | All admissions | **$9,573.63** | Verified |
| Avg Cost per Admitted Patient | `DIVIDE([Total Claim Payments], [Total Patients], 0)` | 37,780 distinct admitted patients (excludes the 74,974 `Dim_Patient` members never admitted) | **$16,920.60** | Verified |
| Admissions by Discharge Date | `CALCULATE(COUNTROWS(Fact_Admissions), USERELATIONSHIP(Dim_Date[Date], Fact_Admissions[Discharge_Date]))` | All admissions, counted by discharge date; uses the inactive discharge relationship | **66,773** discharges in total | Verified (total only; the by-year split was not separately audited) |
| Admissions YoY % | `DIVIDE([Total Admissions] - [Total Admissions PY], [Total Admissions PY], 0)` with a prior-year time-intelligence calculation on `Dim_Date` | Year-over-year, by Admit_Date year | **2009: −8.8%** (25,264 vs 27,701); **2010: −46.2%** (13,582 vs 25,264) | Computed — and the 2010 figure is a **coverage artefact** (see METHODOLOGY §5.2). Do not present it as a real decline. No YoY for 2007 (no prior year; 226 admissions). |
| Admissions YTD | `TOTALYTD([Total Admissions], Dim_Date[Date])` | Year to date on Admit_Date | **2008: 27,701; 2009: 25,264; 2010: 13,582** (full-year values at December) | Computed |

Notes: admissions by year — 2008: 27,701 (41.5%); 2009: 25,264
(37.8%); 2010: 13,582 (20.3%); 2007: 226 (0.3%). Monthly admissions
2008: 1,535 / 1,805 / 2,301 / 2,321 / 2,588 / 2,457 / 2,472 / 2,587 /
2,455 / 2,508 / 2,341 / 2,331. Peak month May 2008 (2,588); Dec 2010
lowest at 257.

---

## 2. Readmissions — censoring-adjusted (v3 headline)

| Measure | DAX formula | Denominator / date range | Audit-verified value | Status |
|---|---|---|---|---|
| Readmission Rate 7d (Adjusted) | Readmitted within 7 days (gap in [0,7]) / eligible discharges with `Discharge_Date <= 2010-12-24` | 66,686 eligible discharges | **3.20% (2,133 / 66,686)** | Verified |
| Readmission Rate 14d (Adjusted) | Readmitted within 14 days (gap in [0,14]) / eligible discharges with `Discharge_Date <= 2010-12-17` | 66,625 eligible discharges | **5.62% (3,746 / 66,625)** | Verified |
| Readmission Rate 30d (Adjusted) | Readmitted within 30 days (gap in [0,30]) / eligible discharges with `Discharge_Date <= 2010-12-01` | 66,460 eligible discharges | **10.10% (6,713 / 66,460)** | Verified |
| Readmission Rate 30d (Naive) | `DIVIDE(SUM(Fact_Admissions[Readmitted_30d]), [Total Admissions], 0)` | All 66,773 discharges (stored flag) | **10.05% (6,713 / 66,773)** | Verified — shown for comparison only; the adjusted 10.10% is the headline |
| Eligible Discharges (30d) | `CALCULATE(COUNTROWS(Fact_Admissions), Fact_Admissions[Discharge_Date] <= DATE(2010,12,1))` via the discharge relationship | Discharges with a full 30-day window inside the data | **66,460** (313 Dec-2010 discharges excluded) | Verified |

Definition notes: a discharge counts as readmitted if the next
admission starts 0–*W* days after discharge. **1,875 admissions
(2.8%) have a negative gap** (next stay starts before discharge —
overlapping stays/transfers) and count as *not* readmitted; **290 have
a 0-day gap** and count as readmitted. The last admission per patient
(37,780 rows) has no next admission and counts as not readmitted.
Readmission by age (naive 30d): Under 65: 10.35% (n=10,432); 65–74:
9.00% (n=18,851); 75–84: 10.21% (n=21,362); 85+: 10.81% (n=15,310);
no age group (missing patients): 12.22% (n=818).

---

## 3. Follow-up — corrected (v3 headline)

| Measure | DAX formula | Denominator / date range | Audit-verified value | Status |
|---|---|---|---|---|
| Follow-Up Rate 30d (Corrected) | Eligible discharges with a within-30-day follow-up / eligible discharges (66,460). Join on deduplicated (`Patient_ID`, `Discharge_Date`) keys | Eligible discharges, `Discharge_Date <= 2010-12-01` | **30.9% (20,569 / 66,460)** — exact 30.95% | Verified |
| Follow-Up Rate 30d (Strict) | As corrected, but the visit must fall **before** the patient's next admission | Same denominator, 66,460 | **28.1% (18,673 / 66,460)** | Verified |
| Follow-Up Rate 30d (Naive) | `DIVIDE(SUM(Fact_FollowUp[FollowUp_Within_30d]), COUNTROWS(Fact_FollowUp), 0)` — the old v1/v2 formula | 54,507 (only discharges with ANY later visit) | **37.95% (20,683 / 54,507)** | Verified — **do not ship**. Documented only to explain the correction. |
| Follow-Up Rate 2008-09 | Corrected rate restricted to 2008–2009 discharges (model measure name: `Follow-Up Rate 2008-09`) | 52,843 eligible discharges | **34.5% (18,208 / 52,843)** | Verified |
| Median Days to Follow-Up | `MEDIAN(Fact_FollowUp[Days_To_FollowUp])` | All 54,507 follow-up rows | **46 days** | Verified |
| Avg Days to Follow-Up | `AVERAGE(Fact_FollowUp[Days_To_FollowUp])` | All 54,507 follow-up rows | **87.6 days** (max 970) | Verified — report the median, not the mean; the tail to 970 days drags the mean |
| Follow-Up Target Value | `SELECTEDVALUE('Follow-Up Target'[Follow-Up Target %], 35) / 100` — What-If parameter table `'Follow-Up Target'`, 0–100 in steps of 5 | — | **35% (default)** | Design — user-set target, **not a benchmark**: no basis in the data or any external benchmark is cited. The v2 gauge target was 50% and was arbitrary (audit §8.1); v3 supersedes it with this parameter, whose default is 35%. |
| Follow-Up Gap to Target | `[Follow-Up Target Value] - [Follow-Up Rate 30d (Corrected)]` | — | **4.1 percentage points at the 35% default** (35% − 30.9%) | Computed — moves with the What-If slicer; at the old v2 50% target it would be 19.1 points |

Follow-up by discharge year (corrected, eligible discharges only):
2008: 36.3% (9,983/27,517); 2009: 32.5% (8,225/25,326); 2010: 18.1%
(2,461/13,617) — the 2010 figure is a coverage artefact.
Follow-up timing buckets: 0–7 days 6,204; 8–14 days 5,207; 15–30 days
9,272; 31+ days 33,824.

---

## 4. Chronic-condition readmissions

All six use the naive 30-day flag (`Readmitted_30d`), filtered by the
`Dim_Patient` chronic flag (1 = with, 2 = without). **Import the flags
as Whole Number** — the CSV stores them as text `"1"`/`"2"` and a Text
import makes every one of these measures return blank. The 818
admissions whose patient is missing from `Dim_Patient` are excluded
from *both* sides of each pair.

| Measure | Formula | Audit-verified value | Status |
|---|---|---|---|
| Readmission Rate — Diabetes | `[Readmission Rate 30d (Naive)]` with `Chronic_DIABETES = 1` | **10.71%** (n=35,982) | Verified |
| Readmission Rate — No Diabetes | Same, with `Chronic_DIABETES = 2` | **9.21%** (n=29,973) | Verified |
| Readmission Rate — CHF | `Chronic_CHF = 1` | **11.29%** (n=34,238) | Verified |
| Readmission Rate — No CHF | `Chronic_CHF = 2` | **8.66%** (n=31,717) | Verified |
| Readmission Rate — COPD | `Chronic_COPD = 1` | **11.44%** (n=15,695) | Verified |
| Readmission Rate — No COPD | `Chronic_COPD = 2` | **9.59%** (n=50,260) | Verified |

These are **associations, not causal effects**. Nothing here controls
for age, severity, or comorbidity.

---

## 5. Medication cost — all figures are a 3.6% SAMPLE

`Fact_Prescriptions` is a random sample of 200,000 rows from 5,552,421
raw PDE rows. Implied population total ≈ $339M is an **estimate only**.

| Measure | DAX formula | Denominator / date range | Audit-verified value | Status |
|---|---|---|---|---|
| Total Drug Cost (Sample) | `SUM(Fact_Prescriptions[Total_Drug_Cost])` | 200,000 sampled fills, 2008–2010 | **$12,220,640** | Verified |
| Total Patient Pay (Sample) | `SUM(Fact_Prescriptions[Patient_Pay])` | Same | **$2,051,590** | Verified |
| Plan Paid (Sample) | `[Total Drug Cost (Sample)] - [Total Patient Pay (Sample)]` | Same | **$10,169,050 (83.2%)** | Verified |
| Patient Pay Share (Sample) | `DIVIDE([Total Patient Pay (Sample)], [Total Drug Cost (Sample)], 0)` | Same | **16.79%** (monthly range 15.9–18.2%) | Verified |
| Avg Drug Cost per Patient (Sample) | `DIVIDE([Total Drug Cost (Sample)], DISTINCTCOUNT(Fact_Prescriptions[Patient_ID]), 0)` | 60,937 distinct sampled patients | **$200.55** | Verified |
| Avg Fills per Patient (Sample) | `DIVIDE(COUNTROWS(Fact_Prescriptions), DISTINCTCOUNT(Fact_Prescriptions[Patient_ID]), 0)` | Same | **3.28** | Verified |

By age (Sample): Under 65 $226.85; 65–74 $187.37; 75–84 $196.76; 85+
$212.42 per patient. 19,866 sampled rows (9.9%) have Total_Drug_Cost
= $0. Monthly drug cost 2008: $191,530 / $296,930 / $352,940 /
$382,220 / $393,700 / $379,030 / $390,380 / $411,940 / $380,970 /
$397,470 / $391,710 / $416,000. Monthly patient pay 2008: $30,480 /
$49,010 / $59,350 / $64,930 / $63,860 / $60,960 / $67,260 / $70,360 /
$62,240 / $70,370 / $65,020 / $71,030.

---

## 6. Pharmacy inventory and sales

Snapshot 2026-11-04 for every stock-health figure. Sales cover Nov
2025 – Oct 2026 (12 months).

| Measure | DAX formula | Audit-verified value | Status |
|---|---|---|---|
| Total SKUs | `COUNTROWS(Fact_Inventory)` | **106** | Verified |
| SKUs In Stock | `CALCULATE(COUNTROWS(Fact_Inventory), Fact_Inventory[Current_Stock] > 0)` | **103** | Verified |
| In-Stock Rate | `DIVIDE([SKUs In Stock], [Total SKUs], 0)` | **97.17% (103/106)** | Verified |
| Inventory Value | `SUMX(Fact_Inventory, Fact_Inventory[StockValue])` where `StockValue = Current_Stock * Unit_Cost` | **$1,813,120.25** | Verified |
| Total Revenue (Pharmacy) | `SUM(Fact_Sales_Monthly[Revenue])` | **$20,030,677.72** | Verified |
| Total Cost (Pharmacy) | `SUM(Fact_Sales_Monthly[Cost])` | **$12,932,980.25** | Verified |
| Gross Margin % | `DIVIDE([Total Revenue (Pharmacy)] - [Total Cost (Pharmacy)], [Total Revenue (Pharmacy)], 0)` | **35.43%** | Verified |
| Stock Turns | `DIVIDE([Annual COGS], [Inventory Value], 0)` where Annual COGS = `SUM(Fact_Sales_Monthly[Cost])` | **7.13** | Verified — **proxy**: 12-month COGS over a single snapshot inventory value; a true average needs multiple snapshots |
| Expiring Value (90d) | `SUMX(FILTER(Fact_Inventory, Fact_Inventory[DaysToExpiry] <= 90), Fact_Inventory[StockValue])`, `DaysToExpiry` anchored to `Snapshot_Date` | **$89,036.77** | Verified |
| SKUs Expiring (90d) | `CALCULATE(COUNTROWS(Fact_Inventory), Fact_Inventory[DaysToExpiry] <= 90)` | **9** (one is the Zinc 50mg stockout, $0 at risk; first to expire: Clotrimazole 1%, 2026-11-13) | Verified |
| SKUs Needing Reorder | `CALCULATE(COUNTROWS(Fact_Inventory), Fact_Inventory[DaysOfStock] < 7, Fact_Inventory[Current_Stock] > 0)` | **14** | Verified — v2 said 4; 4 is the top-4 by urgency, not the measure result |
| SKUs Below Reorder Level | `CALCULATE(COUNTROWS(Fact_Inventory), Fact_Inventory[Current_Stock] < Fact_Inventory[Reorder_Level])` | **29** | Verified |
| Reorder Value | `SUMX(Fact_Inventory, Fact_Inventory[ReorderQty] * Fact_Inventory[Unit_Cost])` | **$223,887.99** at 30 days of cover | Computed by `scripts/validate_data.py` (check `inv_reorder_value`) from the CSVs — not an audit figure. Changes with the What-If cover parameter. |
| Hospital Admissions | `COUNTROWS(Fact_Admissions)` grouped by `Dim_Hospital[Provider_Number]` (measure — replaces the static `Dim_Hospital[Admissions]` column) | Top hospital **23006G: 772**; next 1000AH 634, 3600NG 537, 1401RR 431, 2600ZT 422 | Verified (audit: Dim_Hospital aggregates match exactly, 0 mismatches) |
| Hospital Avg Payment | `AVERAGE(Fact_Admissions[Claim_Payment])` grouped by provider (measure — replaces the static `Dim_Hospital[Avg_Payment]` column) | Overall **$9,573.63**; per-provider values vary | Verified (same audit check) |

Stock health (snapshot 2026-11-04; priority Stockout → Expiring Soon
→ Low Stock → Slow Moving → Healthy): Healthy 62, Low Stock 24,
Expiring Soon 8, Slow Moving 9, Stockout 3. Top-4 by urgency
(DaysOfStock, stock > 0): Enalapril 10mg (312 units, 2.8 days),
Paracetamol 500mg (422, 2.8d), Albendazole 400mg (105, 2.9d),
Vitamin C 1000mg (121, 3.1d). Note "Vitamin C 1000mg" names two SKUs
(the other holds 471 units @ 3.6 days) — label reorder lists by SKU_ID.
Top stock-value category: Antidiabetic $930,508.47.

### Calculated columns on Fact_Inventory (not measures)

| Column | Formula | Notes |
|---|---|---|
| DaysOfStock | `DIVIDE(Fact_Inventory[Current_Stock], Fact_Inventory[Avg_Daily_Sales], 9999)` | Days of stock on hand |
| DaysToExpiry | `DATEDIFF(Fact_Inventory[Snapshot_Date], Fact_Inventory[Expiry_Date], DAY)` | **Anchored to Snapshot_Date, not TODAY()** — the v1/v2 `TODAY()` version drifted on every refresh |
| StockValue | `Fact_Inventory[Current_Stock] * Fact_Inventory[Unit_Cost]` | |
| StockStatus | `SWITCH(TRUE(), Current_Stock = 0, "Stockout", DaysToExpiry <= 90, "Expiring Soon", DaysOfStock < 14, "Low Stock", DaysOfStock > 90, "Slow Moving", "Healthy")` | Priority order matters |
| ReorderQty | `MAX(0, Fact_Inventory[Avg_Daily_Sales] * 30 - Fact_Inventory[Current_Stock])` | 30 days of cover; ignores `Reorder_Level` (see §7) |

---

## 7. What-If — Reorder Qty

| Measure | DAX formula | Value at default | Status |
|---|---|---|---|
| Reorder Qty (What-If) | `MAX(0, Fact_Inventory[Avg_Daily_Sales] * [Days of Cover (What-If)] - Fact_Inventory[Current_Stock])` where `[Days of Cover (What-If)]` is a What-If parameter, default **30 days** (range 7–90 days suggested) | At the 30-day default, Reorder Value = **$223,887.99** | Design (parameter) + Computed (value at default) |

The What-If parameter varies the cover days in the DAX reorder rule
only. It does **not** change `Reorder_Level` (the generator-set
`Avg_Daily_Sales × 14` rule) or the "SKUs Below Reorder Level" count
(29) — those are a different rule, shown separately and labelled as
such. The parameter exists so a pharmacy operator can ask "what if we
cover 14 / 45 / 60 days instead of 30?" and see Reorder Value move.
It is not a forecast and not an order recommendation on its own.

---

## 8. Data-quality measures (DQ page)

Two groups. **(a) Measures in the model** — these exist in the
semantic model under exactly the names below, so the Data Quality
page can show live counts instead of hard-coded text. **(b) DQ checks
documented here** — counts the validator and SQL reproduce, kept in
the documentation and in `docs/VALIDATION_REPORT.md` rather than as
model measures.

### (a) DQ measures in the model

| Measure (model name) | Definition | Audit-verified value | Status |
|---|---|---|---|
| Duplicate Claim IDs | Extra rows beyond the first per `Claim_ID` in Fact_Admissions | **68** | Verified |
| Duplicate Admit Pairs | Extra rows beyond the first per (`Patient_ID`, `Admit_Date`) in Fact_Admissions | **160** | Verified |
| Missing Primary Diagnosis | Rows with NULL `Primary_Diagnosis` | **95** (99.86% complete) | Verified |
| Missing Admitting Diagnosis | Rows with NULL `Admitting_Diagnosis` | **599** (99.10% complete) | Verified |
| Zero Claim Payments | Rows with `Claim_Payment = 0` | **2,160** | Verified |
| Negative Claim Payments | Rows with `Claim_Payment < 0` | **55** (min −$8,000) | Verified |
| Top-Coded Payments ($57,000) | Rows with `Claim_Payment = 57000` | **679** | Verified |
| Admissions Missing from Dim_Patient | Admissions whose `Patient_ID` is not in `Dim_Patient` | **818 rows / 482 patients** | Verified |
| Prescriptions Missing Patient | Prescriptions whose `Patient_ID` is not in `Dim_Patient` | **2,063 rows / 1,013 patients** | Verified |
| Orphaned 2007 Admissions | Admissions with `Admit_Date` before the first `Dim_Date` row | **0** (expected — was 226 before the v3 `Dim_Date` extension to 2007-11-01; if this reads 226, the v1 date table is loaded) | Verified |

### (b) DQ checks documented here (validator / SQL only)

| Check | Definition | Audit-verified value | Status |
|---|---|---|---|
| Duplicate discharge keys | Extra rows beyond the first per (`Patient_ID`, `Discharge_Date`) in Fact_Admissions | **264** | Verified |
| Duplicate follow-up keys | Extra rows beyond the first per (`Patient_ID`, `Discharge_Date`) in Fact_FollowUp | **236** | Verified |
| Follow-ups missing patient | Follow-ups whose `Patient_ID` is not in `Dim_Patient` | **602 rows** | Verified |
| LOS mismatch | Rows where `LOS_Days !=` calendar days | **3,596** (5.4%) | Verified |
| LOS zero | Rows with `LOS_Days = 0` | **2,266** (3.4%) | Verified |
| Negative readmission gaps | Rows with `Days_To_Next_Admission < 0` | **1,875** (2.8%) | Verified |
| Follow-ups after readmission | Unique follow-ups with a subsequent admission that occurred on/after that admission | **10,464 (39.4% of 26,561)** | Verified (audit, unique keys). Note: `scripts/validate_data.py` counts **10,986 rows** for the same idea — the difference is duplicate (`Patient_ID`, `Discharge_Date`) keys; the DQ figure uses the audit's unique-key count. |
| Follow-ups over 90 days | Rows with `Days_To_FollowUp > 90` | **16,157** (29.6%) | Verified |
| Completeness % (per table) | `1 - (missing cells / total cells)` per table | Fact_Admissions 95.20% of cells complete (missing = 95 + 599 + 37,780 structural NULLs); every other table **100%** | Verified — see `docs/VALIDATION_REPORT.md` for the per-table table |

## 9. Measures deliberately NOT in v3

- **No forecast measure.** The 2010 coverage break invalidates trend
  extrapolation (see `docs/METHODOLOGY.md` §8).
- **No "Total Patients" including never-admitted members.** The
  measure counts distinct *admitted* patients (37,780). Counting all
  112,754 `Dim_Patient` members would answer a different question
  ("who is in the beneficiary file?"), not "who was treated".
- **No drug-cost measure without the "(Sample)" label.** Any new
  drug-cost measure must carry the label.
- **No `Follow-Up Rate (30d)` under its old definition.** The old
  formula is documented in §3 only as the naive variant, so it is not
  rebuilt by accident.

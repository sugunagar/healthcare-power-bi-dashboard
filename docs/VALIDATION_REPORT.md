# Validation Report — Healthcare Power BI v3

How the data was checked, what failed, and what to do about it. All
counts come from the audit of the v1/v2 tables
(`~/workspace/powerbi-healthcare-v2/audit/AUDIT_REPORT.md`, 2026-11-09)
or from the validator run described in §1. No number here is invented.

## 1. How validation was run

| Item | Detail |
|---|---|
| Validator | `scripts/validate_data.py` (Python/pandas, run with `~/workspace/healthcare-disease-analysis/.venv/bin/python`, pandas 3.1.0) |
| SQL checks | `scripts/validation_queries.sql` (DuckDB; tested 2026-11-09, 51/51 statements, all counts matching the audit) |
| Data validated | The shipped v3 tables in `HealthcarePowerBI.SemanticModel/data/` (flat layout, all 12 CSVs). The validator was first run against the audited v1 tables at `~/workspace/powerbi-healthcare/data/` (the v3 folder was not populated yet that morning) and **re-run the same day against the shipped v3 data** once the model builder delivered it — see §2. Both runs are recorded in `docs/validation_results.json` / `docs/validation_results.csv` (the files hold the latest run). |
| Audit reference | Audit report 2026-11-09, sections 3–6. Every check compares its actual count with the audit's known count. |
| Result, 2026-11-09 runs | **v1 run: 64/64 critical checks passed; 0 failed. v3 shipped-data run: 65/65 critical checks passed; 0 failed. Exit code 0 both times.** The 65th check is `Dim_Month` (230 rows), which only exists in the v3 data. One INFO check differed from the audit in the v1 run only (see §2). |

**What "critical" means.** A check is critical if a mismatch means
the data changed: row counts, duplicates, referential integrity,
financial reconciliation, and the recomputed corrected follow-up /
adjusted readmission rates. A critical check fails only when its
actual count differs from the audit's known count or a reconciliation
difference is not $0.00. INFO checks (missing values, outliers,
inventory anomalies, sampling and coverage notes) report their actual
counts and never change the exit code — they describe known
characteristics of this data, not regressions.

**Machine-readable results:** `docs/validation_results.json` and
`docs/validation_results.csv` (written by the validator run).

## 2. Counts that differ from the audit — and why

Only two checks in the 2026-11-09 **v1** run differ from the audit's numbers,
and both are explained, not regressions. (In the v3 shipped-data run
neither differs: `Dim_Date` starts 2007-11-01 and `Dim_Month` is
present.)

| Check | Audit | This run | Explanation |
|---|---|---|---|
| `dim_date_starts_2007` (INFO) | v3 Dim_Date starts 2007-11-01 | 2008-01-01 (v1 run) / 2007-11-01 (v3 run) | **Expected in the v1 run.** That run validated the v1 tables, whose `Dim_Date` starts 2008-01-01. The v3 extended `Dim_Date` (2007-11-01 → 2026-12-31, 7,001 rows) is delivered by the model builder and the check **passes** in the v3 run. |
| `fu_after_readmission` (INFO) | 10,464 unique follow-ups (39.4% of 26,561) | 10,986 rows | **Different unit, same finding.** The audit counts *unique* follow-ups; the validator counts *rows* after merging on the non-unique (`Patient_ID`, `Discharge_Date`) key, so duplicate keys inflate it. The DQ measure in `docs/KPI_DOCUMENTATION.md` uses the audit's unique-key count (10,464). |
| Follow-up rate by year (audit §4, not a validator check) | Year numerators 9,983 / 8,225 / 2,461 (rates 36.3% / 32.5% / 18.1%) | Recomputed both ways: rows/rows 36.3% / 32.5% / 18.1%; deduplicated keys 36.3% / 32.5% / 18.1% (9,918 / 8,198 / 2,453 over 27,352 / 25,255 / 13,590) | **Numerator-unit difference only, not a rate error.** The audit's year numerators sum to 20,669 — 100 more than the headline corrected numerator (20,569) — because the year numerators count follow-up *rows* while the headline counts deduplicated keys. The published year *rates* reproduce exactly under both consistent methods. The headline 30.9% reproduces exactly and is unaffected. See `docs/METHODOLOGY.md` §2.5. |
| Expiring stockout SKU (audit §8.9) | "Zinc 4mg" | Zinc **50mg** (SKU-0082, stock 0, expires 2027-01-19) | **Audit wording error.** The CSVs contain no "Zinc 4mg" SKU — the generator defines Zinc at 50mg only, and the stockout SKU expiring within 90 days is Zinc 50mg. The docs, the report textbox, and the model description use the CSV value (Zinc 50mg). Count (9 SKUs) and value ($89,036.77) are unaffected. |

Every other count in the run — all 64 critical checks and all
remaining INFO checks — reproduced the audit exactly, including the
corrected follow-up numerator (20,569), the adjusted readmission rates
(3.20% / 5.62% / 10.10%), the claim total ($639,260,180), the drug-cost
sample totals, and the inventory figures.

## 3. Data-quality KPIs (headline)

| DQ KPI | Value | Source |
|---|---|---|
| Tables with zero missing values | 10 of 11 | Only `Fact_Admissions` has any NULLs |
| Duplicate `Claim_ID`s | 68 IDs (136 rows) | §4 |
| Referential-integrity failures (admissions) | 818 rows / 482 patients | §5 |
| Financial reconciliation differences | $0.00 on every check | §6 |
| Corrected follow-up rate | 30.9% (was 37.9%) | §7 |
| Censoring-adjusted 30d readmission | 10.10% (naive 10.05%) | §7 |
| SKUs Needing Reorder | 14 (was reported as 4) | §8 |
| Rows fully complete in `Fact_Admissions` | 42.95% | §3 (driven by structural NULLs, not defects) |

## 4. Completeness — per table

Completeness = share of cells with a value. Computed from the CSVs by
the validator run (see `docs/validation_results.json`,
`completeness`).

| Table | Rows | Columns | Cells missing | % cells complete | % rows fully complete | Columns with missing values |
|---|---|---|---|---|---|---|
| Dim_Patient | 112,754 | 19 | 0 | 100.00% | 100.00% | — |
| Fact_Admissions | 66,773 | 12 | 38,474 | 95.20% | 42.95% | Primary_Diagnosis 95 (99.86% complete); Admitting_Diagnosis 599 (99.10% complete); Days_To_Next_Admission 37,780 (43.42% complete — **structural**, see below) |
| Dim_Hospital | 2,675 | 3 | 0 | 100.00% | 100.00% | — |
| Fact_FollowUp | 54,507 | 5 | 0 | 100.00% | 100.00% | — |
| Fact_Prescriptions | 200,000 | 7 | 0 | 100.00% | 100.00% | — |
| Fact_DrugCost_Monthly | 36 | 4 | 0 | 100.00% | 100.00% | — |
| Dim_Date (v1) | 6,940 | 6 | 0 | 100.00% | 100.00% | — |
| Fact_Inventory | 106 | 15 | 0 | 100.00% | 100.00% | — |
| Fact_Sales_Monthly | 1,272 | 6 | 0 | 100.00% | 100.00% | — |
| Dim_Medication | 106 | 6 | 0 | 100.00% | 100.00% | — |
| Dim_Supplier | 8 | 1 | 0 | 100.00% | 100.00% | — |

**Reading the Fact_Admissions numbers correctly.** The 42.95%
"rows fully complete" looks bad and is not: 37,780 of the 38,474
missing cells are `Days_To_Next_Admission` NULLs, which are
**structural** — the last admission per patient has no next admission
by definition. Excluding that column, the table is 99.87% complete
(694 missing cells out of 534,184). The two genuine gaps are the
diagnoses: Primary_Diagnosis 99.86% complete, Admitting_Diagnosis
99.10% complete. No "Unknown" placeholder strings exist anywhere —
the 95 / 599 are genuine NULLs.

## 5. Failed validation counts — full finding list

"Failed" here means "the check found a data-quality issue", not "the
validator errored". The validator itself passed 64/64 critical checks
— these are the known issues it confirmed.

### 5.1 Duplicates

| Check | Count | What it means |
|---|---|---|
| Duplicate `Claim_ID` in Fact_Admissions | **68 IDs (136 rows)** | Distinct `Claim_ID`s = 66,705 vs 66,773 rows. Same patient + same `Claim_ID`, different provider, dates, payments — split/transfer claim segments. Grain is *not* "one row per Claim_ID". Example: `196011176996883` (2009-02-07→03-14, provider 36016V, $9,000, dx NULL, DRG 000, LOS 35; and 2009-03-05→03-14, provider 3602GC, $34,000, dx 0389, DRG 864, LOS 9). |
| Duplicate (`Patient_ID`, `Admit_Date`) | **160 pairs (320 rows)** | Same patient admitted twice on the same date (overlapping/transfer stays). |
| Duplicate (`Patient_ID`, `Discharge_Date`) in Fact_Admissions | **264 extra rows** (263 duplicate keys; one key appears 3 times) | Breaks the only available follow-up join key. |
| Duplicate (`Patient_ID`, `Discharge_Date`) in Fact_FollowUp | **236 extra rows** | 54,507 rows → 54,271 unique keys. The table is not unique on its stated grain. |
| Duplicate `Patient_ID` in Dim_Patient | 0 | Pass. |
| Duplicate `Provider_Number` in Dim_Hospital | 0 | Pass. |
| Duplicate `SKU_ID` / (`Medication`, `Strength`, `Pack_Size`) in Fact_Inventory | 0 / 0 | Pass. |
| Duplicate (`Medication_ID`, `Month`) in Fact_Sales_Monthly | 0 | Pass. |
| Duplicate `Medication_ID` in Dim_Medication | 0 | Pass. |
| Duplicate `Date` in Dim_Date | 0 | Pass. |

### 5.2 Missing values

| Check | Count | What it means |
|---|---|---|
| NULL Primary_Diagnosis | **95 rows (0.14%)** | Genuine NULLs. |
| NULL Admitting_Diagnosis | **599 rows (0.90%)** | Genuine NULLs. |
| NULL Days_To_Next_Admission | **37,780 (56.6%)** | Structural (last admission per patient). DAX treats them as "not readmitted". |
| NULLs in every other table/column | 0 | Pass. No empty strings anywhere. |

### 5.3 Invalid / inconsistent dates and values

| Check | Count | What it means |
|---|---|---|
| Discharge_Date < Admit_Date | 0 | Pass. |
| LOS_Days negative | 0 | Pass. |
| LOS_Days = 0 | **2,266 (3.4%)** | Only 261 have a calendar difference of 0 — 2,005 rows claim 0 utilization days for multi-day stays. |
| LOS_Days ≠ calendar days | **3,596 (5.4%)** | LOS is utilization days (`CLM_UTLZTN_DAY_CNT`), not calendar days. Mean 5.61 vs 5.72. |
| Claim_Payment ≤ $0 | **2,215 (3.3%)** | 2,160 exactly $0; 55 negative; min −$8,000 (1 row). Probably adjustments/denied claims — undocumented. |
| Claim_Payment = $57,000 (max) | **679 (1.0%)** | p99 = max — point mass at the cap; payments look top-coded at $57,000. p50 $7,000, p90 $19,000, p95 $29,000. |
| Admit_Date outside v1 Dim_Date range | **226** | Min Admit_Date 2007-11-27. These 226 are systematically different (avg payment $12,473 vs $9,574; avg LOS 11.9 vs 5.6). Fixed in v3 by extending `Dim_Date` to 2007-11-01. |
| FollowUp_Date ≤ Discharge_Date | 0 | Pass. |
| Days_To_FollowUp > 90 days | **16,157 (29.6%)** | Max 970 days. The v1 prep comment said "within 90 days" but the code enforced no cap. |

### 5.4 Referential integrity

| Check | Count | What it means |
|---|---|---|
| Admissions with Patient_ID not in Dim_Patient | **818 rows / 482 patients** | Patients in the claims files but absent from the 2010 Beneficiary Summary. Readmission rate 12.22% — highest of any group. DAX chronic measures silently exclude them from both sides. |
| Follow-ups with Patient_ID not in Dim_Patient | **602 rows** | Same cause. |
| Prescriptions with Patient_ID not in Dim_Patient | **2,063 rows / 1,013 patients** | Same cause. |
| Admissions with Provider_Number not in Dim_Hospital | 0 | Not an independent check — `Dim_Hospital` is derived from the same admissions (circular). |
| Sales/inventory rows with Medication_ID not in Dim_Medication | 0 | Pass. |
| Inventory suppliers not in Dim_Supplier | 0 | Pass. |
| Medication-name mismatches (Dim_Medication vs Fact_Inventory / Fact_Sales_Monthly) | 0 / 0 | Pass. |
| Follow-up keys with no matching admission | 0 | Pass — every follow-up maps to a discharge. |

### 5.5 Reconciliation and coverage

| Check | Result |
|---|---|
| Total claim payments | $639,260,180 — exact match. Avg $9,573.63. Avg per admitted patient $16,920.60. |
| Fact_DrugCost_Monthly vs Fact_Prescriptions | Fills 200,000; Total_Cost $12,220,640; Patient_Pay $2,051,590 — differences exactly **$0.00** (redundant table). |
| Inventory value | $1,813,120.25 — exact match. |
| Pharmacy revenue / cost | $20,030,677.72 / $12,932,980.25 — exact match. Gross margin 35.43%. |
| PDE sampling | 200,000 / 5,552,421 = **3.6%**. Implied population drug cost ≈ $339M (estimate only). |
| 2010 coverage | Outpatient claims 282,896 (2008) → 322,358 (2009) → **173,971 (2010)**; monthly 2010 falls Jan 22,594 → Dec 6,812. Dec 2010 admissions 257. Rx 2010: 50,410 vs 77,839 in 2009. |
| Pharmacy anomalies | **None found.** No negative stock; no zero `Avg_Daily_Sales`; no expired stock as of snapshot 2026-11-04; no sales rows without a matching medication; no supplier mismatches; no negative/zero quantities sold. |

### 5.6 Readmission-definition issues

| Check | Count |
|---|---|
| Negative `Days_To_Next_Admission` (overlapping stays/transfers) | **1,875 (2.8%)** — counted as *not* readmitted |
| Zero-day gaps (readmitted on discharge day) | **290** — counted as readmitted; same-day transfers and true readmissions conflated |
| Follow-ups on/after the next admission (grain flaw) | **10,464 unique (39.4% of 26,561)** |

## 6. Actionable findings (in priority order)

1. **Follow-up rate was wrong and is now fixed** — 37.9% → **30.9%
   corrected** (28.1% strict). The old DAX denominator counted only
   discharges with a later visit. The v3 measure uses eligible
   discharges (66,460). Action: none in the data; the fix is in the
   DAX and in `docs/METHODOLOGY.md`. Do not re-introduce the old
   formula.
2. **Fix the follow-up prep on the next refresh** — regenerate from
   `scripts/synpuf_prep_v3.py` (Claim_ID on follow-ups, 90-day cap
   enforced, visit-before-readmission rule). Success criteria: DQ
   Follow-Ups Over 90 Days = 0, DQ Follow-Ups After Readmission = 0.
   Then re-run the validator and update this report — the follow-up
   row count will fall below 54,507 by design.
3. **Reorder count was wrong and is now fixed** — **14, not 4**. The
   "4" is the top-4 by urgency. Action: none in the data; the fix is
   in the documentation and the DAX comment.
4. **Finance review for the $57,000 cap and the $0/negative
   payments** — 679 rows at the cap, 2,215 rows at $0 or below. The
   recorded $639,260,180 total may understate true cost. Action: ask
   the claims source in writing whether $57,000 is a source-system cap
   and what $0/negative payments represent. Do not drop the rows.
5. **Investigate the 482 missing patients** — their 12.22%
   readmission rate is the highest of any group, and they are invisible
   to every demographic split. Action: check the 2008/2009 Beneficiary
   Summary files for them on the next refresh.
6. **Anchor expiry to `Snapshot_Date`, never `TODAY()`** — the v1/v2
   columns drifted on refresh (Low Stock 24 → 23 in five days). The v3
   calculated columns use `Snapshot_Date` (2026-11-04). Action: none
   in the data; verify the DAX after the model is built.
7. **Do not act on 2010 trends** — the coverage collapse (outpatient
   322,358 → 173,971; follow-up coverage 96.0% → 45.4%) makes 2010
   incomparable. Action: editorial — label every 2010 visual.
8. **Re-run this validation whenever the CSVs move.** It was already
   re-run against the shipped v3 data on 2026-11-09: `Dim_Date` rows
   6,940 → 7,001, `dim_date_starts_2007` PASS, `Dim_Month` present
   (230 rows) — 65/65 critical checks passed, and **no other count
   moved**, which confirms the shipped v3 CSVs are the audited tables
   plus the v3 date extension. If a future run moves any other count,
   the copy is not the audited tables and this report must be updated
   before publication.

## 7. What was verified exactly (audit §3 — all reproduced)

Row counts for all 11 tables; distinct admitted patients 37,780; avg
LOS 5.6129 utilization days; total claim payments $639,260,180; avg
claim $9,573.63; avg cost per admitted patient $16,920.60; admissions
by year (27,701 / 25,264 / 13,582 / 226) and by month 2008; avg claim
by month 2008; top diagnoses by readmissions (Pneumonia 265, Coronary
atherosclerosis 179, Septicemia 178, Rehabilitation care 174, Heart
failure 161); top hospitals (23006G 772, 1000AH 634, 3600NG 537,
1401RR 431, 2600ZT 422); inventory value $1,813,120.25; stock health
62/24/8/9/3 as of snapshot 2026-11-04; total drug cost (Sample)
$12,220,640; patient pay (Sample) $2,051,590 (16.79%); avg drug cost
per patient (Sample) $200.55; fills per patient (Sample) 3.28; chronic
readmission splits (Diabetes 10.71% vs 9.21%, CHF 11.29% vs 8.66%,
COPD 11.44% vs 9.59%); follow-up timing buckets (6,204 / 5,207 /
9,272 / 33,824); SKUs expiring ≤ 90d 9; top stock-value category
Antidiabetic $930,508.47; stock turns 7.13; in-stock rate 97.17%
(103/106); drug cost per patient by age (Under 65 $226.85, 65–74
$187.37, 75–84 $196.76, 85+ $212.42); monthly drug cost and patient
pay 2008; Dec 2010 admissions 257; the journey funnel counts (20,683
within-30-day follow-up rows; 60,937 distinct sampled Rx patients).

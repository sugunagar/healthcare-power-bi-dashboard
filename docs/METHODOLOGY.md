# Methodology — Healthcare Power BI v3

How every headline number in this project is calculated, what it
assumes, and where it breaks. All figures come from the audit of the
v1/v2 tables (`~/workspace/powerbi-healthcare-v2/audit/AUDIT_REPORT.md`,
2026-11-09) or from `scripts/validate_data.py` runs against those
tables. No number here is invented.

## 1. Data sources and what they are

| Half | Source | Nature |
|---|---|---|
| Patient journey | CMS DE-SynPUF Sample 1 (2008–2010 Inpatient Claims, Outpatient Claims, Prescription Drug Events, 2010 Beneficiary Summary) | **Synthetic** Medicare beneficiaries. Fictional people, not real patients. |
| Pharmacy | `scripts/generate_pharmacy_data.py` (seed 42, snapshot 2026-11-04) | **Independently generated** synthetic store data. Fictional drugs, suppliers, and sales. |

The two halves are **not joined at patient level** and must never be:
the pharmacy data is store data, not these patients' prescriptions.
They share only the date/month dimensions. Claims data has no
appointment bookings, so the "patient journey" starts at first contact
(first claim), not at scheduling — no visual may be labelled
"scheduled appointments".

## 2. Denominators — the rule that fixes the follow-up rate

Every rate in this project states its denominator explicitly. The v1/v2
follow-up rate was wrong **only** because of its denominator, so this
section is the most important one in the document.

### 2.1 The bug (v1/v2)

```
Follow-Up Rate (30d) = DIVIDE(SUM(Fact_FollowUp[FollowUp_Within_30d]),
                              COUNTROWS(Fact_FollowUp), 0)
```

`Fact_FollowUp` contains **only discharges that have a later outpatient
visit** (54,507 rows for 66,773 discharges). The published 37.9% =
20,683 / 54,507 = 37.95% answers "of the discharges we ever saw again,
what share came back within 30 days?" — not "what share of discharges
got a 30-day follow-up?".

### 2.2 The corrected 30-day follow-up rate — 30.9%

- **Observation horizon:** max `Discharge_Date` in the data = **2010-12-31**.
- **Cut-off:** a discharge needs a full 30-day window inside the data,
  so eligible discharges are those with `Discharge_Date <= 2010-12-31
  minus 30 days = 2010-12-01`.
- **Eligible discharges (denominator): 66,460.** 313 discharges in
  December 2010 are excluded because their 30-day window runs past the
  end of the data.
- **Numerator: 20,569.** Eligible discharges with a matching
  `Fact_FollowUp` row with `FollowUp_Within_30d = 1`, matched on
  (`Patient_ID`, `Discharge_Date`) **with duplicate keys deduplicated**
  (the join key is not unique: 264 duplicate keys in admissions, 236 in
  follow-ups, so the match is done on distinct keys, not rows).
- **Corrected rate: 20,569 / 66,460 = 30.9%** (exact 30.95%).
- **Sensitivity check:** using the max follow-up observation date (max
  `FollowUp_Date` = 2010-12-31) gives the identical cut-off and the
  identical 30.9%.

### 2.3 Strict variant — 28.1%

Requiring the follow-up visit to fall **before any next admission**
gives numerator 18,673 and **28.1% (18,673 / 66,460)**. The reason: 1,896
of the 20,583 unique within-30-day follow-ups occurred on or after the
patient's next admission date — those "follow-ups" may be visits during
or after a readmission. The v3 report shows **30.9% as the headline**
(the briefed definition) and discloses the **28.1% strict variant**
alongside it. The corrected prep script (`scripts/synpuf_prep_v3.py`,
FIX 3) enforces the before-readmission rule for future refreshes, which
would make the strict definition the table's native definition.

### 2.4 2008–2009 sensitivity — 34.5%

Restricting to 2008–2009 discharges only, the corrected rate is
**34.5% (18,208 / 52,843)**. This is the cleanest comparison across
years, because 2010 follow-up coverage collapses (see §5). Report it
whenever a year comparison is shown.

### 2.5 Follow-up rate by discharge year (eligible discharges only)

| Discharge year | Rate | Numerator / denominator |
|---|---|---|
| 2008 | 36.3% | 9,983 / 27,517 |
| 2009 | 32.5% | 8,225 / 25,326 |
| 2010 | 18.1% | 2,461 / 13,617 |

The 2010 figure is a **data-coverage artefact, not a care pattern**
(§5). Do not present a 2008 → 2010 follow-up trend as a real trend.

**Note on the year table (numerator units, disclosed):** the three
year numerators above sum to 20,669, which is 100 more than the
headline corrected numerator of 20,569. The audit's year numerators
count *follow-up rows* matched to deduplicated eligible keys, while
the headline numerator counts *deduplicated keys on both sides* —
the 100 difference is the duplicate (`Patient_ID`, `Discharge_Date`)
keys in `Fact_FollowUp`. The published year *rates* are unaffected:
recomputed independently, both consistent methods give the same figures
at 0.1pp — rows/rows: 2008: 36.3% (9,983/27,517), 2009: 32.5%
(8,225/25,326), 2010: 18.1% (2,461/13,617); deduplicated keys
throughout: 2008: 36.3% (9,918/27,352), 2009: 32.5% (8,198/25,255),
2010: 18.1% (2,453/13,590). The headline 30.9% (20,569/66,460)
reproduces exactly. (An earlier draft of this note quoted
36.0%/32.4%/18.0% — that mixed deduplicated numerators with row
denominators and was wrong; it is withdrawn here.)

### 2.6 Follow-up timing

`Days_To_FollowUp`: mean **87.6 days**, median **46 days**, max **970
days**. 16,157 rows (29.6%) are > 90 days and 2,164 (4.0%) are > 365
days — the v1 prep comment said "within 90 days" but the code enforced
no cap. Buckets: 0–7 days 6,204; 8–14 days 5,207; 15–30 days 9,272;
31+ days 33,824. **Report the median (46 days), not the mean** — the
tail to 970 days drags the mean up by 41 days.

## 3. Readmission rates — naive vs censoring-adjusted

**Definitions.** A discharge is readmitted within *W* days if the next
admission starts 0 to *W* days after the discharge date
(`Days_To_Next_Admission` in [0, *W*]).

- **Naive rate** = readmitted discharges / all 66,773 discharges.
- **Adjusted rate** = same numerator / discharges with `Discharge_Date
  <= max discharge (2010-12-31) minus W days`, so every counted
  discharge had a full observation window inside the data.

| Window | Naive | Adjusted (v3 headline) | Numerator | Adjusted denominator | Discharges excluded by censoring |
|---|---|---|---|---|---|
| 7 days | 3.19% | **3.20%** | 2,133 | 66,686 | 87 |
| 14 days | 5.62% | **5.62%** | 3,746 | 66,625 | 148 |
| 30 days | 10.05% | **10.10%** | 6,713 | 66,460 | 313 |

The adjustment is small (+0.05pp at 30 days) because only 313/66,773
(0.5%) discharges fall in the censored tail — but it is
methodologically required, and the v3 DAX implements it. The v1/v2
measure was naive.

**Bigger readmission-definition problems (they matter more than the
+0.05pp):**

- **1,875 admissions (2.8%) have a negative `Days_To_Next_Admission`**
  — the next admission starts *before* the current discharge
  (overlapping stays, almost certainly inter-hospital transfers). The
  flag requires gap ≥ 0, so all 1,875 count as *not* readmitted.
- **290 admissions have a 0-day gap** (readmitted on the discharge day)
  and *are* counted as readmitted. Same-day transfers and true
  readmissions are conflated.
- The last admission per patient (37,780 rows — exactly the
  distinct-patient count) always has `Days_To_Next_Admission` = NULL and
  `Readmitted_30d` = 0; the naive rate treats unobserved futures as "not
  readmitted". This is a property of the data, not something the model
  can fix — it is disclosed on the Data Quality page.
- Readmission by age group (naive 30d): Under 65: 10.35% (n=10,432);
  65–74: 9.00% (n=18,851); 75–84: 10.21% (n=21,362); 85+: 10.81%
  (n=15,310). 818 admissions (1.2%) have no age group — they belong to
  the 482 patients missing from `Dim_Patient`, and their readmission
  rate is **12.22%, the highest of any group**.

**Chronic-condition readmission splits** use the same 30-day naive flag
(the audit verified them against the stored flag), restricted by the
`Dim_Patient` chronic flag (1 = with, 2 = without). Because the 818
admissions with no `Dim_Patient` row are excluded from *both* sides,
the with/without denominators sum to 65,955, not 66,773. Diabetes
10.71% (n=35,982) vs 9.21% (n=29,973); CHF 11.29% (n=34,238) vs 8.66%
(n=31,717); COPD 11.44% (n=15,695) vs 9.59% (n=50,260). These are
**associations, not causal effects** (§8).

## 4. Length of stay, cost, and patient counts

- **Length of stay is utilization days** (`CLM_UTLZTN_DAY_CNT`), not
  calendar days. Mean 5.61 utilization days vs 5.72 calendar days
  (Discharge − Admit). They differ in 3,596 rows (5.4%). Median 4 days,
  p99 32 days, max 136 days. 2,266 rows (3.4%) have LOS = 0, but only
  261 of those have a calendar difference of 0. Label every LOS figure
  "utilization days".
- **Total claim payments $639,260,180; average claim $9,573.63.**
  Monthly average claim runs $9,015–$10,427 across 2008–2010 (Nov 2010:
  $10,427). The v2 layout's "$9,000–$9,700" range is true for 2008 only
  ($9,015–$9,690).
- **Average cost per admitted patient $16,920.60** = total payments /
  37,780 distinct *admitted* patients. It excludes the 74,974
  `Dim_Patient` members never admitted. The label must say "per
  admitted patient".
- **Admissions by year** (by Admit_Date): 2008: 27,701; 2009: 25,264;
  2010: 13,582; 2007: 226. Monthly admissions 2008: 1,535 / 1,805 /
  2,301 / 2,321 / 2,588 / 2,457 / 2,472 / 2,587 / 2,455 / 2,508 / 2,341 /
  2,331. Peak month May 2008 (2,588); Dec 2010 lowest at 257.
- **Admissions per patient:** mean 1.77, max 14; 22,612 patients have
  exactly 1 admission; 1,782 have 5+.
- **Payments:** 2,160 claims are exactly $0; 55 are negative (min
  −$8,000); 679 sit at the $57,000 maximum (p99 = max — a point mass at
  the cap, i.e. payments look top-coded at $57,000; p50 $7,000, p90
  $19,000, p95 $29,000). These rows are kept, not dropped, and flagged
  for finance review.

## 5. Sampling and the 2010 coverage artefact

### 5.1 Prescription drug events are a 3.6% sample

`Fact_Prescriptions` holds 200,000 rows sampled (random, seed 42) from
5,552,421 raw PDE rows. "Total Drug Cost $12,220,640" is a **sample
total**. The implied full-population total is ≈ $12.22M / 0.036 ≈
**$339M — an estimate only**, not a measured total. Every drug-cost
figure is labelled "(Sample)": Total Drug Cost (Sample) $12,220,640;
Patient Pay (Sample) $2,051,590 (16.79%, monthly share 15.9–18.2%);
Plan Paid (Sample) $10,169,050 (83.2%); Avg Drug Cost per Patient
(Sample) $200.55 (= $12,220,640 / 60,937 sampled patients); Avg Fills
per Patient (Sample) 3.28 (200,000 / 60,937). Drug cost per patient by
age (Sample): Under 65 $226.85; 65–74 $187.37; 75–84 $196.76; 85+
$212.42. Monthly drug-cost totals 2008: $191,530 / $296,930 / $352,940 /
$382,220 / $393,700 / $379,030 / $390,380 / $411,940 / $380,970 /
$397,470 / $391,710 / $416,000.

### 5.2 2010 thins out in every source file

Raw outpatient claim volume: 2008: 282,896; 2009: 322,358; **2010:
173,971** — and within 2010 it falls every month (Jan 22,594 → Dec
6,812, vs ~24k–29k/month through 2009). Sampled Rx rows: 2008: 71,751;
2009: 77,839; 2010: 50,410. Admissions Dec 2010: 257 (vs
1,535–2,588/month in 2008). Share of eligible discharges with *any*
later follow-up record: 2008: 96.0%; 2009: 86.5%; **2010: 45.4%**.

**Consequence:** any 2010 decline — follow-up rate (18.1%), drug cost
(Sep $181,070 → Dec $94,390 in the monthly table), admissions — is
partly or wholly a **data-availability artefact** and must be labelled
so on every visual. Year-over-year comparisons that include 2010 are
not valid as trend statements. The honest comparison window is
2008–2009.

## 6. Pharmacy methods

- **Snapshot:** all stock-health and expiry figures are anchored to
  `Snapshot_Date` = **2026-11-04**, read from the data — never
  `TODAY()`. v1/v2 used `TODAY()` and the counts drifted on refresh
  (Low Stock 24 → 23, Expiring Soon 8 → 9 between 2026-11-04 and
  2026-11-09). Snapshot counts: Healthy 62, Low Stock 24, Expiring
  Soon 8, Slow Moving 9, Stockout 3 (106 SKUs).
- **Stock status priority order:** Stockout (stock = 0) → Expiring
  Soon (DaysToExpiry ≤ 90) → Low Stock (DaysOfStock < 14) → Slow
  Moving (DaysOfStock > 90) → Healthy. A SKU can meet several
  conditions; the first match wins. Note that one of the 9 expiring
  SKUs (Zinc 50mg) is already a stockout, so it counts as Stockout, not
  Expiring Soon.
- **SKUs Needing Reorder = 14:** `DaysOfStock < 7 AND Current_Stock >
  0`, where `DaysOfStock = Current_Stock / Avg_Daily_Sales`. The v2
  build guide said 4 — that is the top-4 by urgency (Enalapril 10mg
  312 units / 2.8 days, Paracetamol 500mg 422 / 2.8d, Albendazole 400mg
  105 / 2.9d, Vitamin C 1000mg 121 / 3.1d), not the measure's result.
  The three stockout SKUs have DaysOfStock = 0 but are excluded by the
  `Current_Stock > 0` condition; they need ordering too, under a
  different heading (stockouts).
- **Two reorder logics — do not mix them:** `Reorder_Level` =
  `Avg_Daily_Sales` × 14 (generator-set; 29 SKUs are below it), while
  the DAX `ReorderQty` = `MAX(0, Avg_Daily_Sales × 30 − Current_Stock)`
  ignores `Reorder_Level`. The report shows both, labelled as different
  rules, and the What-If parameter varies the 30-day cover in the DAX
  rule only.
- **Stock Turns 7.13 is a proxy:** 12-month COGS $12,932,980.25 /
  single-snapshot inventory value $1,813,120.25. A true average needs
  multiple snapshots. Say so on the page.
- **Gross margin 35.43%:** (Revenue $20,030,677.72 − Cost
  $12,932,980.25) / Revenue, over the 12 sales months Nov 2025 – Oct
  2026.
- **Expiring value at risk $89,036.77:** sum of `Current_Stock ×
  Unit_Cost` over the 9 SKUs with DaysToExpiry ≤ 90 (includes $0 for
  the stockout Zinc SKU).
- **Reorder Value $223,887.99:** sum of `ReorderQty × Unit_Cost` at
  30 days of cover, computed from the CSVs by
  `scripts/validate_data.py` (check `inv_reorder_value`). It is a
  computed value, not an audit figure, and it changes when the What-If
  cover parameter changes.

## 7. Date boundaries

- Max discharge date: **2010-12-31**. Follow-up / readmission cut-offs
  are computed from it (30-day cut-off **2010-12-01**; 7-day 2010-12-24;
  14-day 2010-12-17).
- Min admit date: **2007-11-27**. v3 `Dim_Date` starts **2007-11-01**
  (7,001 rows) so these 226 admissions have date rows. All 226 were
  discharged in 2008. They are systematically different (avg payment
  $12,473 vs $9,574 overall; avg LOS 11.9 vs 5.6 utilization days) —
  they are kept, and the v2 layout's note ("226 late-2007 admissions
  excluded from trend views, or shown as a 0.3% slice") still applies
  to year donuts: the 2008/2009/2010 shares (41.5% / 37.8% / 20.3%)
  are computed on all 66,773 admissions, with the 226 late-2007
  admissions as the remaining 0.3% slice.
- Pharmacy sales months: Nov 2025 – Oct 2026. Inventory snapshot:
  2026-11-04.

## 8. Assumptions, limitations, and what was NOT done

**Assumptions**

- The next admission after a discharge is the relevant readmission
  event; overlapping stays are treated as transfers, not readmissions
  (a modelling choice, not a fact in the data).
- The first outpatient contact after discharge is the follow-up visit.
  Claims data cannot distinguish a planned follow-up from any other
  outpatient visit.
- Chronic flags (1 = yes, 2 = no) are taken as given from the 2010
  Beneficiary Summary; they describe the beneficiary in 2010, not
  necessarily at the time of each admission.
- The PDE sample is treated as random (seed 42). No re-weighting to
  the population is applied; the $339M implied total is a simple
  scaling, not a weighted estimate.

**Limitations**

- The follow-up join key is not unique; the corrected rate
  deduplicates keys, which is an approximation. `Claim_ID` on
  follow-ups (prep FIX 1) removes this approximation for future
  refreshes only.
- 818 admissions / 482 patients have no demographic or chronic data;
  every patient-attribute split silently excludes them.
- `Dim_Hospital` has no attributes (no name, city, state, beds);
  hospital comparisons are by provider number only.
- The 2010 data is incomplete (see §5.2); no 2010 trend is
  interpretable as a real trend.
- Pharmacy data is one snapshot (2026-11-04) and 12 months of
  generated sales. Stock Turns is a proxy; there is no second snapshot
  to measure real turnover.

**What was NOT done**

- **No causal inference.** Chronic-condition groups readmit more
  (Diabetes 10.71% vs 9.21%, CHF 11.29% vs 8.66%, COPD 11.44% vs
  9.59%), but nothing here establishes that the condition *causes*
  the readmission — age, severity, and comorbidity are not controlled
  for. The recommendations say "check on these groups first", never
  "treating X will cut readmissions by Y%".
- **No forecasting.** The brief asked for forecasting, but the 2010
  coverage break invalidates trend extrapolation: a forecast fitted to
  2008–2010 would project the data-availability collapse forward as
  if it were a real decline. The Advanced Analytics page does
  segmentation, cohorts, and trend/anomaly description instead, and
  states plainly that no forecast is offered.
- **No patient-level join** between the patient half and the pharmacy
  half (it would be fabricated).
- **No imputation.** Missing diagnoses (95 / 599 NULLs) and missing
  patients are reported, not filled in.

## 9. Verification

- Every KPI in `docs/KPI_DOCUMENTATION.md` carries its verification
  status against the audit.
- `scripts/validate_data.py` recomputes the headline checks from the
  CSVs (run 2026-11-09: 64/64 critical checks passed against the
  audited v1 tables; see `docs/VALIDATION_REPORT.md`).
- `scripts/validation_queries.sql` is the same check set as DuckDB SQL
  (tested 2026-11-09: 51/51 statements, all counts matching the audit).

# KPI Dictionary — Healthcare Analytics Dashboard

Every KPI with definition, numerator, denominator, eligibility and caveats.
Anchors verified against the CSVs in `HealthcarePowerBI.SemanticModel/data`.

**Eligibility (applies to all outcome rates):** eligible discharges are
admission rows with `Discharge_Date <= 2010-12-01` (max discharge
2010-12-31 minus the 30-day window) = **66,460**. Admissions (66,773),
patients (37,780) and eligible discharges (66,460) are three different
denominators — always state which one you mean.

| KPI | Value | Definition | Numerator | Denominator | Caveats |
|---|---|---|---|---|---|
| Total Patients | 37,780 | Admitted population | Distinct patients in Dim_Patient | — | Synthetic DE-SynPUF Sample 1 |
| Total Admissions | 66,773 | Admission records 2008–2010 | Fact_Admissions rows | — | 2010 incomplete |
| Eligible Discharges (30d) | 66,460 | Full 30-day outcome window | Rows discharged ≤2010-12-01 | — | Basis for outcome rates |
| Follow-Up Rate 30d (Corrected) | 30.9% | Follow-up visit ≤30d after discharge | 20,569 distinct patient-discharge keys | 66,460 eligible rows | 2010 coverage 45.4% vs 96.0% in 2008 |
| Follow-Up Rate 30d (Strict) | 28.1% | Follow-up **before** any readmission | 18,679 | 66,460 | Honest floor |
| Follow-Up Gap to Target | 4.1 pts | Target (What-If, default 35%) − actual | — | 66,460 | ≈2,692 additional follow-ups (estimate) |
| Median Days to Follow-Up | 46.0 | Median wait to follow-up | Fact_FollowUp rows | — | Half wait >6 weeks |
| Readmission 7/14/30d (Adjusted) | 3.20 / 5.62 / 10.10% | Next admission within window | 2,133 / 3,738 / 6,713 | Discharges with full window | Naive variant uses 66,773 — do not mix |
| Avg Length of Stay | 5.61d | Mean LOS_Days | Σ LOS | 66,773 admissions | Median 4d |
| Total Claim Payments | $639M | Medicare claim payments | Σ Claim_Payment ($639,260,180) | — | **Not** revenue or profit; top-coded $57,000 (679) |
| Avg Claim Payment | $9,574 | Mean payment | $639M | 66,773 admissions | 2,160 zero, 55 negative payments |
| Per Admitted Patient | $16,921 | Payments per patient | $639M | 37,780 patients | — |
| Chronic Readmission | COPD 11.4 / CHF 11.3 / Diabetes 10.7% | 30d readmission by condition flag | Readmitted with flag=1 | Eligible with flag=1 | Association only; 818 admissions lack Dim_Patient |
| In-Stock Rate | 97.2% | SKUs with stock > 0 | 103 SKUs | 106 SKUs | Pharmacy synthetic, independent |
| SKUs Needing Reorder | 14 | <7 days cover & stock > 0 | 14 SKUs | 106 SKUs | 11 are <5d; 29 at/below reorder level |
| Inventory Value | $1.81M | Σ stock × unit cost | Snapshot 2026-11-04 | — | Point-in-time |
| Drug Cost (Sample) | $12.22M | Prescription sample cost | 200,000 sampled fills | 3.6% sample | Always label (Sample) |
| DQ Checks | 65/65 | Validation checks passed | 65 | 65 checks | Findings disclosed: 68 duplicates, 818 missing patient, 95 missing diagnosis, 2,160 zero payments |

## Cohort measures (Appendix p.8)
- **Cohort Eligible / Follow-Up % / Readmission % / Median Days** — same
  definitions above, sliced by discharge month (`Dim_Date.Year_Month`).
  2008 cohorts: follow-up 36.0%; 2009: 32.4%; 2010 excluded from trend
  claims (coverage artefact). Cohort readmission decline (17% in
  2008Q2 → 5.5% in 2009Q4) is a verified capture artefact, not
  improvement: the flag needs the next admission present in the file
  within 0–30 days, while claim capture thins steadily —
  admissions/month 2,587 (Aug 2008) → 257 (Dec 2010); discharges
  with any subsequent admission in file 74% (2008Q1) → 25% (2009Q4)
  → 5% (2010Q4). Later cohorts are under-captured despite a
  nominally complete 30-day window. Age, LOS and payment are flat
  across cohorts, so case-mix does not explain it.

## Year basis — read before comparing pages
Page 1 waterfall/trend use **admit year**: 2008 $258.0M → 2009
$245.5M (−$12.6M). Appendix p.8 variance/cohorts use **discharge
year**: 2008 $255.2M → 2009 $246.6M (−$8.6M). Difference = claims
admitted late one year, discharged the next. Both bases are
labelled on-page; never mix them.

## Variance decomposition (Appendix p.8, discharge-year basis)
2009 vs 2008 payments: **−$8.6M total** = volume effect **−$20.3M**
(2,191 fewer discharges × $9,274) + avg-payment effect **+$12.8M**
(+$464 × 27,517) + interaction **−$1.0M**. Exact identity, no residual.

## Benchmarking (Appendix p.9)
Population: **138 providers with ≥100 eligible discharges** (small
providers excluded so noise is never ranked). Quartiles across providers:
readmission Q1 8.3 / median 9.8 / Q3 11.5%; follow-up Q1 28.1 / median
31.2 / Q3 33.9%; LOS Q1 5.22 / median 5.60 / Q3 6.02d; avg payment
Q1 $9,145 / median $9,494 / Q3 $9,994. Not case-mix risk-adjusted —
benchmarks flag investigation, never prove quality.

## Dynamic insight measures (Page 1)
`Insight Follow-Up Gap`, `Insight Week-One Readmissions` (31.7% of
30-day readmissions in week one), `Insight Cost Concentration` (top 10
of 2,675 providers = 7.1% of payments), `Insight Cohort Trend` — DAX
text measures that restate with filters and the What-If target.

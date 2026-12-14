# Healthcare Analytics Dashboard — Case Study

**Suguna Garmidi · Senior Data Analyst portfolio project · Power BI**

![Executive Overview](docs/screenshots/page1.png)

## The business problem
Hospital leadership needs one place to answer: *Are patients getting
timely follow-up after discharge? Who comes back, and how fast? What
does care cost, and where does it concentrate? Is the pharmacy stocked?
And can we trust the data behind every answer?* This dashboard answers
all five — with denominators stated, limitations disclosed, and every
number traceable to a validated measure.

## Data & transparency
- **CMS DE-SynPUF Sample 1** synthetic Medicare claims, 2008–2010:
  37,780 patients, 66,773 admissions, $639M claim payments. No real
  patients.
- **Independently generated synthetic pharmacy data:** 106 SKUs,
  200,000 sampled prescriptions (3.6% sample, always labelled).
- The two datasets are **never joined at patient level** — disclosed in
  the footer of every page.
- 2010 is incomplete (follow-up coverage 45.4% vs 96.0% in 2008), so
  trends use 2008–09 and there is **no forecasting**.

## Modeling
15 tables, 14 relationships, **100 DAX measures**, 2 What-If parameters
(follow-up target, reorder cover days). Outcome rates use an
*eligible-discharge* denominator (66,460 with a full 30-day window) —
the single most important modeling decision in the project. A
65-check data-quality suite runs against the model; findings are
published on Page 6, not hidden.

## Findings
1. **Follow-up trails target:** 30.9% vs 35% — a 4.1-point gap,
   ≈2,692 more timely follow-ups. Strict rate (before readmission)
   28.1%; median wait 46 days.
2. **Readmissions are early:** 10.10% within 30 days, and 31.7% of
   those land in week one — the first 7 days are the intervention
   window.
3. **Chronic risk concentrates:** COPD 11.4%, CHF 11.3%, diabetes
   10.7% vs 10.10% baseline (association, not causation).
4. **Payments fell for the wrong reason:** 2009 vs 2008 −$8.6M (discharge-year basis; Page 1 admit-year waterfall shows −$12.6M — bases labelled) =
   volume −$20.3M + avg-payment +$12.8M + interaction −$1.0M. Fewer
   discharges masked rising unit cost.
5. **Cost is diffuse:** top 10 of 2,675 providers = only 7.1% of
   payments. Benchmarking (138 providers ≥100 eligible) flags
   readmission above Q3 11.5% / follow-up below Q1 28.1% for review.
6. **Pharmacy is healthy with exceptions:** 97.2% in-stock, but
   14 SKUs under 7 days of cover need reorder now.
7. **Data quality is disclosed:** 68 duplicate claim IDs, 818
   admissions missing from the patient dimension, 95 missing primary
   diagnoses, 2,160 zero payments — with an action plan per finding.

![Patient Journey](docs/screenshots/page2.png)
![Hospital Performance](docs/screenshots/page3.png)
![Pharmacy Intelligence](docs/screenshots/page4.png)
![Advanced Analytics & Risk](docs/screenshots/page5.png)
![Data Quality & Recommendations](docs/screenshots/page6.png)
![KPI Definitions Appendix](docs/screenshots/page7.png)
![Cohort & Variance Appendix](docs/screenshots/page8.png)
![Benchmarking Appendix](docs/screenshots/page9.png)

## Recommendations
- **High:** week-one follow-up programme for COPD/CHF discharges
  (success measure: 7-day readmission rate).
- **High:** close the 4.1-point follow-up gap to 35% (30-day
  follow-up rate); reconcile duplicate claim IDs.
- **Medium:** investigate missing diagnoses/patient records; reorder
  the 14 low-cover SKUs; finance review of $0 / $57,000-capped claims.
- Proposed interventions — none claimed as implemented.

## Limitations (stated, not buried)
Synthetic data throughout; pharmacy not patient-joined; 2010 coverage
break; payments top-coded and not profit; chronic segmentation is
rule-based, **not** a clinical prediction model; benchmarks are not
case-mix risk-adjusted; cohort readmission decline is a verified capture artefact (admissions/month 2,587 in Aug 2008 → 257 in Dec 2010; discharges with any subsequent admission in file 74% in 2008Q1 → 25% in 2009Q4 → 5% in 2010Q4, so later cohorts' readmissions are under-captured despite a nominally complete 30-day window).

## How to open
Power BI Desktop (Windows): open
`HealthcarePowerBI.Report/definition.pbir`, set DataFolder if prompted
to `HealthcarePowerBI.SemanticModel/data`, Home > Refresh, Fit to page.
On save, click **Don't upgrade** if asked about TMDL. Dark theme is
default; `theme-light.json` is the hospital-audience alternative
(View > Themes > Browse).

## What this demonstrates
SQL/data preparation · dimensional modeling · advanced DAX (100
measures incl. dynamic insight text) · data validation (65 checks) ·
cohort & variance analysis · hospital benchmarking · scenario
modelling (What-If) · executive storytelling · data governance.

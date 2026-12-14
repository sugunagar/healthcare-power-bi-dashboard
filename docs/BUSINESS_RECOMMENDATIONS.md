# Business Recommendations — Healthcare Power BI v3

Each recommendation follows the same shape: what the data reveals,
why it matters, who it is for, what action to consider, how to measure
impact, and its limitations. **No invented savings, no invented
outcomes, no causal claims.** Every number is audit-verified (see
`docs/KPI_DOCUMENTATION.md`); where a number is a design choice rather
than a measurement, that is stated.

A note on evidence: this is synthetic data (CMS DE-SynPUF Sample 1,
claims 2008–2010, plus generated pharmacy data). These recommendations
are written as if the patterns were real, because that is the point of
the exercise — but they are recommendations *about the patterns in
this dataset*, not about any real hospital. Nothing here should be
acted on for a real population without re-running the analysis on real
data.

---

## 1. Close the 30-day follow-up gap — 30.9% against a 35% target

**What the data reveals.** Only **30.9%** of eligible discharges
(20,569 / 66,460) receive an outpatient follow-up within 30 days. The
user-set target is the What-If parameter default of **35%**, so the gap
is **4.1 percentage points** at the default (move the P5 slicer and the
gap moves with it). The
stricter definition — the visit must fall before any readmission — is
lower still at **28.1%** (18,673 / 66,460). The 2008–2009-only rate is
34.5%, so even the cleanest years fall well short of the target.
33,824 follow-up visits happen after 30 days, and the median wait is
46 days.

**Why it matters.** Follow-up is the cheapest point in the journey at
which to catch deterioration. A 30.9% rate means roughly 7 in 10
discharges have no recorded contact within a month — and the patients
who do come back within 30 days include 1,896 whose "follow-up"
actually happened on or after a readmission, i.e. after the harm had
already occurred.

**Stakeholder:** hospital administration (owns the target) and
operations (owns discharge planning).

**What action to consider.** Book the follow-up visit **before the
patient leaves the hospital**, rather than leaving it to the patient
to arrange. Start with the discharge paperwork: a dated appointment
in hand, not a phone number to call. Prioritise the groups in
recommendation 2.

**How to measure impact.** The Follow-Up Rate 30d (Corrected) measure
on the report, tracked monthly by discharge month — with the strict
28.1% variant alongside it, so a rise in the headline rate cannot be
produced by visits that happen after a readmission. A real improvement
moves both numbers together. Do **not** judge progress on 2010 data:
follow-up coverage in 2010 collapses to 45.4% of discharges having any
later record (vs 96.0% in 2008), so 2010 is not a valid baseline.

**Limitations.** The 35% target is user-set, not a benchmark — no basis
in the data or any benchmark is cited — so "4.1 points short" measures
distance to a chosen goal, not to a clinical standard. (The v2 gauge
target was 50%, also arbitrary; at 50% the gap would be 19.1 points.
v3 supersedes it with the What-If parameter, default 35%.) Claims data cannot tell a
planned follow-up from any other outpatient visit, so the rate is a
proxy for follow-up, not a direct measure of it. And the follow-up
table's grain flaw (39.4% of follow-ups with a subsequent admission
occur on/after it) means the corrected rate is still an approximation
until the prep is fixed (recommendation 6).

---

## 2. Check on diabetes, heart failure, and COPD patients first

**What the data reveals.** Patients with these conditions are
readmitted within 30 days more often than patients without them:
Diabetes **10.71% vs 9.21%**; CHF **11.29% vs 8.66%**; COPD **11.44%
vs 9.59%**. COPD has the largest gap (+1.85 points) and CHF the
highest absolute rate (11.29%). These are the three largest
with/without splits in the data.

**Why it matters.** The three groups are identifiable at discharge
from data the hospital already holds, so a follow-up or check-in call
can be targeted without any new data collection. They are also the
groups where a missed follow-up is most likely to become a
readmission.

**Stakeholder:** hospital administration and operations (discharge
planning, care coordination).

**What action to consider.** Put a same-week check-in (call or visit)
on the discharge plan for every patient flagged with diabetes, CHF,
or COPD — before the general follow-up drive in recommendation 1.
Track the three groups' readmission rates separately on the report
(the six chronic measures exist for exactly this).

**How to measure impact.** The three "with condition" readmission
rates, month by month, against their own 2008–2009 baselines — not
against the "without" groups, which will also move if the general
follow-up drive works. A genuine effect narrows the with/without gap.

**Limitations.** This is an **association, not a cause**: nothing here
controls for age, severity, or comorbidity, so the gap may reflect
sicker patients rather than worse follow-up. Do not claim that
treating the condition, or calling the patient, will cut readmissions
by a specific percentage — the data cannot support that number. Also,
818 admissions (1.2%) have no chronic data at all (patients missing
from `Dim_Patient`); they readmit at 12.22%, the highest of any group,
and they are invisible to this targeting.

---

## 3. Order now: 14 SKUs need reorder and 9 expire within 90 days

**What the data reveals.** **14 SKUs** have under 7 days of stock left
(and stock above zero). The four most urgent: Enalapril 10mg (312
units, 2.8 days), Paracetamol 500mg (422, 2.8 days), Albendazole 400mg
(105, 2.9 days), Vitamin C 1000mg (121, 3.1 days). Separately, **9
SKUs expire within 90 days** of the 2026-11-04 snapshot, with
**$89,036.77** of stock value at risk — the largest single item is
Gliclazide 80mg at $57,618.00. Three SKUs are already stockouts, and
**29 SKUs sit below their reorder level**.

**Why it matters.** The 14 are days away from stockout on medicines
that are prescribed daily (a cardiovascular drug, a common analgesic,
an antiparasitic, a vitamin). The expiring stock is a different
problem — money that becomes waste on a known date — and the two lists
overlap: Vitamin C 1000mg is on both (121 units, 3.1 days of stock,
expires in 27 days). Ordering more of an expiring SKU without checking
its expiry makes the problem worse.

**Stakeholder:** pharmacy operations (ordering) and finance (expiry
write-offs).

**What action to consider.** Order the 14 now, most urgent first, and
handle the expiring 9 as a separate list: use-or-return the stock
before expiry, and do not reorder an expiring SKU to the 30-day cover
level without checking its expiry date. Use the report's Reorder Qty
(What-If) measure to test cover levels (14 / 30 / 45 / 60 days) before
placing the order — the reorder value at 30 days of cover is
$223,887.99. Treat the 3 stockouts as a separate ordering list (they
are excluded from the 14 by the `Current_Stock > 0` condition, but
they still need ordering).

**How to measure impact.** SKUs Needing Reorder and SKUs Below
Reorder Level on the next snapshot, plus expiring value at risk. A
new snapshot is required to measure anything — the current figures
are a single snapshot (2026-11-04), not a trend.

**Limitations.** This is generated synthetic data with one snapshot;
there is no demand history to say whether 7 days of cover is the
right threshold, and no supplier lead times in the data. The two
reorder rules in the model (`Reorder_Level` = 14 days of sales vs the
DAX 30-day cover rule) give different answers — 29 SKUs vs 14 — so
pick one rule for ordering and label the other as a watchlist, or the
pharmacy will order twice against the same stock.

---

## 4. Finance review: the $57,000 cap and the negative/zero payments

**What the data reveals.** **679 claims (1.0%) sit exactly at the
$57,000 maximum** — and p99 equals the maximum, a point mass at the
cap, which means payments look **top-coded at $57,000**. **2,160
claims are exactly $0 and 55 are negative** (minimum −$8,000) — 3.3%
of all claims pay $0 or less. Total claim payments are $639,260,180
with an average of $9,573.63; if the cap is real, the true total is
higher than the recorded total by an unknown amount.

**Why it matters.** Every cost figure in the report — total payments,
average claim, average cost per admitted patient ($16,920.60) — is
computed on capped data. If the cap hides real cost, the report
understates what care costs, and any budget built on it understates
too. The $0 and negative claims are probably adjustments or denied
claims, but that is a guess: it is undocumented in the source.

**Stakeholder:** finance (revenue integrity / claims).

**What action to consider.** Ask the claims source (or, in a real
setting, the payer) three questions in writing: is $57,000 a payment
cap in the source system; what do $0 payments represent; what do
negative payments represent? Until those are answered, keep the rows
in the data (dropping them would silently change the $639M total) and
keep the cap disclosed on the Data Quality page.

**How to measure impact.** The DQ measures on the report (DQ Payments
at $57,000 Cap, DQ Negative/Zero Payments). If the cap is confirmed
as a source-system limit, the impact measure is a revised total with
the cap documented as a known understatement; if it turns out to be a
data error, the corrected total replaces it and the validation report
is updated.

**Limitations.** The audit can show the point mass at the cap; it
cannot say what the uncapped values were, or whether the $0/negative
claims are legitimate adjustments. No corrected total can be computed
from this data — any attempt would be invented.

---

## 5. Do not act on 2010 trends

**What the data reveals.** 2010 thins out in every source file: raw
outpatient claims fall from 322,358 (2009) to 173,971 (2010), and
within 2010 from 22,594 in January to 6,812 in December. Sampled
prescriptions fall from 77,839 to 50,410. Admissions fall to 257 in
December 2010. The follow-up rate "falls" to 18.1% in 2010 — but only
45.4% of eligible 2010 discharges have *any* later follow-up record,
against 96.0% in 2008.

**Why it matters.** Every 2010 decline in this report looks like a
real-world change and is at least partly a data-availability artefact.
A manager who acts on the 2010 follow-up "collapse" or the December
admissions "crash" would be acting on missing data, not on worse care
or lower demand. The admissions YoY measure shows −46.2% for 2010 for
the same reason.

**Stakeholder:** hospital administration and analytics (anyone reading
a trend chart).

**What action to consider.** Treat **2008–2009 as the comparison
window** and label every visual that includes 2010 with the coverage
note ("2010 data is incomplete — outpatient volume falls through the
year"). Do not set targets, budgets, or staffing from 2010 figures.
If a trend must be shown, show 2008–2009 and put 2010 in a separate,
labelled panel.

**How to measure impact.** This recommendation succeeds when no
decision cites a 2010 figure without the coverage note. The check is
editorial, not numerical: the report's 2010 labels.

**Limitations.** The audit cannot say *why* 2010 is incomplete in the
source (it is a property of the SynPUF sample release). The 2008–2009
window is the honest fallback, not a complete fix — it halves the
usable history.

---

## 6. Fix the follow-up prep before trusting the rate further

**What the data reveals.** The follow-up table has three defects that
survive the rate correction: (a) **no `Claim_ID`**, so the only join
to admissions is a non-unique date key (264 / 236 duplicate keys);
(b) **no 90-day cap was enforced** — 16,157 rows (29.6%) are more
than 90 days after discharge, up to 970 days; (c) **39.4% of
follow-ups with a subsequent admission occurred on or after that
admission** (10,464 of 26,561), so they may be visits during or after
a readmission rather than post-discharge follow-up.

**Why it matters.** The corrected 30.9% is the best rate computable
from the shipped tables, but it is built on a join key that is not
unique and a table that contains visits no clinician would call
follow-up. Any future analysis that slices follow-up by hospital,
diagnosis, or month inherits all three defects. The strict 28.1%
variant exists precisely because of defect (c).

**Stakeholder:** analytics (owns the prep and the model).

**What action to consider.** For the next refresh, regenerate from
`scripts/synpuf_prep_v3.py`, which applies all three fixes: `Claim_ID`
carried into `Fact_FollowUp`, the 90-day window enforced (rows beyond
it dropped and counted), and the visit required to fall before the
next admission. Then re-run `scripts/validate_data.py` and update
`docs/VALIDATION_REPORT.md` — the follow-up row count will fall
below 54,507 by design, and the follow-up rate must be recomputed,
not carried forward.

**How to measure impact.** The DQ measures on the report: DQ
Follow-Ups Over 90 Days and DQ Follow-Ups After Readmission should
both read **0** on regenerated tables, and DQ Duplicate Follow-Up
Keys should fall. If they do not, the regeneration did not take
effect.

**Limitations.** Regenerating changes the tables, so every number
downstream of follow-up (the rate, the timing buckets, the journey
funnel) must be re-verified before publication. Do not regenerate
mid-reporting-cycle without that re-verification step.

---

## 7. Investigate the missing-patient group — it readmits most

**What the data reveals.** **818 admissions (1.2%) belong to 482
patients who are not in `Dim_Patient` at all** — they appear in the
claims files but not in the 2010 Beneficiary Summary. Their 30-day
readmission rate is **12.22%, the highest of any group** (vs 9.00–
10.81% by age group). The same gap affects 602 follow-ups and 2,063
prescriptions (1,013 distinct patients). Every demographic and
chronic-condition split in the report silently excludes these
patients from both sides.

**Why it matters.** The highest-readmitting group in the data is the
one the report knows least about. If these patients differ
systematically (for example, beneficiaries who left the program
before 2010, or whose records failed to link), then every age and
chronic comparison in the report is computed on a selected subset —
and the selection is correlated with the outcome being measured.

**Stakeholder:** analytics (owns the linkage) and hospital
administration (owns the interpretation).

**What action to consider.** Before the next refresh, check whether
these patients exist in the 2008 or 2009 Beneficiary Summary files
(the prep reads only the 2010 file) and, if so, carry their
demographics forward. If they do not exist in any summary file, keep
them visible: the report's Data Quality page already shows the count,
and the age-group visual should keep a visible "Unknown / no patient
record" bar rather than dropping them silently.

**How to measure impact.** DQ Admissions Missing Patient on the
report. Success is either a smaller count (linkage improved) or an
explicit, labelled "unknown" group in every demographic visual.

**Limitations.** The audit cannot say why these patients are missing
from the summary — it can only show the consequence. Do not assume
they are a random subset; the 12.22% readmission rate is evidence
they are not.

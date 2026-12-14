# v3 Assembly Validation Log

**Date:** 2026-11-09
**Author:** build coordinator — independent assembly check, separate from the three builders
(model, report, DQ + docs). This log records what *I* checked myself, not what the
builders reported.

## Verdict up front

- **Structure: genuine .pbip project, complete.** All JSON parses; all 47 report
  queryRefs resolve against `model.bim`; all model columns match the shipped CSV headers
  (one intended exception, below); no patient↔pharmacy relationship; no `TODAY()` in any
  code; the `DataFolder` parameter is wired through every M partition.
- **Numbers: my independent recomputation from the shipped CSVs reproduces every audit
  headline value** (table in §4), with two disclosed nuances (follow-up denominator
  method; strict-rate 6-key difference). Both round to the published figures.
- **NOT verified — state this plainly wherever the project is described: this project has
  NOT been opened in Power BI Desktop, never refreshed, no DAX executed, no visual
  rendered.** That check is the user's, in Power BI Desktop (Windows). Do not claim
  otherwise. The builders' validators check file structure only; nothing here substitutes
  for opening the `.pbip`.

## 1. Files validated (JSON parse, re-run after all assembly fixes)

| File | Size (bytes) | Result |
|---|---|---|
| `HealthcarePowerBI.pbip` | 284 | parses |
| `HealthcarePowerBI.Report/definition.pbir` | 270 | parses |
| `HealthcarePowerBI.SemanticModel/definition.pbidataset` | 228 | parses |
| `HealthcarePowerBI.SemanticModel/model.bim` | 75,149 | parses |
| `HealthcarePowerBI.Report/report.json` | 141,335 | parses |
| `HealthcarePowerBI.Report/theme.json` | 491 | parses |

Validation script: `/tmp/v3_validate.py` (assembly use only; not shipped). Builder
validators also re-run clean: `validate_report.py` (exit 0) and `validate_data.py`
(65/65 critical checks on the shipped v3 data, exit 0) and `validation_queries.sql`
(52/52 DuckDB statements pass) — those two were run by the DQ builder, not by me;
my independent check is the pandas recomputation in §4.

## 2. Model structure (read from `model.bim` myself)

- **Flat TMSL form** (tables, relationships, dataSources, expressions at the top level,
  no `"model"` wrapper) — this is Power BI Desktop's `model.bim` format, not an error.
  `compatibilityLevel` 1600, culture `en-US`.
- **15 tables, 61 measures (all on `_Measures`, all with descriptions), 14 relationships,
  2 calculated what-if tables, 6 calculated columns.**
- **`DataFolder` parameter exists** in `model.expressions` (Text, default
  `C:\powerbi-healthcare-v3\data` — a placeholder the user must change on first open).
  The string occurs 16 times in `model.bim` (parameter default + data-source address +
  M references). Every M partition references it; no other hard-coded local path exists.
- **`TODAY()`: 4 occurrences in `model.bim`, all inside prose descriptions** ("NOT
  TODAY()"). **Zero** in any measure expression, calculated column, or M partition
  (checked programmatically).
- **Relationships (all 14 resolve to existing tables/columns):**
  `Dim_Patient→Fact_Admissions / Fact_FollowUp / Fact_Prescriptions`;
  `Dim_Hospital→Fact_Admissions`; `Dim_Date→Fact_Admissions[Admit_Date]` (active);
  `Dim_Date→Fact_Admissions[Discharge_Date]` (**inactive**, used by the real
  `USERELATIONSHIP` measure `[Admissions by Discharge Date]`);
  `Dim_Date→Fact_FollowUp[Discharge_Date]`; `Dim_Date→Fact_Prescriptions[Service_Date]`;
  `Dim_Medication→Fact_Inventory / Fact_Sales_Monthly`;
  `Dim_Supplier→Fact_Inventory`; `Dim_Month→Fact_Sales_Monthly[Month]`;
  `Dim_Month→Fact_DrugCost_Monthly[Month]`; `Dim_Date[Year_Month]→Dim_Month[Year_Month]`.
  **No patient↔pharmacy relationship exists** (checked programmatically).
  `Fact_Inventory[Snapshot_Date]` is deliberately NOT related to `Dim_Date` (single
  snapshot date; documented in the table annotation).
- **One intended column gap:** `Dim_Hospital[Admissions]` and `[Avg_Payment]` are absent
  from the model **by design** — dropped on load (`Table.RemoveColumns`) and replaced by
  the DAX measures `[Hospital Admissions]` and `[Hospital Avg Payment]`, which respond
  to slicers. This was the single "error" my header check flagged; it is expected.
- **`.pbip` artifacts contain only the report entry.** Deviation from the task brief
  ("artifacts report + dataset"): the `.pbip` schema requires `artifacts` to contain
  only the report entry; the semantic model is referenced from `definition.pbir`. I
  followed the schema over the brief's wording.
- **`definition.pbidataset` id `ed908afe-083d-4dda-9262-1e2e3fd82ca8`.** It regenerates
  if `scripts/build_model.py` is re-run; nothing binds by dataset id.
- **Type catches verified in the real CSVs:** `Patient_ID` is a 16-character hex
  **string** (not int64 — typing it numeric would have broken every patient join);
  `State_Code`/`County_Code` are strings (leading zeros); `LOS_Days` and
  `Days_To_Next_Admission` are stored as floats; `DRG` and `Product_Service_ID` are
  strings. `Chronic_*` are stored as text `"1"`/`"2"` and converted to Whole Number in M.
- **What-if tables confirmed:** `Follow-Up Target` (`Follow-Up Target %`,
  `GENERATESERIES(0, 100, 5)`) and `Reorder Cover Days` (`Cover Days`,
  `GENERATESERIES(7, 60, 1)`) exist as TMSL calculated-table partitions with exactly
  the names/columns the report binds. Caveat (also in the model builder's report):
  the calculated-table encoding is the standard form Desktop emits, but it has not
  been round-tripped through Desktop — if Desktop rejects anything on first open,
  look there first.

## 3. Report cross-check (read from `report.json` myself)

- **6 sections, 1280×720, 74 visuals** (P1 12, P2 16, P3 11, P4 13, P5 13, P6 9).
  **47 distinct queryRefs, 0 unresolved** against the model contract (measures on
  `_Measures`, columns on their tables, `Sum(...)` aggregations, the `Follow-Up Target`
  parameter column). Every visualContainer config parses as JSON.
- **Deliberately manual (documented in `REPORT_BUILD_NOTES.md`, not defects):**
  drill-through is NOT wired in JSON (section filters are `"[]"` everywhere; exact
  Desktop steps documented for P3 by `Provider_Number` and P2 by `Primary_Diagnosis`);
  one PageNavigation actionButton per page (cyclic next-page pattern — 5 more per page
  to add manually); images NOT embedded in `report.json` (manual Insert > Image; the
  six pictures are in `images/` with a placement map); page canvas background #F4F7FA
  is a manual step; month sorting on monthly charts is a manual step (sort by numeric
  Month in Desktop); no gauge with an arbitrary target; no forecast anywhere (P5 states
  why plainly).
- **Old 37.9% appears exactly once in `report.json`** (P2 textbox, explicitly labelled
  as the wrong-denominator value for comparison).
- **"Zinc 4mg" error fixed in assembly:** the audit's wording error ("Zinc 4mg") had
  propagated into 7 files. Corrected to **Zinc 50mg** (SKU-0082, stock 0, expires
  2027-01-19) in `model.bim`, `scripts/dax_measures_v3.dax`, `scripts/build_model.py`,
  `build_report.py`, `report.json`, and `REPORT_BUILD_NOTES.md`. `VALIDATION_REPORT.md`
  retains "Zinc 4mg" only as the quoted audit wording, with the correction noted.
  Re-verified after the fix: 0 occurrences remain in `model.bim`/`report.json`, and
  all 6 JSON files still parse.

## 4. KPI reconciliation — my independent recompute from the shipped v3 CSVs

Method: pandas 3.1.0 on `HealthcarePowerBI.SemanticModel/data/` (the shipped files,
including the extended `Dim_Date` and new `Dim_Month`). "Audit" = the audit report's
published value. "DAX" = what the model's measure expression computes (I read the
expressions; I did not execute DAX).

| KPI | Audit | My recompute | Verdict |
|---|---|---|---|
| Dim_Date rows / range | 6,940 (v1); v3 extends to 2007 | **7,001, 2007-11-01 → 2026-12-31** | ✓ as built |
| Dim_Month rows | — (new) | **230** | ✓ |
| Distinct admitted patients | 37,780 | 37,780 | ✓ exact |
| Total admissions | 66,773 | 66,773 | ✓ exact |
| Total claim payments | $639,260,180 | $639,260,180 | ✓ exact |
| Avg claim payment | $9,573.63 | $9,573.63 | ✓ exact |
| Avg LOS (utilization days) | 5.61 | 5.6129 | ✓ |
| Median LOS | 4 | 4.0 | ✓ |
| Readmission 7d adjusted | 3.20% (2,133/66,686) | 3.1986% | ✓ |
| Readmission 14d adjusted | 5.62% (3,746/66,625) | 5.6225% | ✓ |
| Readmission 30d adjusted | 10.10% (6,713/66,460) | 10.1008% | ✓ |
| Follow-up rate corrected | **30.9% (20,569/66,460)** | numerator 20,569 ✓ | ✓ — see note below |
| Follow-up rate strict | 28.1% (18,673/66,460) | 18,679 (28.11%) | ✓ at 0.1pp — see note |
| Follow-up by year | 36.3% / 32.5% / 18.1% | 36.3% / 32.5% / 18.1% (both consistent methods) | ✓ — see note |
| Follow-up 2008–09 | 34.5% (18,208/52,843) | 18,116/52,843 = 34.46% → 34.5% | ✓ as the DAX computes it |
| Chronic Diabetes | 10.71% vs 9.21% | 10.7054% vs 9.2116% | ✓ exact |
| Chronic CHF | 11.29% vs 8.66% | 11.2945% vs 8.6578% | ✓ exact |
| Chronic COPD | 11.44% vs 9.59% | 11.4368% vs 9.5862% | ✓ exact |
| Admissions missing from Dim_Patient | 818 | 818 | ✓ exact |
| Inventory value | $1,813,120.25 | $1,813,120.25 | ✓ exact |
| SKUs needing reorder | 14 | 14 | ✓ exact |
| SKUs below reorder level | 29 | 29 | ✓ exact |
| SKUs expiring ≤ 90d / value | 9 / $89,036.77 | 9 / $89,036.77 | ✓ exact |
| Stock health | 62 / 24 / 8 / 9 / 3 | 62 / 24 / 8 / 9 / 3 | ✓ exact |
| Drug cost (sample) | $12,220,640 | $12,220,640 | ✓ exact |
| Patient pay (sample) / share | $2,051,590 / 16.79% | $2,051,590 / 16.79% | ✓ exact |
| Avg drug cost / patient (sample) | $200.55 | $200.55 | ✓ exact |
| Pharmacy revenue / cost / margin | $20,030,677.72 / $12,932,980.25 / 35.43% | identical | ✓ exact |
| Stock turns | 7.13 | 7.133 | ✓ |
| Reorder value (30d cover) | $223,887.99 (computed, non-audit) | $223,887.99 | ✓ labelled as computed |
| Duplicate Claim_IDs | 68 | 68 | ✓ exact |
| Zero / negative / $57k-cap payments | 2,160 / 55 / 679 | 2,160 / 55 / 679 | ✓ exact |

**Follow-up denominator note (read the DAX, do not assume):** the corrected measure
divides the `INTERSECT` distinct-keys numerator (20,569) by the **row-based**
`[Eligible Discharges (30d)]` measure (66,460) = 30.95% → **30.9%**, matching the
audit. A denominator of distinct keys (66,197) would give 31.07% — that is *not* what
the DAX does. The same rows-denominator pattern is used in the strict and 2008–09
measures, so all three reproduce the audit figures as documented.

**Strict-rate note:** my recompute gives 18,679 strict keys vs the audit's 18,673 — a
6-key difference from duplicate (`Patient_ID`, `Discharge_Date`) keys (0.009pp); both
round to **28.1%**. Disclosed, immaterial.

**By-year note:** the audit's year numerators count follow-up *rows* (9,983/8,225/2,461)
while the headline counts deduplicated keys (9,918/8,198/2,453). Both consistent
methods reproduce the published rates: rows/rows 36.28%/32.48%/18.07%, deduped/deduped
36.26%/32.46%/18.05% → **36.3%/32.5%/18.1%** either way. An earlier docs draft quoted
36.0%/32.4%/18.0% by mixing deduped numerators with row denominators; that was wrong
and has been corrected in `METHODOLOGY.md` §2.5 and `VALIDATION_REPORT.md`.

## 5. What was NOT checked here

- **Power BI Desktop open / refresh / DAX execution / visual rendering — NOT DONE.**
  No Desktop exists on this machine. First-open checklist is in `BUILD_GUIDE.md` §5–§6
  and `REPORT_BUILD_NOTES.md`; the headline checks on first open are: follow-up 30.9%,
  readmission 30d adjusted 10.10%, SKUs Needing Reorder 14, Orphaned 2007 Admissions 0.
- Report `validate_report.py` and DQ `validate_data.py` were run by their builders; I
  re-verified their *claims* structurally (JSON parse, queryRef resolution, header
  match) and numerically (the §4 recompute), but I did not re-execute their scripts.
- Two `exec` calls in the model builder's session and two in the docs builder's session
  exited non-zero in the runtime record; their nature is not in the record. My
  independent validation found no resulting defect, but the failures themselves are
  unexplained — noted here for completeness.
- No rendered preview images are included in v3 (deliberate: the README states this;
  previews would be static mockups, and this build exists precisely to replace those).

## 6. Data shipped

`HealthcarePowerBI.SemanticModel/data/` — 12 CSVs, flat (11 originals copied verbatim
from v1/v2, md5-identical per the audit; `Dim_Date.csv` extended to 7,001 rows;
`Dim_Month.csv` new, 230 rows). `data/synpuf_raw/` (~618 MB raw sources) is NOT
shipped, per the brief. Total project size ~31 MB.

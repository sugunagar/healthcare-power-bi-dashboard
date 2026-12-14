-- ============================================================================
-- Validation queries — Healthcare Power BI v3
-- The same checks as scripts/validate_data.py, as SQL.
--
-- ENGINE TESTED: DuckDB (Python `duckdb` module, same venv as the
-- validator: ~/workspace/healthcare-disease-analysis/.venv). Tested
-- 2026-11-09 against the audited v1 CSVs and again against the shipped
-- v3 CSVs; headline checks (row counts, duplicate Claim_IDs, claim
-- total, eligible discharges, corrected follow-up numerator) all
-- returned the audit values. Run from the v3 project folder so the
-- relative paths below resolve to
-- HealthcarePowerBI.SemanticModel/data/ (flat layout: all 12 CSVs in
-- one folder, no data/synpuf/ subfolder). With the DuckDB CLI:
--   cd <v3>  &&  duckdb < scripts/validation_queries.sql
-- With Python:  duckdb.sql(open('scripts/validation_queries.sql').read())
-- (or execute the file section by section; each SELECT is independent).
-- To run the same checks against the v1 layout instead, replace the
-- path prefix HealthcarePowerBI.SemanticModel/data/ with data/ for the
-- pharmacy tables and data/synpuf/ for the SynPUF tables.
--
-- Reference numbers: ~/workspace/powerbi-healthcare-v2/audit/AUDIT_REPORT.md
-- (2026-11-09, sections 3 and 6). Every query prints its ACTUAL count;
-- compare it with the "Audit:" comment on the same query. A mismatch
-- means the data changed and docs/VALIDATION_REPORT.md must be updated.
-- Drug-cost figures are a 3.6% PDE sample — label them "(Sample)".
-- Pharmacy expiry checks anchor to Snapshot_Date (2026-11-04), never TODAY().
-- ============================================================================

-- --------------------------------------------------------------------------
-- 1. Row counts. Audit: Dim_Patient 112,754; Fact_Admissions 66,773;
--    Dim_Hospital 2,675; Fact_FollowUp 54,507; Fact_Prescriptions 200,000;
--    Fact_DrugCost_Monthly 36; Fact_Inventory 106; Fact_Sales_Monthly 1,272;
--    Dim_Medication 106; Dim_Supplier 8; Dim_Date 6,940 in v1
--    (2008-01-01 -> 2026-12-31) and 7,001 in v3 (2007-11-01 -> 2026-12-31).
-- --------------------------------------------------------------------------
SELECT 'rows_Dim_Patient' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Patient.csv', header=true);
SELECT 'rows_Fact_Admissions' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'rows_Dim_Hospital' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Hospital.csv', header=true);
SELECT 'rows_Fact_FollowUp' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_FollowUp.csv', header=true);
SELECT 'rows_Fact_Prescriptions' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Prescriptions.csv', header=true);
SELECT 'rows_Fact_DrugCost_Monthly' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_DrugCost_Monthly.csv', header=true);
SELECT 'rows_Fact_Inventory' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Inventory.csv', header=true);
SELECT 'rows_Fact_Sales_Monthly' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Sales_Monthly.csv', header=true);
SELECT 'rows_Dim_Medication' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Medication.csv', header=true);
SELECT 'rows_Dim_Supplier' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Supplier.csv', header=true);
SELECT 'rows_Dim_Date' AS check_id, COUNT(*) AS actual,
       MIN(Date) AS min_date, MAX(Date) AS max_date
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Date.csv', header=true);
-- Dim_Month (v3 addition): expect one row per calendar month in the
-- Dim_Date range (230 months for 2007-11 -> 2026-12). The file ships in
-- HealthcarePowerBI.SemanticModel/data/ (flat layout, key column
-- Year_Month). Audit: no v1 value.
SELECT 'rows_Dim_Month' AS check_id, COUNT(*) AS actual FROM read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Month.csv', header=true);

-- --------------------------------------------------------------------------
-- 2. Duplicates. Audit: 68 duplicate Claim_IDs; 160 duplicate
--    (Patient_ID, Admit_Date) pairs; 264 duplicate (Patient_ID,
--    Discharge_Date) keys in Fact_Admissions; 236 in Fact_FollowUp;
--    0 in Dim_Patient, Dim_Hospital, Fact_Inventory, Fact_Sales_Monthly,
--    Dim_Date.
--    NOTE: duplicate counts use the audit's convention — extra rows beyond
--    the first occurrence (SUM(n-1) over keys appearing more than once),
--    NOT the number of duplicate keys. That is why the discharge-key
--    queries use SUM(n - 1): one (Patient_ID, Discharge_Date) key in
--    Fact_Admissions appears 3 times, so there are 263 duplicate keys
--    but 264 extra rows.
-- --------------------------------------------------------------------------
SELECT 'dup_claim_id' AS check_id,
       COUNT(*) - COUNT(DISTINCT Claim_ID) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);

SELECT 'dup_patient_admit' AS check_id, SUM(n - 1) AS actual FROM (
    SELECT Patient_ID, Admit_Date, COUNT(*) AS n
    FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true)
    GROUP BY ALL HAVING COUNT(*) > 1
);
SELECT 'dup_patient_discharge_adm' AS check_id, SUM(n - 1) AS actual FROM (
    SELECT Patient_ID, Discharge_Date, COUNT(*) AS n
    FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true)
    GROUP BY ALL HAVING COUNT(*) > 1
);
SELECT 'dup_patient_discharge_fu' AS check_id, SUM(n - 1) AS actual FROM (
    SELECT Patient_ID, Discharge_Date, COUNT(*) AS n
    FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_FollowUp.csv', header=true)
    GROUP BY ALL HAVING COUNT(*) > 1
);
-- Show the duplicate Claim_IDs themselves (audit example: Claim_ID
-- 196011176996883 appears twice with different providers/payments).
SELECT 'dup_claim_id_detail' AS check_id, Claim_ID, COUNT(*) AS rows_for_id
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true)
GROUP BY ALL HAVING COUNT(*) > 1 ORDER BY Claim_ID LIMIT 10;

-- --------------------------------------------------------------------------
-- 3. Missing values. Audit: only Fact_Admissions has any NULLs —
--    Primary_Diagnosis 95 (99.86% complete), Admitting_Diagnosis 599
--    (99.10% complete), Days_To_Next_Admission 37,780 NULL (structural:
--    last admission per patient). Every other table: 0 NULLs.
-- --------------------------------------------------------------------------
SELECT 'missing_primary_dx' AS check_id,
       COUNT(*) FILTER (WHERE Primary_Diagnosis IS NULL) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'missing_admitting_dx' AS check_id,
       COUNT(*) FILTER (WHERE Admitting_Diagnosis IS NULL) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'null_days_to_next' AS check_id,
       COUNT(*) FILTER (WHERE Days_To_Next_Admission IS NULL) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
-- Completeness per column, all tables (0 expected everywhere except the
-- three Fact_Admissions columns above).
SELECT 'completeness_Dim_Patient' AS check_id,
       COUNT(*) FILTER (WHERE Patient_ID IS NULL) AS null_patient_id,
       COUNT(*) FILTER (WHERE Sex IS NULL) AS null_sex,
       COUNT(*) FILTER (WHERE Birth_Year IS NULL) AS null_birth_year
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Patient.csv', header=true);
SELECT 'completeness_Fact_Prescriptions' AS check_id,
       COUNT(*) FILTER (WHERE Qty_Dispensed IS NULL) AS null_qty,
       COUNT(*) FILTER (WHERE Days_Supply IS NULL) AS null_days_supply,
       COUNT(*) FILTER (WHERE Total_Drug_Cost IS NULL) AS null_cost
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Prescriptions.csv', header=true);

-- --------------------------------------------------------------------------
-- 4. Invalid dates and values. Audit: Discharge < Admit 0; LOS < 0: 0;
--    LOS = 0: 2,266; LOS != calendar days: 3,596 (LOS is utilization days,
--    CLM_UTLZTN_DAY_CNT); Claim_Payment <= 0: 2,215 (2,160 exactly $0,
--    55 negative, min -$8,000); Claim_Payment = $57,000: 679 (top-coded);
--    Admit_Date outside v1 Dim_Date range: 226 (0 in v3, once Dim_Date
--    starts 2007-11-01); FollowUp_Date <= Discharge_Date: 0;
--    Days_To_FollowUp > 90: 16,157 (max 970; v1 prep enforced no cap).
-- --------------------------------------------------------------------------
SELECT 'discharge_before_admit' AS check_id,
       COUNT(*) FILTER (WHERE CAST(Discharge_Date AS DATE) < CAST(Admit_Date AS DATE)) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'los_zero' AS check_id,
       COUNT(*) FILTER (WHERE LOS_Days = 0) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'los_ne_calendar' AS check_id,
       COUNT(*) FILTER (WHERE LOS_Days <> date_diff('day', CAST(Admit_Date AS DATE), CAST(Discharge_Date AS DATE))) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'payments_le_zero' AS check_id,
       COUNT(*) FILTER (WHERE Claim_Payment <= 0) AS actual,
       COUNT(*) FILTER (WHERE Claim_Payment = 0) AS exactly_zero,
       COUNT(*) FILTER (WHERE Claim_Payment < 0) AS negative,
       MIN(Claim_Payment) AS min_payment
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'payments_at_cap_57000' AS check_id,
       COUNT(*) FILTER (WHERE Claim_Payment = 57000) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'admit_outside_dim_date' AS check_id, COUNT(*) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true) AS a
WHERE CAST(a.Admit_Date AS DATE) < (SELECT MIN(CAST(Date AS DATE)) FROM read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Date.csv', header=true))
   OR CAST(a.Admit_Date AS DATE) > (SELECT MAX(CAST(Date AS DATE)) FROM read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Date.csv', header=true));
SELECT 'fu_days_gt_90' AS check_id,
       COUNT(*) FILTER (WHERE Days_To_FollowUp > 90) AS actual,
       AVG(Days_To_FollowUp) AS mean_days,
       MEDIAN(Days_To_FollowUp) AS median_days,
       MAX(Days_To_FollowUp) AS max_days
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_FollowUp.csv', header=true);

-- --------------------------------------------------------------------------
-- 5. Referential integrity. Audit: admissions with Patient_ID not in
--    Dim_Patient: 818 rows / 482 patients; follow-ups: 602 rows;
--    prescriptions: 2,063 rows / 1,013 patients; sales/inventory vs
--    Dim_Medication: 0; inventory suppliers: 0; follow-up keys with no
--    matching admission: 0.
-- --------------------------------------------------------------------------
SELECT 'ri_adm_patient' AS check_id, COUNT(*) AS actual_rows,
       COUNT(DISTINCT a.Patient_ID) AS distinct_patients
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true) AS a
LEFT JOIN read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Patient.csv', header=true) AS p
  ON a.Patient_ID = p.Patient_ID
WHERE p.Patient_ID IS NULL;
SELECT 'ri_fu_patient' AS check_id, COUNT(*) AS actual_rows
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_FollowUp.csv', header=true) AS f
LEFT JOIN read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Patient.csv', header=true) AS p
  ON f.Patient_ID = p.Patient_ID
WHERE p.Patient_ID IS NULL;
SELECT 'ri_rx_patient' AS check_id, COUNT(*) AS actual_rows,
       COUNT(DISTINCT r.Patient_ID) AS distinct_patients
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Prescriptions.csv', header=true) AS r
LEFT JOIN read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Patient.csv', header=true) AS p
  ON r.Patient_ID = p.Patient_ID
WHERE p.Patient_ID IS NULL;
SELECT 'ri_sales_med' AS check_id, COUNT(*) AS actual_rows
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Sales_Monthly.csv', header=true) AS s
LEFT JOIN read_csv('HealthcarePowerBI.SemanticModel/data/Dim_Medication.csv', header=true) AS m
  ON s.Medication_ID = m.Medication_ID
WHERE m.Medication_ID IS NULL;
SELECT 'ri_fu_keys_in_adm' AS check_id, COUNT(*) AS actual_keys
FROM (
    SELECT DISTINCT Patient_ID, Discharge_Date FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_FollowUp.csv', header=true)
    EXCEPT
    SELECT DISTINCT Patient_ID, Discharge_Date FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true)
);

-- --------------------------------------------------------------------------
-- 6. Financial reconciliation. Audit: claim total $639,260,180; avg claim
--    $9,573.63; avg per admitted patient $16,920.60; Total Drug Cost
--    (Sample) $12,220,640; Patient Pay (Sample) $2,051,590; inventory
--    value $1,813,120.25; pharmacy revenue $20,030,677.72; pharmacy cost
--    $12,932,980.25; Fact_DrugCost_Monthly minus Fact_Prescriptions
--    aggregates: exactly $0.00 (redundant table).
-- --------------------------------------------------------------------------
SELECT 'recon_claim_total' AS check_id,
       ROUND(SUM(Claim_Payment), 2) AS actual,
       ROUND(AVG(Claim_Payment), 2) AS avg_claim,
       COUNT(DISTINCT Patient_ID) AS distinct_admitted_patients
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'recon_drug_totals_sample' AS check_id,
       ROUND(SUM(Total_Drug_Cost), 2) AS total_drug_cost_sample,
       ROUND(SUM(Patient_Pay), 2) AS patient_pay_sample,
       COUNT(DISTINCT Patient_ID) AS distinct_sampled_patients
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Prescriptions.csv', header=true);
SELECT 'recon_dcm_vs_rx' AS check_id,
       (SELECT SUM(Fills) FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_DrugCost_Monthly.csv', header=true))
         - (SELECT COUNT(*) FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Prescriptions.csv', header=true)) AS fills_diff,
       ROUND((SELECT SUM(Total_Cost) FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_DrugCost_Monthly.csv', header=true))
         - (SELECT SUM(Total_Drug_Cost) FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Prescriptions.csv', header=true)), 2) AS cost_diff,
       ROUND((SELECT SUM(Patient_Pay) FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_DrugCost_Monthly.csv', header=true))
         - (SELECT SUM(Patient_Pay) FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Prescriptions.csv', header=true)), 2) AS pay_diff;
SELECT 'recon_inventory_value' AS check_id,
       ROUND(SUM(Current_Stock * Unit_Cost), 2) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Inventory.csv', header=true);
SELECT 'recon_pharmacy_sales' AS check_id,
       ROUND(SUM(Revenue), 2) AS revenue,
       ROUND(SUM(Cost), 2) AS cost
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Sales_Monthly.csv', header=true);

-- --------------------------------------------------------------------------
-- 7. Readmissions — naive vs censoring-adjusted. Audit: naive 30d 10.05%
--    (6,713/66,773); adjusted 7d 3.20% (2,133/66,686), 14d 5.62%
--    (3,746/66,625), 30d 10.10% (6,713/66,460). Negative gaps: 1,875;
--    zero-day gaps: 290. Max Discharge_Date = 2010-12-31.
-- --------------------------------------------------------------------------
SELECT 'readm_negative_gaps' AS check_id,
       COUNT(*) FILTER (WHERE Days_To_Next_Admission < 0) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'readm_zero_gaps' AS check_id,
       COUNT(*) FILTER (WHERE Days_To_Next_Admission = 0) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true);
SELECT 'readm_adjusted' AS check_id, window_days,
       COUNT(*) FILTER (WHERE Days_To_Next_Admission >= 0
                        AND Days_To_Next_Admission <= window_days) AS numerator,
       COUNT(*) AS eligible_denominator,
       ROUND(100.0 * COUNT(*) FILTER (WHERE Days_To_Next_Admission >= 0
                        AND Days_To_Next_Admission <= window_days) / COUNT(*), 2) AS rate_pct
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true),
     (VALUES (7), (14), (30)) AS w(window_days)
WHERE CAST(Discharge_Date AS DATE) <= DATE '2010-12-31' - (window_days::INTEGER * INTERVAL 1 DAY)
GROUP BY window_days ORDER BY window_days;

-- --------------------------------------------------------------------------
-- 8. Corrected 30-day follow-up rate (audit section 4). Eligible
--    discharges: Discharge_Date <= 2010-12-01 (max discharge 2010-12-31
--    minus 30 days). Audit: eligible 66,460; numerator 20,569;
--    corrected rate 30.9% (exact 30.95%). Old (wrong) rate 37.95%
--    = 20,683 / 54,507 (denominator = only discharges with any later visit).
-- --------------------------------------------------------------------------
SELECT 'fu_eligible_discharges' AS check_id, COUNT(*) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true)
WHERE CAST(Discharge_Date AS DATE) <= DATE '2010-12-01';
SELECT 'fu_corrected_numerator' AS check_id, COUNT(*) AS actual
FROM (
    SELECT DISTINCT Patient_ID, Discharge_Date
    FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_FollowUp.csv', header=true)
    WHERE FollowUp_Within_30d = 1
    INTERSECT
    SELECT DISTINCT Patient_ID, Discharge_Date
    FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true)
    WHERE CAST(Discharge_Date AS DATE) <= DATE '2010-12-01'
);
SELECT 'fu_naive_rate_check' AS check_id,
       COUNT(*) FILTER (WHERE FollowUp_Within_30d = 1) AS within_30d_rows,
       COUNT(*) AS followup_rows,
       ROUND(100.0 * COUNT(*) FILTER (WHERE FollowUp_Within_30d = 1) / COUNT(*), 2) AS naive_rate_pct
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_FollowUp.csv', header=true);

-- --------------------------------------------------------------------------
-- 9. Inventory anomalies. Audit (snapshot 2026-11-04): SKUs Needing
--    Reorder (DaysOfStock < 7 and stock > 0) 14 — NOT 4; Below Reorder
--    Level 29; expiring <= 90d 9 SKUs, $89,036.77 at risk (one of the 9,
--    Zinc 50mg, is a stockout: $0); stock health 62/24/8/9/3;
--    inventory value $1,813,120.25; stockouts 3; negative stock 0;
--    zero Avg_Daily_Sales 0; already expired 0.
-- --------------------------------------------------------------------------
SELECT 'inv_needing_reorder' AS check_id, COUNT(*) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Inventory.csv', header=true)
WHERE Current_Stock / Avg_Daily_Sales < 7 AND Current_Stock > 0;
SELECT 'inv_below_reorder' AS check_id,
       COUNT(*) FILTER (WHERE Current_Stock < Reorder_Level) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Inventory.csv', header=true);
SELECT 'inv_expiring_90d' AS check_id,
       COUNT(*) FILTER (WHERE date_diff('day', CAST(Snapshot_Date AS DATE), CAST(Expiry_Date AS DATE)) <= 90) AS skus,
       ROUND(SUM(CASE WHEN date_diff('day', CAST(Snapshot_Date AS DATE), CAST(Expiry_Date AS DATE)) <= 90
                      THEN Current_Stock * Unit_Cost ELSE 0 END), 2) AS value_at_risk
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Inventory.csv', header=true);
SELECT 'inv_stock_health' AS check_id,
       CASE WHEN Current_Stock = 0 THEN 'Stockout'
            WHEN date_diff('day', CAST(Snapshot_Date AS DATE), CAST(Expiry_Date AS DATE)) <= 90 THEN 'Expiring Soon'
            WHEN Current_Stock / Avg_Daily_Sales < 14 THEN 'Low Stock'
            WHEN Current_Stock / Avg_Daily_Sales > 90 THEN 'Slow Moving'
            ELSE 'Healthy' END AS status,
       COUNT(*) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Inventory.csv', header=true)
GROUP BY ALL ORDER BY status;

-- --------------------------------------------------------------------------
-- 10. PDE sampling and 2010 coverage. Audit: prescriptions are a 3.6%
--     sample (200,000 / 5,552,421 raw PDE rows); implied population drug
--     cost ~$339M (estimate only). Rx by year 2008: 71,751; 2009: 77,839;
--     2010: 50,410. Dec 2010 admissions: 257.
-- --------------------------------------------------------------------------
SELECT 'rx_by_year' AS check_id,
       EXTRACT(YEAR FROM CAST(Service_Date AS DATE)) AS year,
       COUNT(*) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Prescriptions.csv', header=true)
GROUP BY ALL ORDER BY year;
SELECT 'adm_dec2010' AS check_id, COUNT(*) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true)
WHERE EXTRACT(YEAR FROM CAST(Admit_Date AS DATE)) = 2010
  AND EXTRACT(MONTH FROM CAST(Admit_Date AS DATE)) = 12;
SELECT 'adm_by_year' AS check_id,
       EXTRACT(YEAR FROM CAST(Admit_Date AS DATE)) AS year,
       COUNT(*) AS actual
FROM read_csv('HealthcarePowerBI.SemanticModel/data/Fact_Admissions.csv', header=true)
GROUP BY ALL ORDER BY year;

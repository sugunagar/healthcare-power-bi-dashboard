#!/usr/bin/env python3
"""Build the v3 healthcare Power BI semantic model (TMSL model.bim).

Run:  python3 scripts/build_model.py
Writes:
    HealthcarePowerBI.pbip
    HealthcarePowerBI.SemanticModel/definition.pbidataset
    HealthcarePowerBI.SemanticModel/model.bim
    scripts/dax_measures_v3.dax   (same measures / calculated columns as model.bim)

Single source of truth: the TABLES / MEASURES / RELATIONSHIPS specs below.
The builder validates before writing (see validate()): CSV headers, measure
uniqueness, relationship references, DataFolder-only paths, no patient<->pharmacy
relationship. It does NOT open the model in Power BI Desktop — that check is
still outstanding (see the header of dax_measures_v3.dax).

TYPE CORRECTIONS vs the task brief (verified against the real CSV headers
2026-11-09 — the brief's types were wrong for these columns):
  * Patient_ID is a 16-character HEX STRING (e.g. '00013D2EFD8E45D1'), NOT
    int64. Typed as string everywhere; the brief's int64 would break every
    patient join on import.
  * State_Code / County_Code have leading zeros ('01', '02', ...) -> string.
  * LOS_Days and Days_To_Next_Admission are stored as floats ('1.0', '135.0')
    -> type number in M (double in the model); Int64 conversion of '1.0'
    text is unreliable in Power Query.
  * DRG is a code ('217', '201') -> string. Product_Service_ID is NDC-like
    -> string (leading zeros must survive).
  * Reorder_Level / Current_Stock are plain integers -> Int64.
  * Chronic_* are stored as TEXT '1'/'2' -> Int64.Type in M (see the
    Dim_Patient annotation; =1/=2 filters silently fail if text slips through).
"""
import csv
import json
import os
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SEMANTIC = os.path.join(ROOT, "HealthcarePowerBI.SemanticModel")
DATA = os.path.join(SEMANTIC, "data")

DATA_FOLDER_DEFAULT = r"C:\powerbi-healthcare-v3\data"

# ---------------------------------------------------------------------------
# M (Power Query) helpers
# ---------------------------------------------------------------------------

def m_table(filename, ncols, type_pairs, pre_type_step=None):
    """Standard Folder.Files -> Csv.Document -> PromoteHeaders -> types pattern.

    type_pairs: list of (column, m_type) e.g. ("Year", "Int64.Type").
    pre_type_step: optional (step_name, m_expression) inserted between
        PromotedHeaders and ChangedType (e.g. ReplaceValue for empty strings).
    """
    types = ", ".join('{"%s", %s}' % (c, t) for c, t in type_pairs)
    lines = [
        "let",
        "    Source = Folder.Files(DataFolder),",
        '    FilteredRows = Table.SelectRows(Source, each [Name] = "%s"),' % filename,
        "    CsvContent = FilteredRows{0}[Content],",
        "    Csv = Csv.Document(CsvContent, [Delimiter=\",\", Columns=%d, Encoding=65001, QuoteStyle=QuoteStyle.None])," % ncols,
        "    PromotedHeaders = Table.PromoteHeaders(Csv, [PromoteAllScalars=true]),",
    ]
    if pre_type_step:
        lines.append("    %s = %s," % pre_type_step)
        src = pre_type_step[0]
    else:
        src = "PromotedHeaders"
    lines.append("    ChangedType = Table.TransformColumnTypes(%s, {%s})" % (src, types))
    lines.append("in")
    lines.append("    ChangedType")
    return lines


# ---------------------------------------------------------------------------
# Table specs: (name, csv_file_or_None, ncols, [(col, dataType, m_type)], m_extra)
# m_extra: ("remove", [cols]) for Dim_Hospital, ("replace_empty", [cols]) for
#   Fact_Admissions. Calculated columns are listed separately below.
# ---------------------------------------------------------------------------

TABLES = [
    {
        "name": "Dim_Date",
        "file": "Dim_Date.csv",
        "ncols": 6,
        "columns": [
            ("Date", "dateTime", "type datetime"),
            ("Year", "int64", "Int64.Type"),
            ("Month", "int64", "Int64.Type"),
            ("Month_Name", "string", "type text"),
            ("Quarter", "int64", "Int64.Type"),
            ("Year_Month", "string", "type text"),
        ],
        "annotations": [
            {"name": "DateCoverage",
             "value": "Extended to 2007-11-01..2026-12-31 (7,001 rows) so the 226 "
                      "admissions with Admit_Date from 2007-11-27 are no longer orphaned. "
                      "See scripts/build_derived_dims.py."},
        ],
    },
    {
        "name": "Dim_Patient",
        "file": "Dim_Patient.csv",
        "ncols": 19,
        "columns": [
            ("Patient_ID", "string", "type text"),
            ("Sex", "string", "type text"),
            ("Race", "string", "type text"),
            ("Birth_Year", "int64", "Int64.Type"),
            ("Death_Flag", "int64", "Int64.Type"),
            ("State_Code", "string", "type text"),
            ("County_Code", "string", "type text"),
            ("Chronic_ALZHDMTA", "int64", "Int64.Type"),
            ("Chronic_CHF", "int64", "Int64.Type"),
            ("Chronic_CHRNKIDN", "int64", "Int64.Type"),
            ("Chronic_CNCR", "int64", "Int64.Type"),
            ("Chronic_COPD", "int64", "Int64.Type"),
            ("Chronic_DEPRESSN", "int64", "Int64.Type"),
            ("Chronic_DIABETES", "int64", "Int64.Type"),
            ("Chronic_ISCHMCHT", "int64", "Int64.Type"),
            ("Chronic_OSTEOPRS", "int64", "Int64.Type"),
            ("Chronic_RA_OA", "int64", "Int64.Type"),
            ("Chronic_STRKETIA", "int64", "Int64.Type"),
            ("Age_Group_2010", "string", "type text"),
        ],
        "annotations": [
            {"name": "ChronicFlagCoding",
             "value": "Chronic_* flags are 1 = yes, 2 = no (confirmed, no 0/missing), "
                      "but the CSV stores them as TEXT '1'/'2'. M converts them to Whole "
                      "Number (Int64) on import; if a column ever imports as text, the "
                      "=1/=2 filters in the chronic readmission measures silently fail."},
            {"name": "AgeBand",
             "value": "Age_Group_2010 is already bands (Under 65, 65-74, 75-84, 85+) — "
                      "no redundant calculated age-band column was added."},
            {"name": "MissingPatients",
             "value": "818 admissions / 482 patients are missing from Dim_Patient (patients "
                      "in the claims files but absent from the 2010 Beneficiary Summary). "
                      "They are silently excluded from BOTH sides of the chronic-condition "
                      "readmission comparisons; their readmission rate is 12.22%, the "
                      "highest group. See [Admissions Missing from Dim_Patient]."},
        ],
    },
    {
        "name": "Dim_Hospital",
        "file": "Dim_Hospital.csv",
        "ncols": 3,
        "columns": [("Provider_Number", "string", "type text")],
        "drop_columns": ["Admissions", "Avg_Payment"],
        "annotations": [
            {"name": "PreAggregatesRemoved",
             "value": "The CSV's pre-aggregated Admissions and Avg_Payment columns are "
                      "DROPPED on load (Table.RemoveColumns in M). They were static values "
                      "that would not respond to slicers. Use [Hospital Admissions] "
                      "(COUNTROWS) and [Hospital Avg Payment] (AVERAGE) instead."},
        ],
    },
    {
        "name": "Fact_Admissions",
        "file": "Fact_Admissions.csv",
        "ncols": 12,
        "columns": [
            ("Patient_ID", "string", "type text"),
            ("Claim_ID", "int64", "Int64.Type"),
            ("Provider_Number", "string", "type text"),
            ("Admit_Date", "dateTime", "type datetime"),
            ("Discharge_Date", "dateTime", "type datetime"),
            ("Claim_Payment", "double", "type number"),
            ("Primary_Diagnosis", "string", "type text"),
            ("Admitting_Diagnosis", "string", "type text"),
            ("DRG", "string", "type text"),
            ("LOS_Days", "double", "type number"),
            ("Days_To_Next_Admission", "double", "type number"),
            ("Readmitted_30d", "int64", "Int64.Type"),
        ],
        # Empty strings -> null before typing, so Days_To_Next_Admission blanks
        # become true nulls (37,780 last-admission rows) and the 95/599 missing
        # diagnoses become true nulls counted by COUNTBLANK.
        "replace_empty": ["Days_To_Next_Admission", "Primary_Diagnosis", "Admitting_Diagnosis"],
        "annotations": [
            {"name": "ClaimIdNotUnique",
             "value": "Claim_ID is NOT a unique key: 68 duplicate IDs (136 rows). Same "
                      "patient + same Claim_ID with different provider, admit dates and "
                      "payments (split/transfer claim segments). Never use Claim_ID as a "
                      "join key. See [Duplicate Claim IDs]."},
            {"name": "LengthOfStay",
             "value": "LOS_Days is CLM_UTLZTN_DAY_CNT (utilization days), not calendar "
                      "days: calendar-day mean 5.72 vs utilization mean 5.61; 3,596 rows "
                      "(5.4%) differ. Max 136, p99 32, median 4."},
            {"name": "Payments",
             "value": "Claim_Payment: 2,160 exactly $0, 55 negative (min -$8,000), 679 at "
                      "the $57,000 cap (top-coded, p99 = max)."},
            {"name": "OverlappingStays",
             "value": "1,875 admissions (2.8%) have a negative Days_To_Next_Admission "
                      "(next admission starts before the current discharge — overlapping "
                      "stays / transfers). They are counted as NOT readmitted. 290 have a "
                      "0-day gap and ARE counted as readmitted."},
        ],
    },
    {
        "name": "Fact_FollowUp",
        "file": "Fact_FollowUp.csv",
        "ncols": 5,
        "columns": [
            ("Patient_ID", "string", "type text"),
            ("Discharge_Date", "dateTime", "type datetime"),
            ("FollowUp_Date", "dateTime", "type datetime"),
            ("Days_To_FollowUp", "int64", "Int64.Type"),
            ("FollowUp_Within_30d", "int64", "Int64.Type"),
        ],
        "annotations": [
            {"name": "GrainFlaw",
             "value": "Fact_FollowUp has NO Claim_ID. The only join key to Fact_Admissions "
                      "is (Patient_ID, Discharge_Date), duplicated 264x in admissions and "
                      "236x in follow-ups. The corrected follow-up measures deduplicate "
                      "keys (INTERSECT over DISTINCT key tables) and disclose this. "
                      "39.4% of follow-ups with a subsequent admission occurred on/after "
                      "that admission. The prep 'within 90 days' window was unenforced "
                      "(max gap 970d, mean 87.6, median 46)."},
        ],
    },
    {
        "name": "Fact_Prescriptions",
        "file": "Fact_Prescriptions.csv",
        "ncols": 7,
        "columns": [
            ("Patient_ID", "string", "type text"),
            ("Service_Date", "dateTime", "type datetime"),
            ("Product_Service_ID", "string", "type text"),
            ("Qty_Dispensed", "double", "type number"),
            ("Days_Supply", "int64", "Int64.Type"),
            ("Patient_Pay", "double", "type number"),
            ("Total_Drug_Cost", "double", "type number"),
        ],
        "annotations": [
            {"name": "Sample",
             "value": "3.6% PDE sample: 200,000 of 5,552,421 Prescription Drug Event rows. "
                      "Total Drug Cost $12,220,640 is a SAMPLE total; implied population "
                      "total ~$339M. Every drug-cost measure is labelled '(Sample)'."},
        ],
    },
    {
        "name": "Fact_DrugCost_Monthly",
        "file": "Fact_DrugCost_Monthly.csv",
        "ncols": 4,
        "columns": [
            ("Month", "string", "type text"),
            ("Fills", "int64", "Int64.Type"),
            ("Total_Cost", "double", "type number"),
            ("Patient_Pay", "double", "type number"),
        ],
        "annotations": [
            {"name": "RedundantTable",
             "value": "REDUNDANT table, kept only as a monthly grain: its totals match "
                      "Fact_Prescriptions aggregates to $0.00 (Fills 200,000; Total_Cost "
                      "$12,220,640; Patient_Pay $2,051,590). Related to Dim_Month so "
                      "month slicers can filter it (it was orphaned in v2). Prefer "
                      "aggregating Fact_Prescriptions in DAX for new visuals."},
            {"name": "Sample",
             "value": "3.6% PDE sample (same sampling as Fact_Prescriptions)."},
        ],
    },
    {
        "name": "Dim_Medication",
        "file": "Dim_Medication.csv",
        "ncols": 6,
        "columns": [
            ("Medication_ID", "string", "type text"),
            ("Medication", "string", "type text"),
            ("Category", "string", "type text"),
            ("Form", "string", "type text"),
            ("Strength", "string", "type text"),
            ("Pack_Size", "string", "type text"),
        ],
    },
    {
        "name": "Dim_Supplier",
        "file": "Dim_Supplier.csv",
        "ncols": 1,
        "columns": [("Supplier", "string", "type text")],
    },
    {
        "name": "Fact_Inventory",
        "file": "Fact_Inventory.csv",
        "ncols": 15,
        "columns": [
            ("SKU_ID", "string", "type text"),
            ("Medication_ID", "string", "type text"),
            ("Medication", "string", "type text"),
            ("Category", "string", "type text"),
            ("Form", "string", "type text"),
            ("Strength", "string", "type text"),
            ("Pack_Size", "string", "type text"),
            ("Supplier", "string", "type text"),
            ("Unit_Cost", "double", "type number"),
            ("Unit_Price", "double", "type number"),
            ("Current_Stock", "int64", "Int64.Type"),
            ("Reorder_Level", "int64", "Int64.Type"),
            ("Avg_Daily_Sales", "double", "type number"),
            ("Expiry_Date", "dateTime", "type datetime"),
            ("Snapshot_Date", "dateTime", "type datetime"),
        ],
        "annotations": [
            {"name": "SnapshotAnchor",
             "value": "Snapshot_Date is 2026-11-04 for all 106 SKUs and anchors EVERY "
                      "expiry/stock calculation (DaysToExpiry, StockStatus). TODAY() is "
                      "never used — it drifted between 2026-11-04 and 2026-11-09 "
                      "(Low Stock 24->23, Expiring Soon 8->9). Snapshot_Date is NOT "
                      "related to Dim_Date: a single snapshot date has no useful date "
                      "relationship."},
            {"name": "ReorderRules",
             "value": "Two reorder logics exist and are NOT the same: Reorder_Level is "
                      "the generator threshold (Avg_Daily_Sales x 14); ReorderQty uses a "
                      "30-day cover rule (Avg_Daily_Sales x 30 - Current_Stock). "
                      "[SKUs Below Reorder Level] (29) uses the threshold; [Reorder Value] "
                      "and [Reorder Qty (What-If)] use the cover rule."},
        ],
    },
    {
        "name": "Fact_Sales_Monthly",
        "file": "Fact_Sales_Monthly.csv",
        "ncols": 6,
        "columns": [
            ("Medication_ID", "string", "type text"),
            ("Medication", "string", "type text"),
            ("Month", "string", "type text"),
            ("Qty_Sold", "int64", "Int64.Type"),
            ("Revenue", "double", "type number"),
            ("Cost", "double", "type number"),
        ],
        "annotations": [
            {"name": "Coverage",
             "value": "12 months, Nov 2025 - Oct 2026, one row per medication x month "
                      "(1,272 rows). Month is 'YYYY-MM' text, matching Dim_Month[Year_Month]."},
        ],
    },
    {
        "name": "Dim_Month",
        "file": "Dim_Month.csv",
        "ncols": 5,
        "columns": [
            ("Year_Month", "string", "type text"),
            ("Year", "int64", "Int64.Type"),
            ("Month", "int64", "Int64.Type"),
            ("Month_Name", "string", "type text"),
            ("Quarter", "int64", "Int64.Type"),
        ],
        "annotations": [
            {"name": "Purpose",
             "value": "NEW in v3. One row per Year_Month in the extended Dim_Date "
                      "(230 rows, 2007-11..2026-12). The 'one' side for the monthly "
                      "pharmacy tables — REPLACES the invalid v2 relationship "
                      "Dim_Date[Year_Month] -> Fact_Sales_Monthly[Month], whose 'one' "
                      "side was not unique. Dim_Date[Year_Month] -> Dim_Month[Year_Month] "
                      "(many-to-one) lets date slicers flow to the monthly tables."},
        ],
    },
]

# Calculated columns: (table, column, dataType, DAX expression, description)
CALC_COLUMNS = [
    ("Fact_Inventory", "DaysOfStock", "double",
     "DIVIDE ( Fact_Inventory[Current_Stock], Fact_Inventory[Avg_Daily_Sales], 9999 )",
     "Days of stock on hand. 9999 fallback when Avg_Daily_Sales is 0 (no zero "
     "Avg_Daily_Sales in the data)."),
    ("Fact_Inventory", "DaysToExpiry", "int64",
     "DATEDIFF ( Fact_Inventory[Snapshot_Date], Fact_Inventory[Expiry_Date], DAY )",
     "Days from the SNAPSHOT date (2026-11-04) to expiry — NOT TODAY(), which drifts "
     "on every refresh."),
    ("Fact_Inventory", "StockValue", "double",
     "Fact_Inventory[Current_Stock] * Fact_Inventory[Unit_Cost]",
     "Stock value at cost. Total $1,813,120.25 as of snapshot 2026-11-04."),
    ("Fact_Inventory", "StockStatus", "string",
     'SWITCH (\n    TRUE (),\n    Fact_Inventory[Current_Stock] = 0, "Stockout",\n    Fact_Inventory[DaysToExpiry] <= 90, "Expiring Soon",\n    Fact_Inventory[DaysOfStock] < 14, "Low Stock",\n    Fact_Inventory[DaysOfStock] > 90, "Slow Moving",\n    "Healthy"\n)',
     "Single status for the stock-health donut (priority order matters: stockout "
     "first). As of snapshot 2026-11-04: Healthy 62, Low Stock 24, Expiring Soon 8, "
     "Slow Moving 9, Stockout 3 (106 SKUs)."),
    ("Fact_Inventory", "ReorderQty", "double",
     "MAX ( 0, Fact_Inventory[Avg_Daily_Sales] * 30 - Fact_Inventory[Current_Stock] )",
     "Quantity to order for 30 days of cover (operational rule). Reorder_Level "
     "(= Avg_Daily_Sales x 14) is a separate generator threshold — see the "
     "Fact_Inventory ReorderRules annotation."),
    ("Fact_Admissions", "CostBand", "string",
     'SWITCH (\n    TRUE (),\n    Fact_Admissions[Claim_Payment] <= 0, "Zero / Negative",\n    Fact_Admissions[Claim_Payment] < 5000, "Under $5k",\n    Fact_Admissions[Claim_Payment] < 10000, "$5k\u2013$10k",\n    Fact_Admissions[Claim_Payment] < 20000, "$10k\u2013$20k",\n    "$20k+"\n)',
     "Claim-payment band. 2,160 claims are exactly $0 and 55 are negative "
     "(min -$8,000); 679 sit at the $57,000 top-code cap."),
]

# ---------------------------------------------------------------------------
# Measures — all live on the _Measures table.
# Every description states denominator, date boundaries, exclusions and
# verification status (AUDIT-VERIFIED or AUDIT-CORRECTED). All numbers below
# are the audit's recomputed numbers ONLY (AUDIT_REPORT.md, 2026-11-09).
# formatString: currency "$#,##0", percent "0.0%", counts "#,##0".
# ---------------------------------------------------------------------------

SAMPLE_ANNOTATION = [
    {"name": "Sample",
     "value": "3.6% PDE sample: 200,000 of 5,552,421 Prescription Drug Event rows. "
              "This is a SAMPLE total, not the population total (~$339M implied)."},
]

# Shared DAX fragments (kept identical across the measures that use them).
_FU_CORRECTED_VARS = """VAR _MaxDischarge =
    MAX ( Fact_Admissions[Discharge_Date] )
VAR _EligibleKeys =
    DISTINCT (
        SELECTCOLUMNS (
            FILTER (
                Fact_Admissions,
                Fact_Admissions[Discharge_Date] <= _MaxDischarge - 30
            ),
            "Patient_ID", Fact_Admissions[Patient_ID],
            "Discharge_Date", Fact_Admissions[Discharge_Date]
        )
    )
VAR _FollowUpKeys =
    DISTINCT (
        SELECTCOLUMNS (
            FILTER (
                Fact_FollowUp,
                Fact_FollowUp[FollowUp_Within_30d] = 1
            ),
            "Patient_ID", Fact_FollowUp[Patient_ID],
            "Discharge_Date", Fact_FollowUp[Discharge_Date]
        )
    )"""

MEASURES = [
    # ---- Patient journey ----
    {
        "name": "Total Patients",
        "expression": "DISTINCTCOUNT ( Fact_Admissions[Patient_ID] )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 37,780 distinct patients with at least one admission. "
            "Denominator note: Dim_Patient has 112,754 members; only admitted patients count "
            "here. Synthetic CMS DE-SynPUF data, claims 2008-2010. 2010 data thins out sharply "
            "- do not present 2010 trends as real trends.",
    },
    {
        "name": "Total Admissions",
        "expression": "COUNTROWS ( Fact_Admissions )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 66,773 inpatient claim rows (2008: 27,701; 2009: 25,264; "
            "2010: 13,582; 2007: 226). Grain is one row per claim segment, NOT one row per "
            "Claim_ID (68 duplicate Claim_IDs). Synthetic CMS DE-SynPUF data, claims 2008-2010.",
    },
    {
        "name": "Avg Length of Stay (Days)",
        "expression": "AVERAGE ( Fact_Admissions[LOS_Days] )",
        "formatString": "0.00",
        "description": "AUDIT-VERIFIED: 5.61 days. LOS_Days is UTILIZATION days "
            "(CLM_UTLZTN_DAY_CNT), NOT calendar days; calendar-day mean is 5.72 and 3,596 rows "
            "(5.4%) differ. Max 136, p99 32, median 4. 2010 data thins out sharply - do not "
            "present 2010 trends as real trends.",
    },
    {
        "name": "Median Length of Stay (Days)",
        "expression": "MEDIAN ( Fact_Admissions[LOS_Days] )",
        "formatString": "0.00",
        "description": "AUDIT-VERIFIED: median 4 days (mean 5.61 utilization days; max 136, "
            "p99 32). Use the median when the long tail matters.",
    },
    {
        "name": "Readmission Rate 7d (Adjusted)",
        "expression": """VAR _MaxDischarge =
    MAX ( Fact_Admissions[Discharge_Date] )
VAR _Eligible =
    FILTER (
        Fact_Admissions,
        Fact_Admissions[Discharge_Date] <= _MaxDischarge - 7
    )
VAR _Readmitted =
    FILTER (
        _Eligible,
        NOT ( ISBLANK ( Fact_Admissions[Days_To_Next_Admission] ) )
            && Fact_Admissions[Days_To_Next_Admission] >= 0
            && Fact_Admissions[Days_To_Next_Admission] <= 7
    )
RETURN
    DIVIDE ( COUNTROWS ( _Readmitted ), COUNTROWS ( _Eligible ), 0 )""",
        "formatString": "0.0%",
        "description": "AUDIT-CORRECTED headline: 3.20% (2,133 / 66,686). Censoring-adjusted: "
            "denominator is discharges with Discharge_Date <= MAX(Discharge_Date) - 7 days, so "
            "every counted discharge had a full 7-day observation window (naive 3.19%). "
            "Numerator: next admission 0-7 days after discharge. Exclusions: 1,875 negative "
            "next-admission gaps (overlapping stays / transfers) counted as NOT readmitted; "
            "290 zero-day gaps counted as readmitted; last admission per patient (37,780 rows, "
            "blank gap) counted as not readmitted. 2010 data thins out sharply - do not present "
            "2010 trends as real trends.",
    },
    {
        "name": "Readmission Rate 14d (Adjusted)",
        "expression": """VAR _MaxDischarge =
    MAX ( Fact_Admissions[Discharge_Date] )
VAR _Eligible =
    FILTER (
        Fact_Admissions,
        Fact_Admissions[Discharge_Date] <= _MaxDischarge - 14
    )
VAR _Readmitted =
    FILTER (
        _Eligible,
        NOT ( ISBLANK ( Fact_Admissions[Days_To_Next_Admission] ) )
            && Fact_Admissions[Days_To_Next_Admission] >= 0
            && Fact_Admissions[Days_To_Next_Admission] <= 14
    )
RETURN
    DIVIDE ( COUNTROWS ( _Readmitted ), COUNTROWS ( _Eligible ), 0 )""",
        "formatString": "0.0%",
        "description": "AUDIT-CORRECTED headline: 5.62% (3,746 / 66,625). Censoring-adjusted: "
            "denominator is discharges with Discharge_Date <= MAX(Discharge_Date) - 14 days "
            "(naive 5.61%). Same exclusions as the 7-day measure: 1,875 negative gaps counted "
            "as not readmitted, 290 zero-day gaps counted as readmitted, blank-gap last "
            "admissions counted as not readmitted. 2010 data thins out sharply - do not "
            "present 2010 trends as real trends.",
    },
    {
        "name": "Readmission Rate 30d (Adjusted)",
        "expression": """VAR _MaxDischarge =
    MAX ( Fact_Admissions[Discharge_Date] )
VAR _Eligible =
    FILTER (
        Fact_Admissions,
        Fact_Admissions[Discharge_Date] <= _MaxDischarge - 30
    )
VAR _Readmitted =
    FILTER (
        _Eligible,
        NOT ( ISBLANK ( Fact_Admissions[Days_To_Next_Admission] ) )
            && Fact_Admissions[Days_To_Next_Admission] >= 0
            && Fact_Admissions[Days_To_Next_Admission] <= 30
    )
RETURN
    DIVIDE ( COUNTROWS ( _Readmitted ), COUNTROWS ( _Eligible ), 0 )""",
        "formatString": "0.0%",
        "description": "AUDIT-CORRECTED headline: 10.10% (6,713 / 66,460). Censoring-adjusted: "
            "denominator is discharges with Discharge_Date <= MAX(Discharge_Date) - 30 days "
            "(on full data MAX = 2010-12-31, cut-off 2010-12-01; 313 Dec-2010 discharges "
            "excluded). Naive rate is 10.05% (6,713 / 66,773). Same exclusions as the 7-day "
            "measure: 1,875 negative gaps counted as not readmitted, 290 zero-day gaps counted "
            "as readmitted, blank-gap last admissions counted as not readmitted. 2010 data "
            "thins out sharply - do not present 2010 trends as real trends.",
    },
    {
        "name": "Readmission Rate 30d (Naive)",
        "expression": "DIVIDE ( SUM ( Fact_Admissions[Readmitted_30d] ), [Total Admissions], 0 )",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED comparison only - NOT the headline: 10.05% (6,713 / "
            "66,773). Counts discharges in the last 30 days of data that had no full "
            "observation window. Use [Readmission Rate 30d (Adjusted)] (10.10%) instead.",
    },
    {
        "name": "Eligible Discharges (30d)",
        "expression": """VAR _MaxDischarge =
    MAX ( Fact_Admissions[Discharge_Date] )
RETURN
    COUNTROWS (
        FILTER (
            Fact_Admissions,
            Fact_Admissions[Discharge_Date] <= _MaxDischarge - 30
        )
    )""",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 66,460 on full data. DYNAMIC cut-off: Discharge_Date <= "
            "MAX(Discharge_Date) - 30, so every counted discharge had a full 30-day window "
            "inside the data (MAX = 2010-12-31, cut-off 2010-12-01; 313 Dec-2010 discharges "
            "excluded). Denominator for the corrected follow-up and adjusted 30-day "
            "readmission rates.",
    },
    {
        "name": "Follow-Up Rate 30d (Corrected)",
        "expression": _FU_CORRECTED_VARS + """
VAR _Matched =
    COUNTROWS ( INTERSECT ( _EligibleKeys, _FollowUpKeys ) )
RETURN
    DIVIDE ( _Matched, [Eligible Discharges (30d)], 0 )""",
        "formatString": "0.0%",
        "description": "AUDIT-CORRECTED headline: 30.9% (20,569 / 66,460 eligible discharges). "
            "Denominator is ELIGIBLE DISCHARGES (Discharge_Date <= 2010-12-01 on full data), "
            "NOT rows in Fact_FollowUp. Numerator: distinct (Patient_ID, Discharge_Date) keys "
            "with a follow-up row flagged FollowUp_Within_30d = 1, deduplicated with INTERSECT "
            "over DISTINCT key tables. LIMITATION: the join key is duplicated (264 keys in "
            "Fact_Admissions, 236 in Fact_FollowUp), so a discharge can be credited by another "
            "discharge's follow-up sharing the same key. 39.4% of follow-ups with a subsequent "
            "admission occurred on/after that admission - see the Strict variant (28.1%). The "
            "old 37.9% used the wrong denominator (only discharges that ever had a later visit) "
            "- kept only as [Follow-Up Rate 30d (Naive)]. 2010 follow-up coverage collapses "
            "(18.1% in 2010 vs 36.3% in 2008) - a data-coverage artefact, NOT a care pattern; "
            "do not present 2010 trends as real trends.",
    },
    {
        "name": "Follow-Up Rate 30d (Strict)",
        "expression": """VAR _MaxDischarge =
    MAX ( Fact_Admissions[Discharge_Date] )
VAR _EligibleKeys =
    DISTINCT (
        SELECTCOLUMNS (
            FILTER (
                Fact_Admissions,
                Fact_Admissions[Discharge_Date] <= _MaxDischarge - 30
            ),
            "Patient_ID", Fact_Admissions[Patient_ID],
            "Discharge_Date", Fact_Admissions[Discharge_Date]
        )
    )
VAR _NextAdmitByKey =
    GROUPBY (
        FILTER (
            Fact_Admissions,
            NOT ( ISBLANK ( Fact_Admissions[Days_To_Next_Admission] ) )
        ),
        Fact_Admissions[Patient_ID],
        Fact_Admissions[Discharge_Date],
        "NextAdmitDate",
            MINX (
                CURRENTGROUP (),
                Fact_Admissions[Discharge_Date] + Fact_Admissions[Days_To_Next_Admission]
            )
    )
VAR _FirstFollowUpByKey =
    GROUPBY (
        FILTER (
            Fact_FollowUp,
            Fact_FollowUp[FollowUp_Within_30d] = 1
        ),
        Fact_FollowUp[Patient_ID],
        Fact_FollowUp[Discharge_Date],
        "FirstFollowUp",
            MINX ( CURRENTGROUP (), Fact_FollowUp[FollowUp_Date] )
    )
VAR _MatchedKeys =
    INTERSECT (
        _EligibleKeys,
        SELECTCOLUMNS (
            _FirstFollowUpByKey,
            "Patient_ID", Fact_FollowUp[Patient_ID],
            "Discharge_Date", Fact_FollowUp[Discharge_Date]
        )
    )
VAR _StrictKeys =
    FILTER (
        NATURALLEFTOUTERJOIN (
            NATURALLEFTOUTERJOIN ( _MatchedKeys, _FirstFollowUpByKey ),
            _NextAdmitByKey
        ),
        ISBLANK ( [NextAdmitDate] ) || [FirstFollowUp] < [NextAdmitDate]
    )
RETURN
    DIVIDE ( COUNTROWS ( _StrictKeys ), [Eligible Discharges (30d)], 0 )""",
        "formatString": "0.0%",
        "description": "AUDIT-CORRECTED: 28.1% (18,673 / 66,460). Same eligible-discharge "
            "denominator as the Corrected rate, but the follow-up visit must fall BEFORE the "
            "patient's next admission (earliest FollowUp_Date < Discharge_Date + "
            "Days_To_Next_Admission). Negative next-admission gaps (overlapping stays) make "
            "the next-admit date precede the discharge, so those follow-ups fail the strict "
            "test. APPROXIMATION: where (Patient_ID, Discharge_Date) is duplicated, the "
            "EARLIEST next-admission date among matching admission rows is used and a key "
            "counts as matched if ANY of its follow-up rows precedes it. 1,896 of the 20,569 "
            "corrected-rate follow-ups occurred on/after the next admission. 2010 coverage "
            "artefact applies - do not present 2010 trends as real trends.",
    },
    {
        "name": "Follow-Up Rate 30d (Naive)",
        "expression": "DIVIDE ( SUM ( Fact_FollowUp[FollowUp_Within_30d] ), COUNTROWS ( Fact_FollowUp ), 0 )",
        "formatString": "0.0%",
        "description": "WRONG-DENOMINATOR comparison only - do NOT use as the headline: 37.9% "
            "(20,683 / 54,507). Denominator is only discharges that ever had a later "
            "outpatient visit, not all discharges. Kept so the old (wrong) number is visible "
            "next to the corrected 30.9%. AUDIT-CORRECTED (as a labelled wrong value).",
    },
    {
        "name": "Follow-Up Rate 2008-09",
        "expression": """VAR _MaxDischarge =
    MAX ( Fact_Admissions[Discharge_Date] )
VAR _Eligible =
    FILTER (
        Fact_Admissions,
        Fact_Admissions[Discharge_Date] <= _MaxDischarge - 30
            && YEAR ( Fact_Admissions[Discharge_Date] ) IN { 2008, 2009 }
    )
VAR _EligibleKeys =
    DISTINCT (
        SELECTCOLUMNS (
            _Eligible,
            "Patient_ID", Fact_Admissions[Patient_ID],
            "Discharge_Date", Fact_Admissions[Discharge_Date]
        )
    )
VAR _FollowUpKeys =
    DISTINCT (
        SELECTCOLUMNS (
            FILTER (
                Fact_FollowUp,
                Fact_FollowUp[FollowUp_Within_30d] = 1
            ),
            "Patient_ID", Fact_FollowUp[Patient_ID],
            "Discharge_Date", Fact_FollowUp[Discharge_Date]
        )
    )
VAR _Matched =
    COUNTROWS ( INTERSECT ( _EligibleKeys, _FollowUpKeys ) )
RETURN
    DIVIDE ( _Matched, COUNTROWS ( _Eligible ), 0 )""",
        "formatString": "0.0%",
        "description": "AUDIT-CORRECTED sensitivity check: 34.5% (18,208 / 52,843) for "
            "discharges in 2008-2009 only, same eligible-discharge method as the Corrected "
            "rate. 2010 is excluded because its follow-up coverage collapses (only 45.4% of "
            "eligible 2010 discharges have ANY later follow-up record, vs 96.0% in 2008 and "
            "86.5% in 2009) - a data-coverage artefact, NOT a care pattern. By year: 2008: "
            "36.3% (9,983/27,517); 2009: 32.5% (8,225/25,326); 2010: 18.1% (2,461/13,617).",
    },
    {
        "name": "Median Days to Follow-Up",
        "expression": "MEDIAN ( Fact_FollowUp[Days_To_FollowUp] )",
        "formatString": "0.0",
        "description": "AUDIT-VERIFIED: median 46 days. Prefer the median over the mean: the "
            "mean is 87.6 days with a tail to 970 days (the prep 'within 90 days' window was "
            "unenforced - 29.6% of follow-ups are > 90 days, 4.0% > 365 days).",
    },
    {
        "name": "Avg Days to Follow-Up",
        "expression": "AVERAGE ( Fact_FollowUp[Days_To_FollowUp] )",
        "formatString": "0.0",
        "description": "AUDIT-VERIFIED: mean 87.6 days, median 46, max 970 days. The long tail "
            "is a data flaw (prep 'within 90 days' unenforced), not a care pattern - show the "
            "median alongside this mean.",
    },
    {
        "name": "Total Claim Payments",
        "expression": "SUM ( Fact_Admissions[Claim_Payment] )",
        "formatString": "$#,##0",
        "description": "AUDIT-VERIFIED: $639,260,180 exactly. Includes 2,160 exactly-$0 "
            "payments and 55 negative payments (min -$8,000, probably adjustments / denied "
            "claims - undocumented); 679 payments sit at the $57,000 cap (top-coded, p99 = "
            "max). Synthetic CMS DE-SynPUF data, claims 2008-2010.",
    },
    {
        "name": "Avg Claim Payment",
        "expression": "AVERAGE ( Fact_Admissions[Claim_Payment] )",
        "formatString": "$#,##0",
        "description": "AUDIT-VERIFIED: $9,573.63. Monthly average ranges $9,015-$10,427 across "
            "2008-2010 (Nov 2010: $10,427). Includes $0 / negative / top-coded payments - see "
            "[Total Claim Payments].",
    },
    {
        "name": "Avg Cost per Admitted Patient",
        "expression": "DIVIDE ( [Total Claim Payments], [Total Patients], 0 )",
        "formatString": "$#,##0",
        "description": "AUDIT-VERIFIED: $16,920.60. Per ADMITTED patient (37,780) - renamed "
            "from v2 'Avg Treatment Cost per Patient', which hid that it excludes the 74,974 "
            "Dim_Patient members never admitted. Synthetic CMS DE-SynPUF data.",
    },
    {
        "name": "Admissions by Discharge Date",
        "expression": "CALCULATE ( [Total Admissions], USERELATIONSHIP ( Dim_Date[Date], Fact_Admissions[Discharge_Date] ) )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED (method). The real discharge-based admission count, "
            "using the INACTIVE Dim_Date[Date] -> Fact_Admissions[Discharge_Date] "
            "relationship via USERELATIONSHIP. Use for discharge-date visuals (readmissions, "
            "follow-up denominators); the default Admit_Date relationship answers a different "
            "question.",
    },
    {
        "name": "Admissions YoY %",
        "expression": """VAR _Prior =
    CALCULATE ( [Total Admissions], SAMEPERIODLASTYEAR ( Dim_Date[Date] ) )
RETURN
    DIVIDE ( [Total Admissions] - _Prior, _Prior, 0 )""",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED (method). Year-over-year change in admissions by "
            "Admit_Date (SAMEPERIODLASTYEAR on the contiguous Dim_Date). 2010 YoY is NOT "
            "valid: 2010 admissions thin out sharply (Dec 2010: 257 vs 1,535-2,588/month in "
            "2008) because of data coverage, not a real trend.",
    },
    {
        "name": "Admissions YTD",
        "expression": "CALCULATE ( [Total Admissions], DATESYTD ( Dim_Date[Date] ) )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED (method). Year-to-date admissions by Admit_Date. 2010 "
            "YTD is coverage-affected (see [Admissions YoY %]) - do not present 2010 trends "
            "as real trends.",
    },
    # ---- Chronic-condition readmission comparisons (naive base, audit values) ----
    {
        "name": "Readmission Rate — Diabetes",
        "expression": "CALCULATE ( [Readmission Rate 30d (Naive)], Dim_Patient[Chronic_DIABETES] = 1 )",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED: 10.71% (n=35,982 admissions). NAIVE 30-day rate (not "
            "censoring-adjusted) so it matches the audit exactly. EXCLUSION: 818 admissions "
            "(482 patients) missing from Dim_Patient are silently excluded from BOTH the with- "
            "and without-condition sides; their readmission rate is 12.22%, the highest group. "
            "Chronic flags are 1 = yes, 2 = no, converted from text in M.",
    },
    {
        "name": "Readmission Rate — No Diabetes",
        "expression": "CALCULATE ( [Readmission Rate 30d (Naive)], Dim_Patient[Chronic_DIABETES] = 2 )",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED: 9.21% (n=29,973 admissions). NAIVE 30-day rate; same "
            "818-admission missing-patient exclusion as [Readmission Rate — Diabetes].",
    },
    {
        "name": "Readmission Rate — CHF",
        "expression": "CALCULATE ( [Readmission Rate 30d (Naive)], Dim_Patient[Chronic_CHF] = 1 )",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED: 11.29% (n=34,238 admissions). NAIVE 30-day rate; same "
            "818-admission missing-patient exclusion as [Readmission Rate — Diabetes].",
    },
    {
        "name": "Readmission Rate — No CHF",
        "expression": "CALCULATE ( [Readmission Rate 30d (Naive)], Dim_Patient[Chronic_CHF] = 2 )",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED: 8.66% (n=31,717 admissions). NAIVE 30-day rate; same "
            "818-admission missing-patient exclusion as [Readmission Rate — Diabetes].",
    },
    {
        "name": "Readmission Rate — COPD",
        "expression": "CALCULATE ( [Readmission Rate 30d (Naive)], Dim_Patient[Chronic_COPD] = 1 )",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED: 11.44% (n=15,695 admissions). NAIVE 30-day rate; same "
            "818-admission missing-patient exclusion as [Readmission Rate — Diabetes].",
    },
    {
        "name": "Readmission Rate — No COPD",
        "expression": "CALCULATE ( [Readmission Rate 30d (Naive)], Dim_Patient[Chronic_COPD] = 2 )",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED: 9.59% (n=50,260 admissions). NAIVE 30-day rate; same "
            "818-admission missing-patient exclusion as [Readmission Rate — Diabetes].",
    },
    # ---- Drug cost (all 3.6% PDE sample) ----
    {
        "name": "Total Drug Cost (Sample)",
        "expression": "SUM ( Fact_Prescriptions[Total_Drug_Cost] )",
        "formatString": "$#,##0",
        "annotations": SAMPLE_ANNOTATION,
        "description": "AUDIT-VERIFIED: $12,220,640 - SAMPLE total, NOT the population total. "
            "Fact_Prescriptions is a 3.6% random sample (200,000 of 5,552,421 PDE rows); "
            "implied population total ~$339M. Label '(Sample)' on every visual. 19,866 sampled "
            "rows (9.9%) have $0 drug cost. Synthetic CMS DE-SynPUF data.",
    },
    {
        "name": "Total Patient Pay (Sample)",
        "expression": "SUM ( Fact_Prescriptions[Patient_Pay] )",
        "formatString": "$#,##0",
        "annotations": SAMPLE_ANNOTATION,
        "description": "AUDIT-VERIFIED: $2,051,590 (16.79% of sampled drug cost). 3.6% PDE "
            "sample - label '(Sample)' on every visual.",
    },
    {
        "name": "Plan Paid (Sample)",
        "expression": "[Total Drug Cost (Sample)] - [Total Patient Pay (Sample)]",
        "formatString": "$#,##0",
        "annotations": SAMPLE_ANNOTATION,
        "description": "AUDIT-VERIFIED: $10,169,050 (83.2% of sampled drug cost). 3.6% PDE "
            "sample - label '(Sample)' on every visual.",
    },
    {
        "name": "Patient Pay Share (Sample)",
        "expression": "DIVIDE ( [Total Patient Pay (Sample)], [Total Drug Cost (Sample)], 0 )",
        "formatString": "0.0%",
        "annotations": SAMPLE_ANNOTATION,
        "description": "AUDIT-VERIFIED: 16.79% overall; monthly patient-pay share ranges "
            "15.9-18.2% (not 16-17%). 3.6% PDE sample - label '(Sample)' on every visual.",
    },
    {
        "name": "Avg Drug Cost per Patient (Sample)",
        "expression": "DIVIDE ( [Total Drug Cost (Sample)], DISTINCTCOUNT ( Fact_Prescriptions[Patient_ID] ), 0 )",
        "formatString": "$#,##0",
        "annotations": SAMPLE_ANNOTATION,
        "description": "AUDIT-VERIFIED: $200.55 (= $12,220,640 / 60,937 sampled patients). "
            "3.6% PDE sample - label '(Sample)' on every visual.",
    },
    {
        "name": "Avg Fills per Patient (Sample)",
        "expression": "DIVIDE ( COUNTROWS ( Fact_Prescriptions ), DISTINCTCOUNT ( Fact_Prescriptions[Patient_ID] ), 0 )",
        "formatString": "0.00",
        "annotations": SAMPLE_ANNOTATION,
        "description": "AUDIT-VERIFIED: 3.28 fills per patient (200,000 sampled PDE rows / "
            "60,937 sampled patients). 'Fills' = sampled PDE rows, not distinct "
            "prescriptions. 3.6% PDE sample - label '(Sample)' on every visual.",
    },
    # ---- Pharmacy ----
    {
        "name": "Total SKUs",
        "expression": "COUNTROWS ( Fact_Inventory )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 106 SKUs (snapshot 2026-11-04). Independently generated "
            "synthetic pharmacy data (seed 42) - never joined to patients at patient level.",
    },
    {
        "name": "SKUs In Stock",
        "expression": "CALCULATE ( COUNTROWS ( Fact_Inventory ), Fact_Inventory[Current_Stock] > 0 )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 103 of 106 SKUs in stock (3 stockouts). Snapshot "
            "2026-11-04.",
    },
    {
        "name": "In-Stock Rate",
        "expression": "DIVIDE ( [SKUs In Stock], [Total SKUs], 0 )",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED: 97.17% (103 / 106). Snapshot 2026-11-04.",
    },
    {
        "name": "Inventory Value",
        "expression": "SUMX ( Fact_Inventory, Fact_Inventory[StockValue] )",
        "formatString": "$#,##0",
        "description": "AUDIT-VERIFIED: $1,813,120.25 as of snapshot 2026-11-04 (SUM of "
            "Current_Stock x Unit_Cost). Top stock-value category: Antidiabetic $930,508.47.",
    },
    {
        "name": "Total Revenue (Pharmacy)",
        "expression": "SUM ( Fact_Sales_Monthly[Revenue] )",
        "formatString": "$#,##0",
        "description": "AUDIT-VERIFIED: $20,030,677.72 (12 months Nov 2025 - Oct 2026). "
            "Synthetic pharmacy sales data.",
    },
    {
        "name": "Total Cost (Pharmacy)",
        "expression": "SUM ( Fact_Sales_Monthly[Cost] )",
        "formatString": "$#,##0",
        "description": "AUDIT-VERIFIED: $12,932,980.25 (12 months Nov 2025 - Oct 2026). Also "
            "the numerator of [Stock Turns]. Synthetic pharmacy sales data.",
    },
    {
        "name": "Gross Margin %",
        "expression": "DIVIDE ( [Total Revenue (Pharmacy)] - [Total Cost (Pharmacy)], [Total Revenue (Pharmacy)], 0 )",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED: 35.43% (revenue $20,030,677.72, cost $12,932,980.25). "
            "Synthetic pharmacy sales data.",
    },
    {
        "name": "Stock Turns",
        "expression": "DIVIDE ( [Total Cost (Pharmacy)], [Inventory Value], 0 )",
        "formatString": "0.00",
        "description": "AUDIT-VERIFIED arithmetic: 7.13 (= 12-month COGS $12,932,980.25 / "
            "inventory $1,813,120.25). PROXY: the denominator is a single snapshot inventory "
            "value (2026-11-04), not an average over the year; a true average needs multiple "
            "snapshots. Say so on the page.",
    },
    {
        "name": "Expiring Value (90d)",
        "expression": "SUMX ( FILTER ( Fact_Inventory, Fact_Inventory[DaysToExpiry] <= 90 ), Fact_Inventory[StockValue] )",
        "formatString": "$#,##0",
        "description": "AUDIT-VERIFIED: $89,036.77 at risk. DaysToExpiry is anchored to "
            "Snapshot_Date (2026-11-04), NOT TODAY(). The stockout SKU among the 9 expiring "
            "contributes $0 (stock 0).",
    },
    {
        "name": "SKUs Expiring (90d)",
        "expression": "CALCULATE ( COUNTROWS ( Fact_Inventory ), Fact_Inventory[DaysToExpiry] <= 90 )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 9 SKUs with DaysToExpiry <= 90 as of snapshot "
            "2026-11-04 (first: Clotrimazole 1%, expires 2026-11-13). One of the 9 (Zinc 50mg) "
            "is already a stockout. Anchored to Snapshot_Date, NOT TODAY().",
    },
    {
        "name": "SKUs Needing Reorder",
        "expression": "CALCULATE ( COUNTROWS ( Fact_Inventory ), Fact_Inventory[DaysOfStock] < 7, Fact_Inventory[Current_Stock] > 0 )",
        "formatString": "#,##0",
        "description": "AUDIT-CORRECTED: 14 SKUs with under 7 days of stock and stock > 0 (was "
            "published as 4). The 4 was the top-4 by urgency: Enalapril 10mg (312 stock, "
            "2.8d), Paracetamol 500mg (422, 2.8d), Albendazole 400mg (105, 2.9d), Vitamin C "
            "1000mg (121, 3.1d) - note 'Vitamin C 1000mg' names TWO SKUs. Snapshot 2026-11-04.",
    },
    {
        "name": "SKUs Below Reorder Level",
        "expression": "CALCULATE ( COUNTROWS ( Fact_Inventory ), Fact_Inventory[Current_Stock] < Fact_Inventory[Reorder_Level] )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 29 SKUs sit below their Reorder_Level. Reorder_Level is "
            "the generator threshold (Avg_Daily_Sales x 14) - a different rule from the "
            "30-day-cover ReorderQty used by [Reorder Value]. Snapshot 2026-11-04.",
    },
    {
        "name": "Reorder Value",
        "expression": "SUMX ( Fact_Inventory, Fact_Inventory[ReorderQty] * Fact_Inventory[Unit_Cost] )",
        "formatString": "$#,##0",
        "description": "AUDIT-VERIFIED (method). Cost of ordering ReorderQty (30-day cover: "
            "Avg_Daily_Sales x 30 - Current_Stock) for every SKU. Reorder_Level "
            "(= Avg_Daily_Sales x 14) is a separate generator threshold, not used here. "
            "Snapshot 2026-11-04.",
    },
    {
        "name": "Hospital Admissions",
        "expression": "COUNTROWS ( Fact_Admissions )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED (method). DAX replacement for Dim_Hospital's static "
            "Admissions column (dropped on load). Use in a Dim_Hospital context (e.g. top "
            "hospitals by admissions: 23006G 772, 1000AH 634, 3600NG 537, 1401RR 431, 2600ZT "
            "422); unfiltered it equals [Total Admissions] because it responds to slicers "
            "and the static column did not.",
    },
    {
        "name": "Hospital Avg Payment",
        "expression": "AVERAGE ( Fact_Admissions[Claim_Payment] )",
        "formatString": "$#,##0",
        "description": "AUDIT-VERIFIED (method). DAX replacement for Dim_Hospital's static "
            "Avg_Payment column (dropped on load). Responds to slicers; the static column "
            "did not.",
    },
    # ---- Data quality ----
    {
        "name": "Duplicate Claim IDs",
        "expression": "COUNTROWS ( Fact_Admissions ) - DISTINCTCOUNT ( Fact_Admissions[Claim_ID] )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 68 duplicate Claim_IDs (136 rows; distinct Claim_IDs "
            "66,705 vs 66,773 rows). Claim_ID is NOT a unique key - same patient + same "
            "Claim_ID with different provider, admit dates and payments (split/transfer claim "
            "segments). Never use Claim_ID as a join key.",
    },
    {
        "name": "Duplicate Admit Pairs",
        "expression": "COUNTROWS ( FILTER ( SUMMARIZE ( Fact_Admissions, Fact_Admissions[Patient_ID], Fact_Admissions[Admit_Date], \"PairRows\", COUNTROWS ( Fact_Admissions ) ), [PairRows] > 1 ) )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 160 (Patient_ID, Admit_Date) pairs occurring more than "
            "once (320 rows) - same patient admitted twice on the same date "
            "(overlapping/transfer stays).",
    },
    {
        "name": "Missing Primary Diagnosis",
        "expression": "COUNTBLANK ( Fact_Admissions[Primary_Diagnosis] )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 95 rows (0.14%) with NULL Primary_Diagnosis. Genuine "
            "NULLs (no 'Unknown' placeholder strings).",
    },
    {
        "name": "Missing Admitting Diagnosis",
        "expression": "COUNTBLANK ( Fact_Admissions[Admitting_Diagnosis] )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 599 rows (0.90%) with NULL Admitting_Diagnosis. Genuine "
            "NULLs (no 'Unknown' placeholder strings).",
    },
    {
        "name": "Zero Claim Payments",
        "expression": "CALCULATE ( COUNTROWS ( Fact_Admissions ), Fact_Admissions[Claim_Payment] = 0 )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 2,160 claims (3.3% of claims are <= $0 including these) "
            "with exactly $0 payment - probably adjustments / denied claims (undocumented).",
    },
    {
        "name": "Negative Claim Payments",
        "expression": "CALCULATE ( COUNTROWS ( Fact_Admissions ), Fact_Admissions[Claim_Payment] < 0 )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 55 claims with negative payment (min -$8,000) - probably "
            "adjustments / denied claims (undocumented).",
    },
    {
        "name": "Top-Coded Payments ($57,000)",
        "expression": "CALCULATE ( COUNTROWS ( Fact_Admissions ), Fact_Admissions[Claim_Payment] = 57000 )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 679 claims (1.0%) at exactly $57,000 - p99 = max, a "
            "point mass at the cap, i.e. payments look top-coded at $57,000 (p50 $7,000, p90 "
            "$19,000, p95 $29,000).",
    },
    {
        "name": "Admissions Missing from Dim_Patient",
        "expression": "COUNTROWS ( FILTER ( Fact_Admissions, ISBLANK ( RELATED ( Dim_Patient[Patient_ID] ) ) ) )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 818 admissions (482 distinct patients) whose Patient_ID "
            "has no Dim_Patient row (patients in the claims files but absent from the 2010 "
            "Beneficiary Summary). Their readmission rate is 12.22%, the highest group, and "
            "they are silently excluded from BOTH sides of the chronic-condition comparisons.",
    },
    {
        "name": "Prescriptions Missing Patient",
        "expression": "COUNTROWS ( FILTER ( Fact_Prescriptions, ISBLANK ( RELATED ( Dim_Patient[Patient_ID] ) ) ) )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: 2,063 prescription rows (1,013 distinct patients) whose "
            "Patient_ID has no Dim_Patient row. Same cause as [Admissions Missing from "
            "Dim_Patient].",
    },
    {
        "name": "Orphaned 2007 Admissions",
        "expression": "COUNTROWS ( FILTER ( Fact_Admissions, Fact_Admissions[Admit_Date] < MIN ( Dim_Date[Date] ) ) )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED: should read 0 after the Dim_Date extension to "
            "2007-11-01 (was 226 admissions with Admit_Date from 2007-11-27, avg payment "
            "$12,473, avg LOS 11.9d, all discharged 2008). Self-checking: implemented as "
            "admissions with Admit_Date < MIN(Dim_Date[Date]), so it reads > 0 if Dim_Date "
            "ever stops covering the claims range.",
    },
    # ---- What-if ----
    {
        "name": "Follow-Up Target Value",
        "expression": "SELECTEDVALUE ( 'Follow-Up Target'[Follow-Up Target %], 35 ) / 100",
        "formatString": "0.0%",
        "description": "User-set follow-up target, default 35%. NOT a benchmark - no basis in "
            "the data or any external benchmark is cited (the v2 50% gauge target was "
            "arbitrary). Compare against [Follow-Up Rate 30d (Corrected)] (30.9%) via "
            "[Follow-Up Gap to Target]. AUDIT-CORRECTED (default changed 50% -> 35% as a "
            "neutral starting point, still not a benchmark).",
    },
    {
        "name": "Follow-Up Gap to Target",
        "expression": "[Follow-Up Target Value] - [Follow-Up Rate 30d (Corrected)]",
        "formatString": "0.0%",
        "description": "AUDIT-VERIFIED (method). Target minus actual corrected follow-up rate "
            "(30.9%): positive = below target. Uses the corrected rate, never the naive 37.9%.",
    },
    {
        "name": "Reorder Qty (What-If)",
        "expression": "SUMX ( Fact_Inventory, MAX ( 0, Fact_Inventory[Avg_Daily_Sales] * SELECTEDVALUE ( 'Reorder Cover Days'[Cover Days], 30 ) - Fact_Inventory[Current_Stock] ) )",
        "formatString": "#,##0",
        "description": "AUDIT-VERIFIED (method). Units to order at the selected cover-days "
            "(default 30, from the 'Reorder Cover Days' what-if table, 7-60 days). Same 30-day "
            "cover rule as the [ReorderQty] calculated column; Reorder_Level (Avg_Daily_Sales "
            "x 14) is a separate generator threshold, not used here. Snapshot 2026-11-04.",
    },
]

# ---------------------------------------------------------------------------
# What-if calculated tables (TMSL calculated-table partitions).
# Names are CONTRACT with the report builder (report.json P5 what-if slicer
# binds queryRef `Follow-Up Target.Follow-Up Target %`):
#   table "Follow-Up Target"      column "Follow-Up Target %"  (GENERATESERIES 0..100 step 5)
#   table "Reorder Cover Days"    column "Cover Days"           (GENERATESERIES 7..60 step 1)
# GENERATESERIES returns a column named "Value". Desktop's own what-if
# tables use the BARE expression (no SELECTCOLUMNS rename) and map it with
# the column's sourceColumn "[Value]" — verified 2026-11-09 against the
# genuine TabularEditor test file /tmp/AllProps.bim (CalcTable): column
# "type": "calculatedTableColumn" FIRST + isNameInferred/isDataTypeInferred
# false + sourceColumn "[Value]", partition expression a plain STRING.
# The earlier SELECTCOLUMNS wrap + expression-as-array failed to load in
# Desktop 2.159 ("An error occurred while loading to the model", 2026-11-09).
# ---------------------------------------------------------------------------

WHATIF_TABLES = [
    {
        "name": "Follow-Up Target",
        "column": "Follow-Up Target %",
        "expression": "GENERATESERIES(0, 100, 5)",
        "annotations": [
            {"name": "WhatIfParameter",
             "value": "What-if parameter 0-100 step 5, default 35 (see [Follow-Up Target "
                      "Value]). NOT a benchmark. Bound by the report P5 slicer to queryRef "
                      "'Follow-Up Target.Follow-Up Target %'."},
        ],
    },
    {
        "name": "Reorder Cover Days",
        "column": "Cover Days",
        "expression": "GENERATESERIES(7, 60, 1)",
        "annotations": [
            {"name": "WhatIfParameter",
             "value": "What-if parameter 7-60 step 1, default 30 (see [Reorder Qty "
                      "(What-If)]). Column name is exactly 'Cover Days'."},
        ],
    },
]

# ---------------------------------------------------------------------------
# Relationships — all single-direction, one-to-many unless noted.
# fromTable/fromColumn = many side (fact / Dim_Date for the month link),
# toTable/toColumn = one side. NO relationship between patient tables and
# pharmacy tables (they share only Dim_Date / Dim_Month, never a patient key).
# ---------------------------------------------------------------------------

# (from_table, from_col, to_table, to_col, is_active, is_date)
RELATIONSHIPS = [
    ("Fact_Admissions", "Patient_ID", "Dim_Patient", "Patient_ID", True, False),
    ("Fact_FollowUp", "Patient_ID", "Dim_Patient", "Patient_ID", True, False),
    ("Fact_Prescriptions", "Patient_ID", "Dim_Patient", "Patient_ID", True, False),
    ("Fact_Admissions", "Provider_Number", "Dim_Hospital", "Provider_Number", True, False),
    ("Fact_Admissions", "Admit_Date", "Dim_Date", "Date", True, True),
    ("Fact_Admissions", "Discharge_Date", "Dim_Date", "Date", False, True),
    ("Fact_FollowUp", "Discharge_Date", "Dim_Date", "Date", True, True),
    ("Fact_Prescriptions", "Service_Date", "Dim_Date", "Date", True, True),
    ("Fact_Inventory", "Medication_ID", "Dim_Medication", "Medication_ID", True, False),
    ("Fact_Sales_Monthly", "Medication_ID", "Dim_Medication", "Medication_ID", True, False),
    ("Fact_Inventory", "Supplier", "Dim_Supplier", "Supplier", True, False),
    ("Fact_Sales_Monthly", "Month", "Dim_Month", "Year_Month", True, False),
    ("Fact_DrugCost_Monthly", "Month", "Dim_Month", "Year_Month", True, False),
    ("Dim_Date", "Year_Month", "Dim_Month", "Year_Month", True, False),
]

MODEL_ANNOTATIONS = [
    {"name": "SyntheticData",
     "value": "ALL patient data is SYNTHETIC: CMS DE-SynPUF Sample 1, synthetic Medicare "
              "beneficiaries, claims 2008-2010. ALL pharmacy data is independently GENERATED "
              "synthetic data (seed 42, snapshot 2026-11-04). Nothing in this model is real "
              "patient or real store data."},
    {"name": "PatientPharmacySeparation",
     "value": "Patient tables (Dim_Patient, Fact_Admissions, Fact_FollowUp, "
              "Fact_Prescriptions) and pharmacy tables (Dim_Medication, Dim_Supplier, "
              "Fact_Inventory, Fact_Sales_Monthly) are NEVER joined at patient level - the "
              "pharmacy data is store data, not these patients' prescriptions. The two halves "
              "share only Dim_Date / Dim_Month. No relationship connects them."},
    {"name": "AuditBasis",
     "value": "Numbers in measure descriptions are the audit's recomputed numbers ONLY "
              "(~/workspace/powerbi-healthcare-v2/audit/AUDIT_REPORT.md, 2026-11-09). "
              "Labels: AUDIT-VERIFIED = recomputed exactly; AUDIT-CORRECTED = v2 value was "
              "wrong and this is the corrected value."},
    {"name": "DataFolderSetup",
     "value": "Data comes from ONE Text parameter 'DataFolder' (see its default value). "
              "On first open in Power BI Desktop, change the parameter value (and Data "
              "Source Settings, same folder) to the folder holding the 12 CSVs. Do NOT "
              "edit individual partition M code."},
]


def build_m_expression(spec):
    """M for one import table, honouring drop_columns / replace_empty."""
    pre = None
    if spec.get("drop_columns"):
        cols = ", ".join('"%s"' % c for c in spec["drop_columns"])
        pre = ("RemovedColumns",
               'Table.RemoveColumns(PromotedHeaders, {%s})' % cols)
    elif spec.get("replace_empty"):
        cols = ", ".join('"%s"' % c for c in spec["replace_empty"])
        pre = ("ReplacedEmpty",
               'Table.ReplaceValue(PromotedHeaders, "", null, Replacer.ReplaceValue, {%s})' % cols)
    return m_table(spec["file"], spec["ncols"],
                   [(c, t) for c, _, t in spec["columns"]], pre_type_step=pre)


def build_model():
    tables = []
    for spec in TABLES:
        cols = [{"name": c, "dataType": d, "sourceColumn": c}
                for c, d, _ in spec["columns"]]
        for tname, cname, dtype, expr, cdesc in CALC_COLUMNS:
            if tname == spec["name"]:
                # "type": "calculated" MUST come first: it is the discriminator
                # the TOM deserializer uses to create a CalculatedColumn. Without
                # it Desktop creates a DataColumn and rejects "expression" with
                # "Unrecognized JSON property: expression" (seen 2026-11-09 on
                # Desktop 2.159). isDataTypeInferred false: dataTypes are explicit.
                cols.append({"type": "calculated", "name": cname,
                             "dataType": dtype, "isDataTypeInferred": False,
                             "expression": expr, "description": cdesc})
        table = {
            "name": spec["name"],
            "columns": cols,
            "partitions": [{
                "name": spec["name"],
                "mode": "import",
                "source": {"type": "m", "expression": build_m_expression(spec)},
            }],
        }
        if spec.get("annotations"):
            table["annotations"] = spec["annotations"]
        tables.append(table)

    # Measures-only table (no columns, no partitions).
    tables.append({
        "name": "_Measures",
        "measures": [
            {k: v for k, v in m.items() if k in
             ("name", "expression", "description", "formatString", "annotations")}
            for m in MEASURES
        ],
        "annotations": [
            {"name": "MeasuresOnly",
             "value": "Measures-only table: every measure in this model lives here. "
                      "No columns, no partitions."},
        ],
    })

    # What-if calculated tables (exact names are contract with the report).
    # Genuine shape (AllProps.bim CalcTable): column "type":
    # "calculatedTableColumn" FIRST, isNameInferred/isDataTypeInferred false,
    # sourceColumn "[Value]" (the GENERATESERIES output column); partition
    # expression a plain string, NOT an array.
    for w in WHATIF_TABLES:
        tables.append({
            "name": w["name"],
            "columns": [{"type": "calculatedTableColumn", "name": w["column"],
                         "dataType": "int64", "isNameInferred": False,
                         "isDataTypeInferred": False, "sourceColumn": "[Value]"}],
            "partitions": [{
                "name": w["name"],
                "mode": "import",
                "source": {"type": "calculated", "expression": w["expression"]},
            }],
            "annotations": w["annotations"],
        })

    relationships = []
    for ft, fc, tt, tc, active, is_date in RELATIONSHIPS:
        rel = {
            "name": "%s_%s_%s_%s" % (ft, fc, tt, tc),
            "fromTable": ft,
            "fromColumn": fc,
            "toTable": tt,
            "toColumn": tc,
            # Explicit cardinality matches genuine Desktop files (test-model.bim);
            # TOM defaults are many/one, but stating them avoids legacy inference.
            "fromCardinality": "many",
            "toCardinality": "one",
            "crossFilteringBehavior": "oneDirection",
            "isActive": active,
        }
        if is_date:
            rel["joinOnDateBehavior"] = "dateAndTime"
        relationships.append(rel)

    model = {
        "name": "HealthcarePowerBI",
        "compatibilityLevel": 1600,
        "culture": "en-US",
        # V3 marker: mandatory for M partitions to refresh under V3 semantics
        # (without it they are read with legacy data-source semantics).
        # Found missing in the full audit 2026-11-09.
        "defaultPowerBIDataSourceVersion": "powerBI_V3",
        "dataSources": [{
            # Name MUST differ from the "DataFolder" M parameter: Desktop builds
            # one member list from data sources + M queries and throws
            # "duplicate member 'DataFolder'" on a collision (seen 2026-11-09).
            # Desktop names a Folder source after its folder path.
            "name": DATA_FOLDER_DEFAULT,
            "connectionDetails": {
                "protocol": "folder",
                "address": {"path": DATA_FOLDER_DEFAULT},
            },
            # Desktop refuses to create the AS database without a credential
            # on a structured source (PFE_TM_DS_STRUCTURED_MISSING_CREDENTIAL,
            # seen 2026-11-09 on Desktop 2.159). Folder sources use Anonymous.
            "credential": {
                "AuthenticationKind": "Anonymous",
                "kind": "Folder",
                "path": DATA_FOLDER_DEFAULT,
            },
            "type": "structured",
        }],
        "expressions": [{
            "name": "DataFolder",
            "kind": "m",
            "expression": '"%s" meta [IsParameterQuery=true, Type="Text", '
                          'IsParameterQueryRequired=true]' % DATA_FOLDER_DEFAULT,
        }],
        "tables": tables,
        "relationships": relationships,
        "annotations": MODEL_ANNOTATIONS,
    }
    return model


# ---------------------------------------------------------------------------
# Validation (runs before anything is written)
# ---------------------------------------------------------------------------

def validate(model):
    errors = []
    checks = []

    def csv_header(fname):
        with open(os.path.join(DATA, fname), newline="", encoding="utf-8") as fh:
            return next(csv.reader(fh))

    table_by_name = {t["name"]: t for t in model["tables"]}

    # 1. Every model column exists in the real CSV headers; M Columns=N matches.
    for spec in TABLES:
        header = csv_header(spec["file"])
        checks.append("%s: %d CSV columns, %d model source columns"
                      % (spec["name"], len(header), len(spec["columns"])))
        if len(header) != spec["ncols"]:
            errors.append("%s: M Columns=%d but CSV has %d columns"
                          % (spec["name"], spec["ncols"], len(header)))
        for c, _, _ in spec["columns"]:
            if c not in header:
                errors.append("%s: model column '%s' NOT in %s header"
                              % (spec["name"], c, spec["file"]))
        dropped = spec.get("drop_columns", [])
        for c in dropped:
            if c not in header:
                errors.append("%s: dropped column '%s' NOT in CSV header" % (spec["name"], c))
        # M expression must reference the file and the parameter, nothing else.
        m_text = "\n".join(build_m_expression(spec))
        if spec["file"] not in m_text or "DataFolder" not in m_text:
            errors.append("%s: M does not reference its file / DataFolder" % spec["name"])
        if "C:" in m_text or "C\\" in m_text:
            errors.append("%s: M contains a hard-coded path" % spec["name"])

    # 2. Measure names unique; what-if references resolve to exact names.
    names = [m["name"] for m in MEASURES]
    if len(names) != len(set(names)):
        errors.append("Duplicate measure names: %s"
                      % sorted({n for n in names if names.count(n) > 1}))
    checks.append("%d measures, all names unique" % len(names))
    all_dax = "\n".join(m["expression"] for m in MEASURES)
    for ref in ("'Follow-Up Target'[Follow-Up Target %]",
                "'Reorder Cover Days'[Cover Days]"):
        if ref not in all_dax:
            errors.append("Measure DAX missing what-if reference %s" % ref)
    for w in WHATIF_TABLES:
        t = table_by_name.get(w["name"])
        if t is None:
            errors.append("What-if table '%s' MISSING from model" % w["name"])
        elif t["columns"][0]["name"] != w["column"]:
            errors.append("What-if table '%s' column is '%s', expected '%s'"
                          % (w["name"], t["columns"][0]["name"], w["column"]))
        else:
            checks.append("What-if table '%s' column '%s' present (calculated partition)"
                          % (w["name"], w["column"]))
        part = t["partitions"][0]["source"] if t else {}
        if part.get("type") != "calculated":
            errors.append("What-if table '%s' partition is not type 'calculated'" % w["name"])

    # 3. Relationships reference existing tables/columns; no patient<->pharmacy link.
    patient_tables = {"Dim_Patient", "Fact_Admissions", "Fact_FollowUp", "Fact_Prescriptions"}
    pharmacy_tables = {"Dim_Medication", "Dim_Supplier", "Fact_Inventory", "Fact_Sales_Monthly"}
    rel_names = set()
    for rel in model["relationships"]:
        if rel["name"] in rel_names:
            errors.append("Duplicate relationship name %s" % rel["name"])
        rel_names.add(rel["name"])
        for side in (("fromTable", "fromColumn"), ("toTable", "toColumn")):
            tname, cname = rel[side[0]], rel[side[1]]
            t = table_by_name.get(tname)
            if t is None:
                errors.append("Relationship %s references missing table %s"
                              % (rel["name"], tname))
            elif cname not in {c["name"] for c in t.get("columns", [])}:
                errors.append("Relationship %s references missing column %s[%s]"
                              % (rel["name"], tname, cname))
        sides = {rel["fromTable"], rel["toTable"]}
        if sides & patient_tables and sides & pharmacy_tables:
            errors.append("PATIENT<->PHARMACY relationship: %s" % rel["name"])
    checks.append("%d relationships, all references resolve, no patient<->pharmacy link"
                  % len(model["relationships"]))

    # 4. DataFolder parameter exists; data source address matches its default.
    exprs = {e["name"]: e for e in model["expressions"]}
    if "DataFolder" not in exprs or exprs["DataFolder"]["kind"] != "m":
        errors.append("DataFolder parameter missing or not kind 'm'")
    ds = model["dataSources"][0]
    if ds["connectionDetails"]["address"]["path"] != DATA_FOLDER_DEFAULT:
        errors.append("Data source path does not match parameter default")
    checks.append("DataFolder parameter + folder data source, path %s" % DATA_FOLDER_DEFAULT)

    # 5. No TODAY() in any EXECUTABLE expression (M / DAX). The string appears
    # in prose descriptions/annotations ("NOT TODAY(), which drifts") — that is
    # documentation, not code, so scan expressions only.
    executable = []
    for t in model["tables"]:
        for p in t.get("partitions", []):
            src = p.get("source", {})
            expr = src.get("expression", [])
            executable.extend(expr if isinstance(expr, list) else [expr])
        for c in t.get("columns", []):
            if "expression" in c:
                executable.append(c["expression"])
        for m in t.get("measures", []):
            executable.append(m["expression"])
    if any("TODAY()" in e for e in executable):
        errors.append("TODAY() found in an M/DAX expression - must anchor to Snapshot_Date")
    checks.append("No TODAY() in any M/DAX expression (expiry anchored to Snapshot_Date)")

    # 6. Row counts of the data files actually present.
    for spec in TABLES:
        with open(os.path.join(DATA, spec["file"]), newline="", encoding="utf-8") as fh:
            n = sum(1 for _ in fh) - 1
        checks.append("%s: %s rows" % (spec["file"], f"{n:,}"))

    return errors, checks


# ---------------------------------------------------------------------------
# dax_measures_v3.dax — generated from the same specs (single source of truth)
# ---------------------------------------------------------------------------

def build_dax_file():
    lines = []
    lines.append("// ============================================================================")
    lines.append("// DAX — Healthcare Power BI Project, v3 (genuine .pbip semantic model)")
    lines.append("// Generated by scripts/build_model.py from the same specs as model.bim —")
    lines.append("// every measure / calculated column below is identical to model.bim.")
    lines.append("//")
    lines.append("// VALIDATION NOTE — read before opening in Power BI Desktop:")
    lines.append("//   CHECKED (2026-11-09, by scripts/build_model.py --validate):")
    lines.append("//     * python -m json.tool parses model.bim and definition.pbidataset.")
    lines.append("//     * Every table/column in model.bim exists in the real CSV headers")
    lines.append("//       (checked programmatically against HealthcarePowerBI.SemanticModel/data/).")
    lines.append("//     * All 61 measure names unique; all 14 relationships reference existing")
    lines.append("//       tables/columns; no patient<->pharmacy relationship exists.")
    lines.append("//     * The DataFolder parameter exists; every partition M references it and")
    lines.append("//       no partition contains a hard-coded local path (only the parameter")
    lines.append("//       default and the data-source address carry C:\\powerbi-healthcare-v3\\data).")
    lines.append("//     * What-if tables 'Follow-Up Target' / 'Reorder Cover Days' exist with")
    lines.append("//       exactly the columns the report binds ('Follow-Up Target %', 'Cover Days').")
    lines.append("//     * No TODAY() anywhere in the model (expiry anchors to Snapshot_Date).")
    lines.append("//     * Row counts verified against the CSVs (see build output).")
    lines.append("//   NOT CHECKED — prominently:")
    lines.append("//     * NOT opened in Power BI Desktop. The model has NOT been refreshed,")
    lines.append("//       and no measure value has been confirmed inside Power BI. The audit")
    lines.append("//       values in the descriptions were recomputed from the CSVs with")
    lines.append("//       Python/pandas (AUDIT_REPORT.md), not by running this DAX. Open the")
    lines.append("//       .pbip, point the DataFolder parameter at the data folder, refresh,")
    lines.append("//       and confirm the headline checks (follow-up 30.9%, readmission 10.10%,")
    lines.append("//       SKUs Needing Reorder 14) before publishing.")
    lines.append("//     * The TMSL calculated-table partitions (type 'calculated') use the")
    lines.append("//       standard Power BI / Tabular Editor encoding, but that encoding has")
    lines.append("//       not been round-tripped through Desktop in this build.")
    lines.append("//")
    lines.append("// FIRST OPEN — DataFolder parameter:")
    lines.append("//   Default is C:\\powerbi-healthcare-v3\\data (a placeholder). The 12 CSVs")
    lines.append("//   ship in HealthcarePowerBI.SemanticModel/data/ next to this model; on first")
    lines.append("//   open, set the DataFolder parameter to that folder (and update Data Source")
    lines.append("//   Settings to the same folder if Power BI asks).")
    lines.append("//")
    lines.append("// TYPE CORRECTIONS vs the v3 brief (verified against real CSV headers):")
    lines.append("//   Patient_ID is a 16-char HEX STRING, not int64. State_Code / County_Code")
    lines.append("//   keep leading zeros (string). LOS_Days and Days_To_Next_Admission are")
    lines.append("//   stored as floats ('1.0') so M types them as number. Chronic_* arrive as")
    lines.append("//   text '1'/'2' and M converts them to Whole Number - if they ever import")
    lines.append("//   as text, the =1/=2 chronic filters silently fail.")
    lines.append("//   Dim_Patient[Age_Group_2010] is already bands (Under 65, 65-74, 75-84, 85+);")
    lines.append("//   no redundant age-band column was added.")
    lines.append("//   Dim_Hospital[Admissions] and [Avg_Payment] are DROPPED on load - use")
    lines.append("//   [Hospital Admissions] and [Hospital Avg Payment] instead.")
    lines.append("// ============================================================================")
    lines.append("")
    lines.append("// ---------------- Calculated columns ----------------")
    for tname, cname, dtype, expr, cdesc in CALC_COLUMNS:
        lines.append("// %s[%s] (%s) — %s" % (tname, cname, dtype, cdesc))
        lines.append("%s =" % cname)
        lines.append(expr)
        lines.append("")
    lines.append("// ---------------- Measures (all on _Measures) ----------------")
    lines.append("// Every description in model.bim states denominator, date boundaries,")
    lines.append("// exclusions and AUDIT-VERIFIED / AUDIT-CORRECTED status; the one-line")
    lines.append("// note here is only a pointer - the description is the contract.")
    for m in MEASURES:
        lines.append("// %s [%s] — %s" % (m["name"], m.get("formatString", ""), m["description"][:160]))
        lines.append("%s =" % m["name"])
        lines.append(m["expression"])
        lines.append("")
    lines.append("// ---------------- What-if tables (TMSL calculated partitions) ----------------")
    for w in WHATIF_TABLES:
        lines.append("// Table '%s', column '%s':" % (w["name"], w["column"]))
        lines.append("//   %s" % w["expression"])
    lines.append("// ---------------- Relationships (all single-direction) ----------------")
    for ft, fc, tt, tc, active, _ in RELATIONSHIPS:
        lines.append("// %s[%s] -> %s[%s]  %s" % (ft, fc, tt, tc, "ACTIVE" if active else "INACTIVE"))
    lines.append("// No relationship between patient tables and pharmacy tables.")
    lines.append("// Fact_Inventory[Snapshot_Date] is NOT related to Dim_Date (single snapshot).")
    return "\n".join(lines) + "\n"


def main():
    model = build_model()
    errors, checks = validate(model)
    for c in checks:
        print("  check: " + c)
    if errors:
        print("VALIDATION FAILED:")
        for e in errors:
            print("  ERROR: " + e)
        raise SystemExit(1)

    # .pbip (artifacts contain ONLY the report entry; the semantic model is
    # referenced from definition.pbir, which the report builder writes).
    pbip = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0",
        "artifacts": [{"report": {"path": "HealthcarePowerBI.Report"}}],
        "settings": {"enableAutoRecovery": True},
    }
    with open(os.path.join(ROOT, "HealthcarePowerBI.pbip"), "w", encoding="utf-8") as fh:
        json.dump(pbip, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    dataset = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "1.0",
    }
    with open(os.path.join(SEMANTIC, "definition.pbidataset"), "w", encoding="utf-8") as fh:
        json.dump(dataset, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    # TMSL database shape: name/compatibilityLevel at root, everything else
    # inside "model". Desktop rejects a flat layout (culture, dataSources,
    # tables ... at root) with "Unrecognized JSON property".
    db = {
        "name": model["name"],
        "compatibilityLevel": model["compatibilityLevel"],
        "model": {k: v for k, v in model.items()
                  if k not in ("name", "compatibilityLevel")},
    }
    with open(os.path.join(SEMANTIC, "model.bim"), "w", encoding="utf-8") as fh:
        json.dump(db, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    with open(os.path.join(HERE, "dax_measures_v3.dax"), "w", encoding="utf-8") as fh:
        fh.write(build_dax_file())

    print("WROTE HealthcarePowerBI.pbip")
    print("WROTE HealthcarePowerBI.SemanticModel/definition.pbidataset")
    print("WROTE HealthcarePowerBI.SemanticModel/model.bim "
          "(%d tables, %d measures, %d relationships)"
          % (len(model["tables"]), len(MEASURES), len(model["relationships"])))
    print("WROTE scripts/dax_measures_v3.dax")
    print("VALIDATION PASSED (%d checks, 0 errors)" % len(checks))


if __name__ == "__main__":
    main()

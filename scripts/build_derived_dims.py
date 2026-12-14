#!/usr/bin/env python3
"""Build derived dimension CSVs for the v3 healthcare Power BI semantic model.

Run from the v3 project root (or anywhere — paths are relative to this script):
    python3 scripts/build_derived_dims.py

Inputs (copied verbatim from ~/workspace/powerbi-healthcare/data/):
    HealthcarePowerBI.SemanticModel/data/Dim_Date.csv   (6,940 rows, 2008-01-01..2026-12-31)

Outputs (written into HealthcarePowerBI.SemanticModel/data/):
    Dim_Date.csv   EXTENDED to 2007-11-01..2026-12-31 (7,001 rows).
                   The original file starts 2008-01-01, but 226 admissions have
                   Admit_Date from 2007-11-27. Those 226 were orphaned from Dim_Date
                   (avg payment $12,473, avg LOS 11.9d, all discharged 2008).
                   This script prepends the 61 missing rows 2007-11-01..2007-12-31
                   with the same columns (Date, Year, Month, Month_Name, Quarter,
                   Year_Month) so the orphan check reads 0 after the fix.
                   The original 6,940 rows are copied byte-for-byte (values unchanged).
    Dim_Month.csv  NEW. One row per Year_Month present in the extended Dim_Date:
                   Year_Month, Year, Month, Month_Name, Quarter (230 rows,
                   2007-11..2026-12). This is the "one" side for the monthly
                   pharmacy tables. It REPLACES the invalid v2 relationship
                   Dim_Date[Year_Month] -> Fact_Sales_Monthly[Month], whose "one"
                   side was not unique (228 distinct Year_Month values over
                   6,940 Dim_Date rows).

Month-format check (verified 2026-11-09 before writing this script):
    Fact_Sales_Monthly[Month] and Fact_DrugCost_Monthly[Month] are both
    "YYYY-MM" (e.g. "2025-11", "2008-01") — the same format as
    Dim_Date[Year_Month]. No normalisation is needed in M; the M code
    types Month/Year_Month as text on both sides of the relationships.

No patient data is touched by this script. No files outside data/ are read.
"""
import csv
import os
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "HealthcarePowerBI.SemanticModel", "data")

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def quarter(month: int) -> int:
    return (month - 1) // 3 + 1


def main() -> None:
    dim_date_path = os.path.join(DATA, "Dim_Date.csv")
    with open(dim_date_path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames == [
            "Date", "Year", "Month", "Month_Name", "Quarter", "Year_Month",
        ], f"Unexpected Dim_Date header: {reader.fieldnames}"
        original = list(reader)

    assert len(original) == 6940, f"Expected 6,940 original rows, got {len(original)}"
    assert original[0]["Date"] == "2008-01-01", original[0]["Date"]
    assert original[-1]["Date"] == "2026-12-31", original[-1]["Date"]

    # --- (a) Prepend the missing 2007-11-01..2007-12-31 rows (61 rows) ---
    added = []
    d = date(2007, 11, 1)
    while d <= date(2007, 12, 31):
        added.append({
            "Date": d.isoformat(),
            "Year": str(d.year),
            "Month": str(d.month),
            "Month_Name": MONTH_NAMES[d.month - 1],
            "Quarter": str(quarter(d.month)),
            "Year_Month": f"{d.year:04d}-{d.month:02d}",
        })
        d += timedelta(days=1)
    assert len(added) == 61, len(added)
    assert added[0]["Date"] == "2007-11-01" and added[-1]["Date"] == "2007-12-31"

    extended = added + original
    assert len(extended) == 7001, len(extended)
    # Continuity + no duplicates, and the original rows are untouched.
    dates = [r["Date"] for r in extended]
    assert len(set(dates)) == len(dates), "duplicate dates after extension"
    assert extended[61:] == original, "original Dim_Date rows changed"
    assert dates == sorted(dates), "dates not in ascending order"

    with open(dim_date_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=["Date", "Year", "Month", "Month_Name", "Quarter", "Year_Month"])
        writer.writeheader()
        writer.writerows(extended)

    # --- (b) Dim_Month: one row per Year_Month in the extended Dim_Date ---
    seen = {}
    for r in extended:
        ym = r["Year_Month"]
        if ym not in seen:
            seen[ym] = {
                "Year_Month": ym,
                "Year": r["Year"],
                "Month": r["Month"],
                "Month_Name": r["Month_Name"],
                "Quarter": r["Quarter"],
            }
    months = [seen[ym] for ym in sorted(seen)]
    assert len(months) == 230, f"Expected 230 months (2007-11..2026-12), got {len(months)}"
    assert months[0]["Year_Month"] == "2007-11" and months[-1]["Year_Month"] == "2026-12"

    with open(os.path.join(DATA, "Dim_Month.csv"), "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=["Year_Month", "Year", "Month", "Month_Name", "Quarter"])
        writer.writeheader()
        writer.writerows(months)

    # --- Verify every monthly-table Month value exists in Dim_Month ---
    month_keys = {m["Year_Month"] for m in months}
    for fname in ("Fact_Sales_Monthly.csv", "Fact_DrugCost_Monthly.csv"):
        with open(os.path.join(DATA, fname), newline="", encoding="utf-8") as fh:
            values = {row["Month"] for row in csv.DictReader(fh)}
        missing = sorted(values - month_keys)
        assert not missing, f"{fname}: Month values missing from Dim_Month: {missing}"
        print(f"{fname}: {len(values)} distinct Month values, all present in Dim_Month")

    print(f"Dim_Date.csv extended: 6,940 -> 7,001 rows (added 61 rows 2007-11-01..2007-12-31)")
    print(f"Dim_Month.csv written: {len(months)} rows (2007-11..2026-12)")


if __name__ == "__main__":
    main()

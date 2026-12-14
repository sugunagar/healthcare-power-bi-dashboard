"""Generate ORIGINAL synthetic pharmacy inventory data for the Power BI project.

V3 NOTE: this is an UNCHANGED reference copy of the v1/v2 generator
(~/workspace/powerbi-healthcare/generate_pharmacy_data.py). The v3
pharmacy CSVs are the audited v1/v2 tables, not a regeneration. Kept
here so the pharmacy data is reproducible (seed 42, snapshot
2026-11-04). Do not re-run it unless you intend to replace the audited
tables and re-run scripts/validate_data.py afterwards.

Everything here is invented sample data (seeded random), NOT copied from any
real pharmacy or from the DawaAI reference screenshot. Drug names are generic
names; suppliers are fictional. Snapshot date: 2026-11-04.

Outputs (into data/ next to this script):
  Dim_Medication.csv, Dim_Supplier.csv, Fact_Inventory.csv, Fact_Sales_Monthly.csv
"""
import csv
import os
import random
from datetime import date, timedelta

random.seed(42)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(OUT, exist_ok=True)
SNAPSHOT = date(2026, 11, 4)

# (name, category, form, strengths, pack sizes)
MEDS = [
    ("Paracetamol", "Analgesic", "Tablets", ["500mg", "650mg"], ["10s strip", "100s bottle"]),
    ("Ibuprofen", "Analgesic", "Tablets", ["200mg", "400mg"], ["10s strip", "100s bottle"]),
    ("Aspirin", "Analgesic", "Tablets", ["75mg", "150mg"], ["10s strip", "100s bottle"]),
    ("Diclofenac", "Analgesic", "Tablets", ["50mg"], ["10s strip"]),
    ("Tramadol", "Analgesic", "Capsules", ["50mg"], ["10s strip"]),
    ("Amoxicillin", "Antibiotic", "Capsules", ["250mg", "500mg"], ["10s strip", "100s bottle"]),
    ("Azithromycin", "Antibiotic", "Tablets", ["250mg", "500mg"], ["6s strip", "10s strip"]),
    ("Ciprofloxacin", "Antibiotic", "Tablets", ["250mg", "500mg"], ["10s strip"]),
    ("Doxycycline", "Antibiotic", "Capsules", ["100mg"], ["10s strip"]),
    ("Metronidazole", "Antibiotic", "Tablets", ["200mg", "400mg"], ["10s strip"]),
    ("Cephalexin", "Antibiotic", "Capsules", ["250mg", "500mg"], ["10s strip"]),
    ("Fluconazole", "Antifungal", "Tablets", ["150mg"], ["4s strip"]),
    ("Cetirizine", "Antihistamine", "Tablets", ["10mg"], ["10s strip", "100s bottle"]),
    ("Loratadine", "Antihistamine", "Tablets", ["10mg"], ["10s strip"]),
    ("Fexofenadine", "Antihistamine", "Tablets", ["120mg", "180mg"], ["10s strip"]),
    ("Chlorpheniramine", "Antihistamine", "Tablets", ["4mg"], ["10s strip"]),
    ("Metformin", "Antidiabetic", "Tablets", ["500mg", "850mg", "1000mg"], ["10s strip", "100s bottle"]),
    ("Glimepiride", "Antidiabetic", "Tablets", ["1mg", "2mg"], ["10s strip"]),
    ("Sitagliptin", "Antidiabetic", "Tablets", ["50mg", "100mg"], ["10s strip"]),
    ("Insulin Glargine", "Antidiabetic", "Injection", ["100IU/ml"], ["3ml pen"]),
    ("Atorvastatin", "Cardiovascular", "Tablets", ["10mg", "20mg", "40mg"], ["10s strip", "100s bottle"]),
    ("Amlodipine", "Cardiovascular", "Tablets", ["2.5mg", "5mg", "10mg"], ["10s strip"]),
    ("Losartan", "Cardiovascular", "Tablets", ["25mg", "50mg"], ["10s strip"]),
    ("Metoprolol", "Cardiovascular", "Tablets", ["25mg", "50mg"], ["10s strip"]),
    ("Clopidogrel", "Cardiovascular", "Tablets", ["75mg"], ["10s strip"]),
    ("Enalapril", "Cardiovascular", "Tablets", ["5mg", "10mg"], ["10s strip"]),
    ("Salbutamol", "Respiratory", "Inhaler", ["100mcg"], ["200 dose"]),
    ("Budesonide", "Respiratory", "Inhaler", ["200mcg"], ["200 dose"]),
    ("Montelukast", "Respiratory", "Tablets", ["10mg"], ["10s strip"]),
    ("Ambroxol", "Respiratory", "Syrup", ["30mg/5ml"], ["60ml bottle", "150ml bottle"]),
    ("Omeprazole", "Gastrointestinal", "Capsules", ["20mg"], ["10s strip"]),
    ("Pantoprazole", "Gastrointestinal", "Tablets", ["40mg"], ["10s strip"]),
    ("Ranitidine", "Gastrointestinal", "Tablets", ["150mg"], ["10s strip"]),
    ("Domperidone", "Gastrointestinal", "Tablets", ["10mg"], ["10s strip"]),
    ("Vitamin C", "Vitamins & Supplements", "Tablets", ["500mg", "1000mg"], ["10s strip", "20s tube"]),
    ("Vitamin D3", "Vitamins & Supplements", "Capsules", ["60000IU"], ["4s strip"]),
    ("Calcium + D3", "Vitamins & Supplements", "Tablets", ["500mg"], ["10s strip"]),
    ("Iron + Folic Acid", "Vitamins & Supplements", "Tablets", ["100mg"], ["10s strip"]),
    ("Multivitamin", "Vitamins & Supplements", "Tablets", ["standard"], ["10s strip", "30s bottle"]),
    ("Zinc", "Vitamins & Supplements", "Tablets", ["50mg"], ["10s strip"]),
    ("Clotrimazole", "Dermatological", "Cream", ["1%"], ["30g tube"]),
    ("Mupirocin", "Dermatological", "Ointment", ["2%"], ["15g tube"]),
    ("Ondansetron", "Other", "Tablets", ["4mg"], ["10s strip"]),
    ("Gabapentin", "Other", "Capsules", ["300mg"], ["10s strip"]),
    ("Sertraline", "Other", "Tablets", ["50mg"], ["10s strip"]),
    ("Thyroxine", "Other", "Tablets", ["50mcg", "100mcg"], ["10s strip"]),
    ("Prednisolone", "Other", "Tablets", ["5mg", "10mg"], ["10s strip"]),
    ("Albendazole", "Other", "Tablets", ["400mg"], ["1s strip"]),
    ("ORS", "Other", "Sachets", ["standard"], ["10s box"]),
    ("Carboxymethylcellulose", "Other", "Eye Drops", ["0.5%"], ["10ml bottle"]),
    ("Paracetamol Syrup", "Analgesic", "Syrup", ["120mg/5ml"], ["60ml bottle"]),
    ("Amoxicillin Syrup", "Antibiotic", "Syrup", ["125mg/5ml"], ["60ml bottle"]),
    ("Cetirizine Syrup", "Antihistamine", "Syrup", ["5mg/5ml"], ["60ml bottle"]),
    ("Cough Syrup", "Respiratory", "Syrup", ["standard"], ["100ml bottle"]),
    ("Insulin Aspart", "Antidiabetic", "Injection", ["100IU/ml"], ["3ml pen"]),
    ("Gliclazide", "Antidiabetic", "Tablets", ["40mg", "80mg"], ["10s strip"]),
    ("Rosuvastatin", "Cardiovascular", "Tablets", ["10mg", "20mg"], ["10s strip"]),
    ("Telmisartan", "Cardiovascular", "Tablets", ["40mg"], ["10s strip"]),
    ("Levocetirizine", "Antihistamine", "Tablets", ["5mg"], ["10s strip"]),
    ("Dexamethasone", "Other", "Tablets", ["0.5mg"], ["10s strip"]),
]

SUPPLIERS = ["MediCore Distributors", "NovaPharm Supply", "HealthLine Traders",
             "CureWell Logistics", "PrimeMed Distributors", "VitalSource Pharma",
             "Apex Drug House", "CarePoint Supplies"]

# Plausible daily demand by category (units/day per SKU)
DEMAND = {"Analgesic": (25, 220), "Antibiotic": (8, 90), "Antihistamine": (10, 120),
          "Antidiabetic": (15, 150), "Cardiovascular": (15, 160), "Respiratory": (5, 70),
          "Gastrointestinal": (10, 110), "Vitamins & Supplements": (12, 140),
          "Dermatological": (2, 25), "Antifungal": (2, 20), "Other": (3, 60)}
# Unit cost ranges (currency units) by category
COST = {"Analgesic": (0.4, 3.5), "Antibiotic": (1.0, 8.0), "Antihistamine": (0.5, 4.0),
        "Antidiabetic": (0.8, 25.0), "Cardiovascular": (0.8, 9.0), "Respiratory": (2.0, 12.0),
        "Gastrointestinal": (0.6, 5.0), "Vitamins & Supplements": (0.8, 6.0),
        "Dermatological": (1.5, 7.0), "Antifungal": (2.0, 9.0), "Other": (0.5, 12.0)}

med_rows, inv_rows, sales_rows = [], [], []
sku = 0
for name, cat, form, strengths, packs in MEDS:
    for strength in strengths:
        for pack in packs:
            sku += 1
            med_id = f"M{sku:04d}"
            med_rows.append([med_id, name, cat, form, strength, pack])
            lo, hi = DEMAND[cat]
            avg_daily = round(random.uniform(lo, hi), 1)
            clo, chi = COST[cat]
            unit_cost = round(random.uniform(clo, chi), 2)
            unit_price = round(unit_cost * random.uniform(1.25, 1.9), 2)
            supplier = random.choice(SUPPLIERS)
            # Stock: mostly healthy, some low, a few stockouts, some slow movers
            r = random.random()
            if r < 0.05:
                stock = 0
            elif r < 0.23:
                stock = int(avg_daily * random.uniform(2, 10))
            elif r < 0.35:
                stock = int(avg_daily * random.uniform(100, 200))  # slow mover pile-up
            else:
                stock = int(avg_daily * random.uniform(15, 75))
            reorder = int(avg_daily * 14)
            # Expiry: spread Dec 2026 -> mid 2028, ~10% within 90 days
            if random.random() < 0.10:
                exp = SNAPSHOT + timedelta(days=random.randint(5, 90))
            elif random.random() < 0.25:
                exp = SNAPSHOT + timedelta(days=random.randint(91, 270))
            else:
                exp = SNAPSHOT + timedelta(days=random.randint(271, 600))
            inv_rows.append([f"SKU-{sku:04d}", med_id, name, cat, form, strength, pack,
                             supplier, unit_cost, unit_price, stock, reorder,
                             avg_daily, exp.isoformat(), SNAPSHOT.isoformat()])
            # Monthly sales, Nov 2025 - Oct 2026, with seasonality + noise
            for m in range(12):
                year = 2025 if m < 2 else 2026
                month = 11 + m if m < 2 else m - 1
                if month > 12:
                    month -= 12
                days = 30
                seasonal = 1.0 + 0.25 * random.uniform(-1, 1)
                qty = max(0, int(avg_daily * days * seasonal))
                sales_rows.append([med_id, name, f"{year}-{month:02d}", qty,
                                   round(qty * unit_price, 2), round(qty * unit_cost, 2)])

def write(fname, header, rows):
    with open(os.path.join(OUT, fname), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    print(fname, len(rows), "rows")

write("Dim_Medication.csv",
      ["Medication_ID", "Medication", "Category", "Form", "Strength", "Pack_Size"], med_rows)
write("Dim_Supplier.csv", ["Supplier"],
      [[s] for s in SUPPLIERS])
write("Fact_Inventory.csv",
      ["SKU_ID", "Medication_ID", "Medication", "Category", "Form", "Strength", "Pack_Size",
       "Supplier", "Unit_Cost", "Unit_Price", "Current_Stock", "Reorder_Level",
       "Avg_Daily_Sales", "Expiry_Date", "Snapshot_Date"], inv_rows)
write("Fact_Sales_Monthly.csv",
      ["Medication_ID", "Medication", "Month", "Qty_Sold", "Revenue", "Cost"], sales_rows)

# Quick sanity stats (original numbers, for the README)
import statistics
stocks = [r[10] for r in inv_rows]
in_stock = sum(1 for s in stocks if s > 0)
print(f"SKUs: {len(inv_rows)}, in-stock rate: {in_stock/len(inv_rows)*100:.1f}%")
print(f"Inventory value: {sum(r[10]*r[8] for r in inv_rows):,.0f}")

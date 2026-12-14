<div align="center">

# 🏥 Healthcare Analytics Dashboard
### 💙 Patient Outcomes · 🩺 Hospital Intelligence · 💊 Pharmacy · 📊 Risk & Data Quality

![Power BI](https://img.shields.io/badge/Power%20BI-Interactive-F2C811?style=for-the-badge&logo=powerbi&logoColor=111827)
![DAX](https://img.shields.io/badge/DAX-Measures-0EA5E9?style=for-the-badge)
![SQL](https://img.shields.io/badge/SQL-Validation-2563EB?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-Data%20Prep-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Pages](https://img.shields.io/badge/6-Pages-14B8A6?style=for-the-badge)
![Data](https://img.shields.io/badge/Data-Synthetic-A855F7?style=for-the-badge)

### 🚀 [OPEN THE LIVE DASHBOARD](https://app.powerbi.com/view?r=eyJrIjoiNTRlNTY2MjYtZGE4Zi00OTNkLWI2NTAtMjMwNTk1Y2Q3YWE5IiwidCI6IjcwZGUxOTkyLTA3YzYtNDgwZi1hMzE4LWExYWZjYmEwMzk4MyIsImMiOjN9)

**No sign-in required · Click through all six pages · Explore the What-If model**

</div>

---

## ✨ Dashboard at a glance

| 🏥 Patients | 🛏️ Admissions | 💰 Claims | 🔁 Readmission | 💊 In stock | ✅ Quality |
|:---:|:---:|:---:|:---:|:---:|:---:|
| **37,780** | **66,773** | **$639M** | **10.10%** | **97.2%** | **65/65** |

> [!TIP]
> **The story in one line:** follow-up is only **30.9%**, and reaching **35%** would need about **2,692 additional timely follow-ups**.

A six-page Power BI portfolio report on patient outcomes, hospital financials, pharmacy inventory, risk, and data quality.


The screenshots below are from the final Power BI Desktop report. The complete Power BI project is open in this repository — report definition, semantic model, synthetic data, documentation, and scripts.

> [!IMPORTANT]
> **Synthetic data only.** Patient data is CMS DE-SynPUF Sample 1 synthetic Medicare claims. Pharmacy data was generated independently and is **never joined to patients**. 2010 is incomplete, so year trends that include it need care and are not treated as clean full-year comparisons.

## 📈 Headline numbers

| Measure | Result |
|---|---:|
| Patients | 37,780 |
| Admissions | 66,773 |
| Claim payments | $639M |
| Average length of stay | 5.61 days |
| Follow-up within 30 days | 30.9% (20,569 of 66,460 eligible discharges) |
| Strict follow-up | 28.1% |
| Median days to follow-up | 46 |
| Readmissions at 7 / 14 / 30 days | 3.2% / 5.6% / 10.1% |
| 30-day readmission: COPD / CHF / Diabetes | 11.4% / 11.3% / 10.7% |
| Pharmacy SKUs | 106 |
| In-stock rate | 97.2% |
| Inventory needing action | 14 in-stock SKUs under 7 days of cover, plus 3 out of stock |
| Inventory value | $1.81M |
| Sampled drug cost | $12.22M |
| Data-quality checks passed | 65 of 65 |

Data-quality findings are disclosed rather than hidden: **68** duplicate claims, **818** missing patient records, **95** missing diagnoses, and **2,160** zero payments.

## 🖥️ Explore the six pages

### 1️⃣ 🏥 Executive Overview

Patients, admissions, claim payments, length of stay, and readmission at a glance, with a monthly trend, claim-payment waterfall, admissions treemap, and measure-driven insight cards.

![Executive Overview](screenshots/01-executive-overview.jpg)

### 2️⃣ 🧭 Patient Journey & Outcomes

A funnel from admissions to eligible discharges, 30-day follow-up, and readmission. Follow-up is 30.9%, strict follow-up is 28.1%, and the median wait is 46 days.

![Patient Journey and Outcomes](screenshots/02-patient-journey.jpg)

### 3️⃣ 💰 Hospital Performance & Financials

Provider variation in admissions, payments, length of stay, and readmission, shown with a bubble scatter, provider matrix, payment trend, and provider ranking.

![Hospital Performance and Financials](screenshots/03-hospital-performance.jpg)

### 4️⃣ 💊 Pharmacy & Prescription Intelligence

Inventory health across 106 SKUs: 97.2% in stock, 14 in-stock SKUs under 7 days of cover plus 3 out of stock, a drug-cost Pareto, inventory treemap, gauge, and reorder table. This pharmacy data is synthetic and independent of the patient data.

![Pharmacy and Prescription Intelligence](screenshots/04-pharmacy.jpg)

### 5️⃣ 🎯 Advanced Analytics & Risk

Chronic-condition readmission, cost-band segmentation, age-group risk bubbles, and a What-If follow-up target model. At a 35.0% target, about 2,692 additional timely follow-ups are needed from the current 30.9%. Associations are not presented as causation, and this is not a clinical prediction model.

![Advanced Analytics and Risk](screenshots/05-advanced-analytics-risk.jpg)

### 6️⃣ ✅ Data Quality & Recommendations

A 65-of-65 checks gauge, the four disclosed findings above, methodology notes, and a prioritised action plan.

![Data Quality and Recommendations](screenshots/06-data-quality.jpg)

## 🛠️ Techniques

- Power BI Desktop report design with a consistent dark theme and page navigation
- DAX measures with explicit denominators for follow-up and readmission rates
- What-If parameter and sensitivity cards for the follow-up target
- Funnel, scatter and bubble charts, treemap, Pareto, gauges, matrix, waterfall, and trend views
- Synthetic-data and not-patient-joined disclosure in the report
- Data-quality checks and recommendations tied to measurable follow-up actions

## ⚠️ Honest caveats

- CMS DE-SynPUF Sample 1 is synthetic; there are no real patients.
- Pharmacy data was generated independently and is never patient-joined.
- 2010 is incomplete. Apparent changes into 2010 can reflect claim capture and follow-up coverage, not real improvement.
- Claim payments are payments, not hospital profit.
- Chronic-condition and risk views show association, not causation.

## 📂 Repository structure

- `HealthcarePowerBI.pbip` — Power BI project entry point
- `HealthcarePowerBI.Report/` — six-page report definition, theme, and visual resources
- `HealthcarePowerBI.SemanticModel/` — data model, DAX measures, relationships, and synthetic CSV data
- `docs/` — data dictionary, methodology, KPI documentation, validation, and recommendations
- `scripts/` — data preparation, DAX, SQL validation, and model scripts
- `screenshots/` — final dashboard pages

## 💻 Open locally

Open `HealthcarePowerBI.pbip` in Power BI Desktop, set the `DataFolder` parameter to the local `HealthcarePowerBI.SemanticModel/data` folder if prompted, then refresh.

---

<div align="center">

### 👩‍💻 Built by Suguna Garmidi
**Data Analyst · BI Analyst · Power BI · SQL · Python**

💙 *Turning healthcare data into clear, measurable actions.*

</div>

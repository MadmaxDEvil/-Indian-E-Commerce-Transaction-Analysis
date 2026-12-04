# Indian E-Commerce Transaction Analysis

**Exploratory data analysis of 2 million online-shopping transactions: returns, delivery, payments, regions, categories, customers and time trends.**

*PG-DBDA · Statistics & Data Insights capstone · C-DAC Kharghar, Navi Mumbai*
*Author: [Your Name] · Batch: [Your Batch] · [Submission date]*

---

## 1. Project at a glance

| | |
|---|---|
| **Dataset** | 2,030,000 raw rows, 30 columns (one row per order) |
| **After cleaning** | 2,000,000 unique orders, 48 columns (30,000 duplicates removed, 18 flag/derived columns added) |
| **Period** | 1 January 2022 to 31 December 2024 |
| **Scope** | 8 analysis modules (A to H), 44 business questions from the assignment brief |
| **Output** | 1 notebook, 1 cleaning script, 42 charts, 3 reports, cleaning log and before/after table |

**The one-line summary:** in this dataset, returns, delivery time, payment choices, order value, ratings and seasonality are almost identical across states, categories, customer segments and months. Many patterns the brief expects (for example Electronics returning far more than Books) are **not present in the data**, and the report says so with statistical tests instead of forcing a story.

---

## 2. Business questions

The analysis answers the five challenges set out in the assignment:

1. **Returns:** what drives the return rate, and is the 30-day window right?
2. **Delivery:** is on-time delivery uneven across states, categories and seasons?
3. **Payments:** how heavily do customers rely on cash on delivery (COD), and what could moving some of it to UPI save?
4. **Regions and categories:** where does revenue come from, and where is room to grow?
5. **Customers and time:** how do segments, loyalty members and seasons behave?

---

## 3. Key findings

| Area | Finding |
|---|---|
| **Returns** | Overall return rate is **15.03%** and flat across 2022-2024 (the brief expected a rise from 12% to 18%). No significant difference by category, state, return reason or seller rating (all p > 0.05). All returns occur within 30 days; 80% by day 25 (counted from order date). |
| **Delivery** | Delivery takes 3 to 15 days, evenly spread, with the same pattern in every state, category, month and route type. The "on-time %" depends only on the SLA chosen: 38.5% at 7 days, 76.9% at 12 days, 92.3% at 14 days. |
| **Payments** | The five payment modes each hold about 20% of orders (where recorded) in every state, segment and device. COD orders are **not** returned more often (15.07% vs 14.94% for UPI). Moving 20% of COD orders to UPI would save about **₹11 to ₹22 lakh a year** (assuming ₹50-100 per COD order). |
| **Regions** | Maharashtra and Delhi together make **27%** of revenue (the brief said 52-60%). States differ only in order volume; order value, ratings, delivery and returns are the same. |
| **Categories** | All 8 categories contribute about 12.5% of revenue each. Refunds remove **15% of sales (about ₹141 crore over 3 years)**. |
| **Customers** | 93% of customers ordered more than once (4.15 orders on average). Segments have the same order value and lifetime value (about ₹19,600). Loyalty members do not repeat-buy more than others. |
| **Time** | Revenue is flat at about ₹371 crore a year (growth between -0.25% and +0.26%). No seasonal peak, weekday effect or Diwali spike. |
| **Data quality** | The largest issue is that `order_status` contradicts `return_flag` on 29% of orders, so `return_flag` is used as the source of truth for returns. |

> Where the data shows no difference, the report states "no significant difference" and gives the p-value. A negative result is still a result.

---

## 4. Workflow

```mermaid
flowchart LR
    A[Raw CSV<br/>2.03M rows] --> B[Profile the data]
    B --> C[Clean in 5 phases<br/>data_cleaning.py]
    C --> D[Cleaned CSV +<br/>cleaning log]
    D --> E[Analysis A to H<br/>notebook]
    E --> F[Charts and<br/>statistical tests]
    F --> G[Reports and<br/>recommendations]
```

---

## 5. Data cleaning

**Principle: flag problems instead of silently deleting rows, keep the original values, and log every decision** (`reports/cleaning_log.csv`).

| Problem found | Orders | What we did and why |
|---|---|---|
| Duplicate `transaction_id` | 30,000 | Removed (they would double-count revenue) |
| Delivery date before order date | 32,210 | Rebuilt from `delivery_days` (always 3-15, so the date was the wrong field); every error was exactly -2 days |
| Invalid discount (-10% or 120%) | 190,616 | Discount set to missing and flagged; kept for return/delivery/payment analysis, excluded from price and revenue figures |
| `final_price` ≠ price × (1 - discount) | 90,578 | Recalculated; GST and refund recomputed from it |
| Negative shipping cost | 10,003 | Set to missing and flagged (not linked to returns, so not misclassified refunds) |
| Missing payment mode / loyalty status | 16.7% / 33.4% | Labelled "Unknown" instead of guessing |
| Missing ratings | 10% | Left missing (imputing would bias correlations) |
| `order_status` contradicts `return_flag` | 575,188 | Flagged; `return_flag` used for all return analysis |
| Returns dated before delivery / never delivered | 51,584 / 60,414 | Flagged only |

A before/after comparison is saved to `reports/before_after.csv`, and the script ends with automatic validation checks (no duplicates, no negative prices, no impossible dates).

---

## 6. Analysis modules

| Module | Topics | Method |
|---|---|---|
| **A. Returns** | Rate by category, state and seller rating; reasons; days to return | Chi-square, point-biserial correlation, percentiles |
| **B. Delivery** | On-time % under several SLAs; category, route and monsoon effects; link to ratings | Kruskal-Wallis, Welch t-test, Spearman |
| **C. Payments** | Mode mix by state, segment and device; COD returns; ₹ saving scenario | Chi-square, scenario table |
| **D. Regions** | Revenue, AOV, customers and returns by state; opportunity scenario | Kruskal-Wallis, index heatmap |
| **E. Categories** | Revenue share, illustrative profit, ratings, shipping, seasonality | Kruskal-Wallis, seasonal index |
| **F. Customers** | AOV, repeat buying, lifetime value, loyalty, device by segment | Mann-Whitney, chi-square |
| **G. Time series** | Monthly trend, seasonality, weekday effect, year-over-year growth | Linear trend, chi-square |
| **H. Anomalies** | Extreme prices, delays, sessions, GST, shipping | Distribution checks, IQR rule |

### Selected charts

| Returns by category | Payment mix | Revenue by state |
|---|---|---|
| ![Returns by category](visualizations/A1_return_by_category.png) | ![Payment distribution](visualizations/C1_payment_distribution.png) | ![Revenue by state](visualizations/D1_revenue_by_state.png) |

| Days to return | Year-over-year | Data quality issues |
|---|---|---|
| ![Days to return](visualizations/A5_days_to_return.png) | ![Year over year](visualizations/G4_year_over_year.png) | ![Data quality](visualizations/H6_data_quality_summary.png) |

All 42 charts are in [`visualizations/`](visualizations/).

---

## 7. Statistical approach

With 2 million rows, even tiny gaps can look "significant", so every comparison reports **both the size of the gap and a p-value**.

- **Chi-square test:** are two categories related (e.g. state and return)?
- **Kruskal-Wallis / Mann-Whitney / Welch t-test:** do averages differ between groups?
- **Point-biserial and Spearman correlation:** is a rating linked to returns or delivery time?
- **Seasonal index:** revenue per day relative to the average month (removes the "short February" effect).
- **IQR rule:** flags statistical price outliers (used with judgment, not blindly).

Associations are never presented as proof of cause. When many tests are run, an occasional p-value below 0.05 can occur by chance; for example, return rate by month gives p = 0.02, but the gap is only 0.45 points and is treated as noise.

---

## 8. Repository structure

```
Indian-Ecommerce-Analysis/
├── data/                         # local only (excluded from GitHub)
│   ├── ecommerce-transactions-raw.csv
│   └── ecommerce-transactions-cleaned.csv
├── notebooks/
│   └── capstone-eda.ipynb        # full pipeline with narrative
├── scripts/
│   └── data_cleaning.py          # reusable cleaning functions
├── reports/
│   ├── cleaning_log.csv          # every cleaning decision
│   ├── before_after.csv          # quality metrics before vs after
│   ├── Data_Cleaning_Report.pdf
│   ├── EDA_Report.pdf
│   └── Executive_Summary.pdf
├── visualizations/               # 42 PNG charts
├── requirements.txt
├── .gitignore
└── README.md
```

---

## 9. How to run

**Requirements:** Python 3.10+ and about 8 GB of RAM (the full pipeline peaks around 2-3 GB).

1. **Get the code**
   ```
   git clone https://github.com/<your-username>/Indian-Ecommerce-Analysis.git
   cd Indian-Ecommerce-Analysis
   ```
2. **Install the libraries**
   ```
   python -m pip install -r requirements.txt
   ```
3. **Add the dataset** (not stored in this repo) at `data/ecommerce-transactions-raw.csv`.
4. **Option A: run only the cleaning script** (about 1-2 minutes)
   ```
   python scripts/data_cleaning.py
   ```
   This writes the cleaned CSV, `cleaning_log.csv` and `before_after.csv`.
5. **Option B: run the full notebook**
   ```
   python -m notebook
   ```
   Open `notebooks/capstone-eda.ipynb` and run the cells from top to bottom with **Shift + Enter**. Each section loads only the columns it needs, which keeps memory use low.

---

## 10. Deliverables

| Deliverable | File |
|---|---|
| Analysis notebook | `notebooks/capstone-eda.ipynb` |
| Cleaning script | `scripts/data_cleaning.py` |
| Cleaned dataset | `data/ecommerce-transactions-cleaned.csv` (local) |
| Data Cleaning Report (2-3 pages) | `reports/Data_Cleaning_Report.pdf` |
| EDA Report (5-7 pages) | `reports/EDA_Report.pdf` |
| Executive Summary (1 page) | `reports/Executive_Summary.pdf` |
| Charts | `visualizations/` |

---

## 11. Assumptions and limitations

- **Revenue** uses the brief's formula (final price × quantity × 1.18) on the 90.5% of orders with a trustworthy price. Real GST rates in the data are 5%, 12% or 18% by category, so this is an approximation of gross transaction value, not net revenue.
- **Profit** cannot be calculated: the dataset has no cost-of-goods column. The profit chart uses an *assumed* 70% product cost and is labelled as an illustration.
- **COD saving** uses the brief's assumed ₹50-100 handling cost per order (the data contains no real COD cost) and assumes UPI adds no cost. It is a scenario, not a forecast.
- **Regional opportunity** (about ₹18 crore a year if Rajasthan, Madhya Pradesh and Punjab reached Haryana's share) is a scenario, not a prediction.
- **On-time delivery** needs a promised delivery date, which the data lacks, so results are shown for several SLAs (7, 10, 12 and 14 days).
- **Customer attributes** (segment, loyalty, device) change from order to order for 85% of customers, so customer-level results use the latest order. Customer counts by state overlap.
- **Lifetime value** is observed spending over three years, not a prediction.
- **Urban vs rural** cannot be determined from state codes, and exact distances are unavailable, so same-state vs interstate is used as a distance proxy.
- **Shipping cost** contains only ₹0 (and errors), so shipping differences between categories cannot be assessed.

---

## 12. Tools

Python · pandas · NumPy · SciPy · Matplotlib · Jupyter Notebook · Git and GitHub

<!-- If your course requires you to disclose AI-tool assistance, add that statement here. -->

*Created for the PG-DBDA Statistics & Data Insights capstone at C-DAC Kharghar.*

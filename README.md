# DeliveryGuard AI — Logistics Early Warning & Intelligence System

**DATA THIRAN Hackathon | Problem Statement DT-LSC-09: Flag Orders at Risk of Late Delivery**

---

## 1. Official Problem Statement & Objective
- **Problem Statement (DT-LSC-09):** Use information available at order time to identify patterns associated with late deliveries across products, shipping modes, or regions.
- **Background:** Late deliveries are costly to e-commerce marketplaces and damaging to buyer retention. Identifying delay-associated patterns at order placement enables operations teams to take proactive mitigation steps before parcel delivery slips.
- **Expected Outputs:**
  1. Order-time factors associated with delays
  2. Delay analysis across products, shipping modes, and regions
  3. Optional predictive analysis with suitable chronological evaluation
  4. Operational recommendations with empirical evidence

---

## 2. Core Architecture & Workflow

```mermaid
flowchart TD
    A[Raw Olist CSVs in data/raw/] --> B[ETL & Cohort Filter: 96,470 Eligible Orders]
    B --> C[Statistical Delay Analysis: Product, Region, Shipping Proxies, Factor Rankings]
    C --> D[Reports & Analysis Artefacts in reports/analysis/]
    C --> E[Rule-Based Operational Recommendations: analysis/recommendations.py]
    B --> F[Chronological Split: 70% Train / 10% Val / 20% Held-Out Test]
    F --> G[Baseline Random Forest & Candidate Models Evaluation]
    G --> H[Model Evaluation Diagnostics: reports/model_evaluation.json]
    D & E & H --> I[Flask REST API: run_all.py / wsgi.py]
    I --> J[Logistics Intelligence Command Dashboard: /]
```

### Endpoints Overview
| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Interactive logistics intelligence command dashboard |
| `/api/health` | `GET` | Health check and system verification |
| `/api/metrics` | `GET` | Saved baseline random-holdout evaluation metrics |
| `/api/comparison` | `GET` | Phase 1 chronological comparison report |
| `/api/predict` | `POST` | Order-time parameter risk scoring (strict post-order shielding) |
| `/api/analytics/overview` | `GET` | Cohort breakdown, total orders analyzed, on-time vs late count |
| `/api/analytics/by-category` | `GET` | Product category delay rates, Wilson 95% CIs, lift, FDR p-values |
| `/api/analytics/by-region` | `GET` | Regional comparisons (customer states, macro-regions, route pairs) |
| `/api/analytics/by-shipping` | `GET` | Order-time logistics proxies (interstate vs intrastate, freight bins) |
| `/api/analytics/factors` | `GET` | Factor association ranking (Cramér's V, Point-Biserial r) |
| `/api/analytics/recommendations` | `GET` | Programmatically derived operational actions with sample sizes |
| `/api/analytics/model-evaluation`| `GET` | Model comparison, alert budgets (top 1%, 5%, 10%), calibration curve |

---

## 3. Dataset & Target Definition

- **Dataset Provenance:** Brazilian E-Commerce Public Dataset by Olist (99,441 marketplace orders from 2016 to 2018).
- **Target Definition:**
  $$\text{late\_delivery} = \begin{cases} 1 & \text{if } \text{order\_delivered\_customer\_date} > \text{order\_estimated\_delivery\_date} \\ 0 & \text{if } \text{order\_delivered\_customer\_date} \le \text{order\_estimated\_delivery\_date} \end{cases}$$
- **Boundary Handling:** Strict inequality ($>$). Delivery exactly on the estimated date is classified as On-Time ($0$).
- **Eligible Cohort:** 96,470 orders with delivered status and non-null purchase, estimated, and customer delivery timestamps.
  - On-Time Orders: 88,644 (91.89%)
  - Late Orders: 7,826 (8.11%)
  - 95% Wilson Confidence Interval: $[8.0\%, 8.3\%]$
- **Excluded Orders:** 2,971 records (2,965 orders missing customer delivery dates due to cancellations, in-transit status, or system errors; 6 orders missing timestamps). Documented in `reports/target_definition.md`.

---

## 4. Zero Data Leakage Policy

To guarantee real-world integrity, only parameters known when the customer clicks "Buy" are admitted:
- **Permitted Features (16):** `item_count`, `order_price`, `freight_value`, `seller_count`, `payment_value`, `payment_installments`, `payment_type`, `purchase_month`, `purchase_dayofweek`, `purchase_hour`, `purchase_is_weekend`, `customer_state`, `customer_city`, `seller_state`, `seller_city`, `product_category_name`.
- **Strictly Blocked Post-Order Fields:** `order_delivered_customer_date`, `order_delivered_carrier_date`, `shipping_limit_date`, `order_approved_at`, `review_score`, `review_comment_message`, `review_comment_title`.
- **API Guardrails:** Any request to `/api/predict` containing any post-order field is rejected with HTTP `400 Bad Request`. Documented in `reports/leakage_audit.md`.

---

## 5. Summary of Delay Analysis Findings

### Expected Output 1: Order-Time Factor Rankings
Ranked by effect size against late delivery:
1. **Purchase Calendar Month** (Cramér's $V = 0.1643$): Strong seasonality; spike during Q1 post-holiday logistics congestion.
2. **Customer Destination State** (Cramér's $V = 0.1287$): Severe disparity between Southeast hubs and peripheral regions.
3. **Customer Macro-Region** (Cramér's $V = 0.0742$): North and Northeast face systemic transport friction.
4. **Promised Delivery Window** ($r_{pb} = -0.060$): Shorter checkout promises correlate with higher late arrival.
5. **Seller State** (Cramér's $V = 0.0585$) & **Intrastate vs Interstate** (Cramér's $V = 0.0562$).
*Disclaimer: All rankings represent statistical association, NOT causal proof.*

### Expected Output 2: Three Required Dimensions
1. **Products:** Categories with consistently elevated delays across observation windows include **Audio** (13.1% late, $n=344$, lift 1.61x, BH adjusted $p = 0.024$) and **Electronics** (9.8% late, $n=2,507$, lift 1.21x, $p = 0.024$).
2. **Regions:** Dramatic fulfillment bottlenecks in peripheral states: **Alagoas (AL)** (23.9% late, lift 2.95x, $n=397$), **Maranhão (MA)** (19.7% late, lift 2.42x, $n=717$), and high-volume **Rio de Janeiro (RJ)** (13.5% late, $n=12,350$). The top trunk line **SP $\rightarrow$ RJ** incurs a 15.5% late rate across $n=8,158$ parcels.
3. **Shipping Modes (Order-Time Proxies):** True carrier tiers do not exist in the Olist dataset (documented in `reports/unavailable_comparisons.md`). Valid order-time proxies show **Interstate orders** suffer a 9.3% delay rate ($n=61,769$) vs 6.1% for **Intrastate local orders** ($n=34,701$, relative risk 1.14x, $p < 0.0001$). High freight burden ($> 50\%$ of price) correlates with increased delivery failure.

---

## 6. Predictive Modeling & Evaluation (Output 3)

### Dual-Reporting Transparency
| Model & Split | Precision | Recall | F1 | PR-AUC | ROC-AUC | Note |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Random Forest Baseline** (Random Holdout 80/20) | 0.112 | 0.822 | 0.198 | 0.222 | 0.713 | Optimistic; mixes future orders into training |
| **Random Forest** (Chronological Test Latest 20%) | **0.044** | **0.181** | **0.071** | **0.049** | **0.453** | Honest time-series forward evaluation |
| **Logistic Regression (Balanced)** (Chrono Test) | 0.056 | 0.214 | 0.088 | 0.057 | 0.496 | Linear baseline |
| **HistGradientBoosting** (Chrono Test) | 0.056 | 0.134 | 0.079 | 0.061 | 0.536 | Gradient boosted tree |
| **Trivial Majority Class** (Predicts All On-Time) | 0.000 | 0.000 | 0.000 | 0.053 | 0.500 | Benchmark baseline |

### Operational Alert Budgets (Random Forest on Held-Out Test Set)
Flagging only the top $k\%$ of highest-risk orders:
- **Top 1% Flagged ($n=192$):** Precision 6.2%, Lift 1.18x over random, 180 false alarms.
- **Top 5% Flagged ($n=964$):** Precision 5.6%, Lift 1.06x over random, 910 false alarms.
- **Top 10% Flagged ($n=1,929$):** Precision 4.8%, Recall 9.0%, 1,837 false alarms.

### Why Order-Time Delay Prediction Has Inherent Limits
1. **Severe Class Imbalance:** 94.7% of forward orders arrive on time.
2. **Temporal Drift:** Test late rate dropped to 5.3% vs 9.0% in training.
3. **Information Bottleneck:** Physical transit failures (courier strikes, bad weather, local sorting depot jams) occur days after order checkout and cannot be foreseen at order placement without data leakage.
*Decision:* Retain baseline model, label predictive scores as experimental risk estimates, and prioritize operational recommendations.

---

## 7. Operational Recommendations (Output 4)

Programmatically generated in `reports/analysis/operational_recommendations.json`:
1. **Product Lead Time Extension (Audio & Electronics):** Audit seller pick/pack cutoffs for categories with $> 1.20x$ delay lift ($p < 0.05$). Extend default promised window by 24-48h.
2. **Regional Fulfillment Hubs (Northeast Brazil):** Re-negotiate carrier SLAs for high-delay destinations (AL 23.9%, MA 19.7%).
3. **SP $\rightarrow$ RJ Trunk Corridor Optimization:** High-volume lane ($n=8,158$) with 15.5% late rate requires direct nightly line-haul transfers bypassing intermediate depots.
4. **Cross-State Window Differentiation:** Differentiate promised delivery estimates between intrastate (6.1% late) and interstate (9.3% late) orders.
5. **Conservative Alert Triage Policy:** At 5% alert budget, $> 90\%$ of flagged orders arrive on time. Prohibit automated punitive penalties; restrict AI alerts to non-punitive seller dispatch reminders.

---

## 8. Windows PowerShell Launch Instructions

```powershell
# Navigate to project root
cd C:\Users\user\Desktop\DeliveryGuardAI

# Activate virtual environment
.\.venv\Scripts\Activate.ps1

# Run full test suite (30 automated tests)
python -m pytest -v

# Run the acceptance verification gate script
python scripts\verify_requirements.py

# Launch the interactive dashboard and API
python run_all.py api
# Open your browser at: http://127.0.0.1:5000
```

---

## 9. 7-Step Judge Demonstration Flow

1. **Step 1: Problem Introduction:** Introduce DT-LSC-09 — identifying delay patterns at order time without future leakage.
2. **Step 2: Real Historical Delay Overview:** Show the Overview tab with 96,470 orders, 8.11% late rate, and excluded record accounting.
3. **Step 3: Multi-Dimensional Delay Analytics:** Explore Delay Analytics tab:
   - Product categories with sample sizes ($n$) and Wilson CIs.
   - Regional bottlenecks (AL 23.9%, RJ 13.5%, SP->RJ lane 15.5%).
   - Shipping proxies (interstate vs intrastate fulfillment).
4. **Step 4: Factor Association Ranking (Output 1):** Show ranked effect sizes (Cramér's V) and explain the association vs causation distinction.
5. **Step 5: Order Risk Assessment (Output 3):** Test the live risk calculator with Local SP (Low Risk) vs Cross-State SC->AM (Elevated Risk). Show the observed facts and suggested operational checks.
6. **Step 6: Honest Model Evaluation (Output 3):** Show the Model Evaluation tab comparing optimistic random holdout vs weak chronological forward test (PR-AUC 0.049) and alert budget false alarm costs.
7. **Step 7: Evidence-Based Operational Actions (Output 4):** Present the 6 programmatic recommendations and state limitations honestly.

---

## 10. Judge Q&A Defense Guide

- **Q: Why are chronological test metrics (PR-AUC 0.049) lower than the random split (0.222)?**
  - **A:** Random splits leak future macro-conditions and city distributions into training. Forward chronological evaluation exposes real-world distribution drift and proves order-time features have finite predictive power without transit telemetry.
- **Q: Where is the shipping mode comparison?**
  - **A:** The Brazilian Olist dataset contains no carrier service level attribute. Rather than fabricating shipping tiers, we documented this limitation in `reports/unavailable_comparisons.md` and implemented verified order-time proxies (interstate vs local, freight ratio, delivery window).
- **Q: Does product category cause shipping delays?**
  - **A:** No. Our rankings measure statistical association (Cramér's V), not causality. Fragile packaging or seller preparation delays may confound category associations.
- **Q: Should operations auto-cancel orders flagged as high risk?**
  - **A:** Absolutely not. As demonstrated in our Alert Budget analysis, at a 5% alert budget, 94% of flagged orders arrive on time. We recommend low-friction triage (automated seller reminders) rather than disruptive penalties.

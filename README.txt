DeliveryGuard AI — DATA THIRAN prototype
========================================

Experimental late-delivery risk estimate for marketplace orders.
Not a production system. A score is not a guaranteed delay.

Problem
-------
Some Olist orders arrive after the promised date. Operations staff need an
order-time warning so they can check seller readiness and shipping, not a
claim that the model can prevent delays.

Approach
--------
1. Build one row per delivered order from public Olist CSVs.
2. Target: delivered_customer_date > estimated_delivery_date.
3. Features: item/payment aggregates, purchase calendar fields, customer and
   seller geography, product category, payment type. No actual delivery
   timestamps and no review scores are used as inputs.
4. Train a Random Forest (class_weight balanced_subsample).
5. Serve a Flask dashboard and JSON API.

Architecture / data flow
------------------------
CSV files in data/raw/
  -> run_all.build_frame() (merges + late_delivery label)
  -> city grouping + sklearn pipeline
  -> models/deliveryguard_model.joblib
  -> Flask create_app()
       GET  /                         interactive command dashboard
       GET  /api/health
       GET  /api/metrics              saved random-holdout metrics (unchanged)
       GET  /api/comparison           Phase 1 chronological experiment
       POST /api/predict              order-time JSON -> risk score & facts
       GET  /api/analytics/overview   cohort metrics, on-time vs late counts
       GET  /api/analytics/by-category product category delay rates & CIs
       GET  /api/analytics/by-region  customer & seller state, corridor lanes
       GET  /api/analytics/by-shipping order-time shipping proxies
       GET  /api/analytics/factors    order-time factor rankings (Cramer's V)
       GET  /api/analytics/recommendations evidence-based operational actions
       GET  /api/analytics/model-evaluation candidate models & alert budgets

Windows PowerShell (from C:\Users\user\Desktop\DeliveryGuardAI)
----------------------------------------------------------------
# One-time: activate existing .venv
.\.venv\Scripts\Activate.ps1

# Run full automated test suite (30 unit & integration tests)
python -m pytest -v

# Run acceptance verification gate (programmatically recomputes checks)
python scripts\verify_requirements.py

# Launch dashboard + API
python run_all.py api
# Then open http://127.0.0.1:5000

Dataset files expected in data\raw\
-----------------------------------
olist_orders_dataset.csv
olist_order_items_dataset.csv
olist_customers_dataset.csv
olist_sellers_dataset.csv
olist_products_dataset.csv
olist_order_payments_dataset.csv
Source: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

Demo scenario
-------------
1. Activate the venv and run: python run_all.py api
2. Open http://127.0.0.1:5000
3. Leave the default form values (SP customer and seller, 1 item) and click
   "Estimate delay risk".
4. Read risk level, probability, experimental caveat, observed inputs, and
   suggested checks. Suggestions are not guaranteed fixes.
5. On the right, compare:
   - Random holdout (saved baseline, optimistic)
   - Chronological latest 20% (weak, more honest)

Example API call
----------------
Invoke-RestMethod http://127.0.0.1:5000/api/health
Invoke-RestMethod http://127.0.0.1:5000/api/metrics
$body = @{
  item_count=1; order_price=120; freight_value=20; seller_count=1
  payment_value=140; payment_installments=1; purchase_month=8
  purchase_dayofweek=2; purchase_hour=14; purchase_is_weekend=0
  customer_state="SP"; customer_city="sao paulo"
  seller_state="SP"; seller_city="sao paulo"
  product_category_name="beleza_saude"; payment_type="credit_card"
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/predict -ContentType "application/json" -Body $body

Measured results (do not mix these two evaluations)
---------------------------------------------------
Random stratified holdout of the SAVED baseline model (threshold 0.40, kept
for the demo and not claimed optimal):
  Rows used: 96,470    Late rate: 8.1%
  Precision: 0.112     Recall: 0.822     F1: 0.198
  ROC-AUC: 0.713       PR-AUC: 0.222
  Confusion matrix [[TN, FP], [FN, TP]]: [[7550, 10179], [278, 1287]]
  Note: this split mixes later purchases into training.

Chronological experiment (new model, baseline files not replaced):
  Train 70% / val 10% / latest test 20% by purchase time
  Late rates: train 9.0% / val 7.3% / test 5.3%
  Threshold 0.45 chosen on validation (max F1), not on test
  Latest-test precision: 0.044
  Latest-test recall:    0.199
  Latest-test F1:        0.072
  Latest-test PR-AUC:    0.049
  These numbers are weak. The prototype does not reliably predict future delays.

Limitations
-----------
- Random-split metrics overstate forward performance.
- Baseline city grouping was fit on all rows before the split (leak).
- Training uses only delivered orders (selection bias).
- Precision is low at the demo threshold; many on-time orders are flagged.
- No cloud deployment and no hardware integration.
- Do not send customer personal identifiers; the demo uses coarse geography.

Judge-facing summary
--------------------
Problem: warn operations about late-delivery risk at order time.
Method: Random Forest on Olist order-time features; Flask demo.
Result: usable demo with honest dual reporting. Random-holdout recall is high
but precision is 0.112; a time-based evaluation is much weaker (PR-AUC 0.049).
Limitation: experimental prototype, not production-ready.
Next: train-only preprocessing, a validation-chosen operating point, and
better handling of delay-rate drift over time.

Backup of run_all.py before Step 6: archive\backups\run_all.py.pre_step6.bak

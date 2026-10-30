from __future__ import annotations

import json
import sys
from pathlib import Path
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    classification_report, confusion_matrix, roc_auc_score,
    average_precision_score, precision_score, recall_score, f1_score
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.ensemble import RandomForestClassifier
from flask import Flask, request, jsonify, render_template_string, render_template

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
MODELS = ROOT / "models"
REPORTS = ROOT / "reports"
MODEL_PATH = MODELS / "deliveryguard_model.joblib"
METRICS_PATH = REPORTS / "metrics.json"
COMPARISON_PATH = REPORTS / "phase1_comparison.json"
HTML_PATH = ROOT / "dashboard.html"
POST_ORDER_FIELDS = {
    "order_delivered_customer_date",
    "order_delivered_carrier_date",
    "review_score",
    "review_comment_message",
    "review_comment_title",
    "shipping_limit_date",
    "order_approved_at",
}

REQUIRED = {
    "orders": "olist_orders_dataset.csv",
    "items": "olist_order_items_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
}

def load_csv(key):
    path = RAW / REQUIRED[key]
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path.name}. Download/extract the Olist dataset and place it in {RAW}"
        )
    return pd.read_csv(path)

FEATURE_COLS = [
    "item_count", "order_price", "freight_value", "seller_count",
    "payment_value", "payment_installments", "purchase_month",
    "purchase_dayofweek", "purchase_hour", "purchase_is_weekend",
    "customer_state", "customer_city", "seller_state", "seller_city",
    "product_category_name", "payment_type",
]
CITY_COLS = ["customer_city", "seller_city"]
SAMPLE_ORDER = {
    "item_count": 1,
    "order_price": 120,
    "freight_value": 20,
    "seller_count": 1,
    "payment_value": 140,
    "payment_installments": 1,
    "purchase_month": 8,
    "purchase_dayofweek": 2,
    "purchase_hour": 14,
    "purchase_is_weekend": 0,
    "customer_state": "SP",
    "customer_city": "sao paulo",
    "seller_state": "SP",
    "seller_city": "sao paulo",
    "product_category_name": "beleza_saude",
    "payment_type": "credit_card",
}
THRESHOLD_GRID = [round(x, 2) for x in np.linspace(0.20, 0.80, 13)]


def build_frame():
    """Order-time features plus late-delivery target. Outcome timestamps are not features."""
    orders = load_csv("orders")
    items = load_csv("items")
    customers = load_csv("customers")
    sellers = load_csv("sellers")
    products = load_csv("products")
    payments = load_csv("payments")

    orders["order_purchase_timestamp"] = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce")
    orders["order_estimated_delivery_date"] = pd.to_datetime(orders["order_estimated_delivery_date"], errors="coerce")
    orders["order_delivered_customer_date"] = pd.to_datetime(orders["order_delivered_customer_date"], errors="coerce")

    items["price"] = pd.to_numeric(items["price"], errors="coerce").fillna(0)
    items["freight_value"] = pd.to_numeric(items["freight_value"], errors="coerce").fillna(0)
    item_agg = items.groupby("order_id").agg(
        item_count=("order_item_id", "count"),
        order_price=("price", "sum"),
        freight_value=("freight_value", "sum"),
        seller_count=("seller_id", "nunique"),
        first_seller_id=("seller_id", "first"),
        first_product_id=("product_id", "first"),
    ).reset_index()

    payments["payment_value"] = pd.to_numeric(payments["payment_value"], errors="coerce").fillna(0)
    payments["payment_installments"] = pd.to_numeric(payments["payment_installments"], errors="coerce").fillna(0)
    pay_agg = payments.groupby("order_id").agg(
        payment_value=("payment_value", "sum"),
        payment_installments=("payment_installments", "max"),
        payment_type=("payment_type", "first"),
    ).reset_index()

    data = orders.merge(item_agg, on="order_id", how="left")
    data = data.merge(pay_agg, on="order_id", how="left")
    data = data.merge(customers[["customer_id", "customer_state", "customer_city"]], on="customer_id", how="left")
    data = data.merge(
        sellers[["seller_id", "seller_state", "seller_city"]].rename(columns={"seller_id": "first_seller_id",
                                                                                "seller_state": "seller_state",
                                                                                "seller_city": "seller_city"}),
        on="first_seller_id", how="left"
    )
    data = data.merge(
        products[["product_id", "product_category_name"]].rename(columns={"product_id": "first_product_id"}),
        on="first_product_id", how="left"
    )

    data = data[
        data["order_status"].eq("delivered")
        & data["order_delivered_customer_date"].notna()
        & data["order_estimated_delivery_date"].notna()
        & data["order_purchase_timestamp"].notna()
    ].copy()

    data["late_delivery"] = (
        data["order_delivered_customer_date"] > data["order_estimated_delivery_date"]
    ).astype(int)

    purchase = data["order_purchase_timestamp"]
    data["purchase_month"] = purchase.dt.month
    data["purchase_dayofweek"] = purchase.dt.dayofweek
    data["purchase_hour"] = purchase.dt.hour
    data["purchase_is_weekend"] = (purchase.dt.dayofweek >= 5).astype(int)

    for col in FEATURE_COLS:
        if col not in data:
            data[col] = np.nan
    return data.reset_index(drop=True)


def apply_city_grouping(X, top_maps=None, top_n=80):
    """Collapse rare cities. If top_maps is omitted, maps are fit on X (full-data fit leaks test info)."""
    X = X.copy()
    maps = {} if top_maps is None else {col: pd.Index(vals) for col, vals in top_maps.items()}
    for col in CITY_COLS:
        X[col] = X[col].fillna("unknown").astype(str).str.lower().str.strip()
        if col not in maps:
            maps[col] = X[col].value_counts().head(top_n).index
        X[col] = X[col].where(X[col].isin(maps[col]), "other")
    return X, {col: idx.tolist() for col, idx in maps.items()}


def make_model(X):
    numeric = X.select_dtypes(include=["number", "bool"]).columns.tolist()
    categorical = [c for c in X.columns if c not in numeric]
    preprocessor = ColumnTransformer([
        ("num", Pipeline([("imputer", SimpleImputer(strategy="median")),
                          ("scaler", StandardScaler())]), numeric),
        ("cat", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")),
                          ("onehot", OneHotEncoder(handle_unknown="ignore", min_frequency=10))]), categorical),
    ])
    return Pipeline([
        ("preprocess", preprocessor),
        ("classifier", RandomForestClassifier(
            n_estimators=180, max_depth=16, min_samples_leaf=3,
            class_weight="balanced_subsample", random_state=42, n_jobs=-1
        ))
    ])


def build_dataset():
    """Baseline dataset: city grouping is fit on all rows, matching the original training path."""
    data = build_frame()
    X = data[FEATURE_COLS].copy()
    y = data["late_delivery"].copy()
    X, _ = apply_city_grouping(X)
    model = make_model(X)
    return X, y, model, FEATURE_COLS, len(data), data["order_purchase_timestamp"].copy()


def threshold_metrics(y_true, probs, threshold):
    preds = (np.asarray(probs) >= threshold).astype(int)
    y_true = np.asarray(y_true)
    return {
        "threshold": float(threshold),
        "precision": float(precision_score(y_true, preds, zero_division=0)),
        "recall": float(recall_score(y_true, preds, zero_division=0)),
        "f1": float(f1_score(y_true, preds, zero_division=0)),
        "predicted_positive_rate": float(preds.mean()),
        "confusion_matrix": confusion_matrix(y_true, preds, labels=[0, 1]).tolist(),
    }


def ranking_metrics(y_true, probs):
    y_true = np.asarray(y_true)
    return {
        "roc_auc": float(roc_auc_score(y_true, probs)),
        "pr_auc": float(average_precision_score(y_true, probs)),
        "late_rate": float(np.mean(y_true)),
        "n_rows": int(len(y_true)),
    }


def select_threshold_by_f1(y_val, probs_val, grid=THRESHOLD_GRID):
    scored = [threshold_metrics(y_val, probs_val, t) for t in grid]
    best = max(scored, key=lambda row: (row["f1"], row["threshold"]))
    return best, scored

def train():
    MODELS.mkdir(exist_ok=True)
    REPORTS.mkdir(exist_ok=True)
    X, y, model, feature_cols, row_count, _purchase = build_dataset()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    model.fit(X_train, y_train)
    probs = model.predict_proba(X_test)[:, 1]
    threshold = 0.40
    preds = (probs >= threshold).astype(int)

    metrics = {
        "rows_used": int(row_count),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "late_rate": float(y.mean()),
        "threshold": threshold,
        "precision": float(precision_score(y_test, preds, zero_division=0)),
        "recall": float(recall_score(y_test, preds, zero_division=0)),
        "f1": float(f1_score(y_test, preds, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_test, probs)),
        "pr_auc": float(average_precision_score(y_test, probs)),
        "confusion_matrix": confusion_matrix(y_test, preds).tolist(),
        "classification_report": classification_report(y_test, preds, output_dict=True, zero_division=0),
        "feature_columns": feature_cols,
        "note": "Prototype metrics on a random holdout split; not a production guarantee."
    }
    joblib.dump({"model": model, "feature_cols": feature_cols, "threshold": threshold}, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("\n=== DeliveryGuard AI training complete ===")
    print(f"Rows used: {row_count:,}")
    print(f"Late delivery rate: {y.mean():.1%}")
    print(f"Precision: {metrics['precision']:.3f} | Recall: {metrics['recall']:.3f} | F1: {metrics['f1']:.3f}")
    print(f"ROC-AUC: {metrics['roc_auc']:.3f} | PR-AUC: {metrics['pr_auc']:.3f}")
    print(f"Confusion matrix [[TN, FP], [FN, TP]]: {metrics['confusion_matrix']}")
    print(f"Model saved: {MODEL_PATH}")
    print(f"Metrics saved: {METRICS_PATH}")


def compare():
    """Evaluate the saved baseline model and a time-based split. Does not overwrite metrics.json or the saved model."""
    REPORTS.mkdir(exist_ok=True)
    if not MODEL_PATH.exists():
        raise FileNotFoundError("Model not found. Run: python run_all.py train")

    X, y, _model, feature_cols, row_count, purchase = build_dataset()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    bundle = joblib.load(MODEL_PATH)
    probs_test = bundle["model"].predict_proba(X_test)[:, 1]
    baseline_threshold = float(bundle.get("threshold", 0.40))
    random_split = {
        "description": (
            "Existing saved model scored on the original random stratified holdout. "
            "City grouping was fit on all rows before the split (same as training). "
            "This grid is a diagnostic; the test set is not used to change the saved threshold."
        ),
        "split": "random_stratified_80_20",
        "rows_used": int(row_count),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "feature_columns": feature_cols,
        "saved_threshold": baseline_threshold,
        **ranking_metrics(y_test, probs_test),
        "thresholds": [threshold_metrics(y_test, probs_test, t) for t in THRESHOLD_GRID],
        "at_saved_threshold": threshold_metrics(y_test, probs_test, baseline_threshold),
    }

    data = build_frame().sort_values("order_purchase_timestamp").reset_index(drop=True)
    n = len(data)
    train_end = int(n * 0.70)
    val_end = int(n * 0.80)
    train_df = data.iloc[:train_end]
    val_df = data.iloc[train_end:val_end]
    test_df = data.iloc[val_end:]

    X_tr = train_df[FEATURE_COLS].copy()
    X_va = val_df[FEATURE_COLS].copy()
    X_te = test_df[FEATURE_COLS].copy()
    X_tr, city_maps = apply_city_grouping(X_tr)
    X_va, _ = apply_city_grouping(X_va, top_maps=city_maps)
    X_te, _ = apply_city_grouping(X_te, top_maps=city_maps)
    y_tr = train_df["late_delivery"]
    y_va = val_df["late_delivery"]
    y_te = test_df["late_delivery"]

    chrono_model = make_model(X_tr)
    chrono_model.fit(X_tr, y_tr)
    probs_va = chrono_model.predict_proba(X_va)[:, 1]
    probs_te = chrono_model.predict_proba(X_te)[:, 1]
    chosen, val_grid = select_threshold_by_f1(y_va, probs_va)

    chrono_split = {
        "description": (
            "New model trained on the earliest 70% of purchases. Threshold is chosen on the next 10% "
            "(validation) by maximum F1, ties broken by higher threshold. The latest 20% is used only "
            "for final evaluation. City grouping is fit on training rows only."
        ),
        "split": "chronological_70_10_20_by_purchase_time",
        "rows_used": int(n),
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "train_time_min": str(train_df["order_purchase_timestamp"].min()),
        "train_time_max": str(train_df["order_purchase_timestamp"].max()),
        "val_time_min": str(val_df["order_purchase_timestamp"].min()),
        "val_time_max": str(val_df["order_purchase_timestamp"].max()),
        "test_time_min": str(test_df["order_purchase_timestamp"].min()),
        "test_time_max": str(test_df["order_purchase_timestamp"].max()),
        "train_late_rate": float(y_tr.mean()),
        "val_late_rate": float(y_va.mean()),
        "test_late_rate": float(y_te.mean()),
        "threshold_selection": {
            "rule": "max F1 on validation; ties -> higher threshold",
            "chosen_threshold": chosen["threshold"],
            "validation_grid": val_grid,
            "validation_at_chosen": chosen,
        },
        "test_ranking": ranking_metrics(y_te, probs_te),
        "test_at_chosen_threshold": threshold_metrics(y_te, probs_te, chosen["threshold"]),
        "test_at_saved_baseline_threshold_0.40": threshold_metrics(y_te, probs_te, 0.40),
        "note": (
            "Chronological metrics are a separate experiment. They were not written to reports/metrics.json "
            "and did not replace models/deliveryguard_model.joblib."
        ),
    }

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "baseline_file_left_unchanged": str(METRICS_PATH),
        "model_file_left_unchanged": str(MODEL_PATH),
        "random_split_existing_model": random_split,
        "chronological_split_new_model": chrono_split,
        "audit": {
            "target_leakage_in_features": False,
            "outcome_timestamps_used_as_features": False,
            "city_grouping_leak_in_baseline": True,
            "random_split_mixes_future_orders_into_training": True,
            "training_only_on_delivered_orders": True,
            "features_treated_as_order_time": FEATURE_COLS,
        },
    }
    out_path = REPORTS / "phase1_comparison.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print("\n=== Phase 1 comparison (baseline files not overwritten) ===")
    print(f"Random-split test PR-AUC: {random_split['pr_auc']:.3f} | ROC-AUC: {random_split['roc_auc']:.3f}")
    saved = random_split["at_saved_threshold"]
    print(
        f"Existing model @ {baseline_threshold:.2f}: "
        f"P={saved['precision']:.3f} R={saved['recall']:.3f} F1={saved['f1']:.3f} "
        f"CM={saved['confusion_matrix']}"
    )
    print(
        f"Chrono train {chrono_split['train_time_min']} -> {chrono_split['train_time_max']} | "
        f"val {chrono_split['val_time_min']} -> {chrono_split['val_time_max']} | "
        f"test {chrono_split['test_time_min']} -> {chrono_split['test_time_max']}"
    )
    print(
        f"Chrono late rates train/val/test: "
        f"{chrono_split['train_late_rate']:.1%} / {chrono_split['val_late_rate']:.1%} / {chrono_split['test_late_rate']:.1%}"
    )
    print(f"Threshold chosen on validation (max F1): {chosen['threshold']:.2f}")
    test_chosen = chrono_split["test_at_chosen_threshold"]
    print(
        f"Chrono TEST @ chosen {chosen['threshold']:.2f}: "
        f"P={test_chosen['precision']:.3f} R={test_chosen['recall']:.3f} F1={test_chosen['f1']:.3f} "
        f"PR-AUC={chrono_split['test_ranking']['pr_auc']:.3f} CM={test_chosen['confusion_matrix']}"
    )
    test_040 = chrono_split["test_at_saved_baseline_threshold_0.40"]
    print(
        f"Chrono TEST @ 0.40 (not selected on test): "
        f"P={test_040['precision']:.3f} R={test_040['recall']:.3f} F1={test_040['f1']:.3f} "
        f"CM={test_040['confusion_matrix']}"
    )
    print(f"Saved: {out_path}")


def _as_number(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def observed_order_facts(payload):
    """Restate submitted order-time inputs. These are not feature-importance scores."""
    facts = []
    items = _as_number(payload.get("item_count"))
    if items is not None:
        facts.append(f"Observed input: item_count = {items:g}.")
    sellers = _as_number(payload.get("seller_count"))
    if sellers is not None:
        facts.append(f"Observed input: seller_count = {sellers:g}.")
    price = _as_number(payload.get("order_price"))
    freight = _as_number(payload.get("freight_value"))
    if price is not None:
        facts.append(f"Observed input: order_price = {price:g}.")
    if freight is not None:
        facts.append(f"Observed input: freight_value = {freight:g}.")
    if price not in (None, 0) and freight is not None:
        facts.append(f"Observed input: freight is {freight / price:.0%} of order_price.")
    cust = str(payload.get("customer_state") or "").strip().upper()
    sell = str(payload.get("seller_state") or "").strip().upper()
    if cust and sell:
        if cust == sell:
            facts.append(f"Observed input: customer_state and seller_state are both {cust}.")
        else:
            facts.append(f"Observed input: customer_state {cust} differs from seller_state {sell}.")
    weekend = _as_number(payload.get("purchase_is_weekend"))
    if weekend is not None:
        facts.append("Observed input: purchase_is_weekend = yes." if weekend else "Observed input: purchase_is_weekend = no.")
    category = payload.get("product_category_name")
    if category:
        facts.append(f"Observed input: product_category_name = {category}.")
    facts.append(
        "These bullets only restate order-time fields that were submitted. "
        "They are not measured feature importances and are not causal claims."
    )
    return facts


def suggested_actions(risk_level, payload):
    actions = []
    if risk_level == "HIGH":
        actions.append(
            "Suggestion, not a guaranteed fix: confirm the seller can pick, pack, and hand over the parcel before the promised cutoff."
        )
        actions.append(
            "Suggestion, not a guaranteed fix: review the shipping arrangement (carrier, freight, and destination) before confirming the delivery promise."
        )
        actions.append(
            "Suggestion, not a guaranteed fix: if operations policy allows, warn the customer that the estimate is uncertain rather than promising a hard date."
        )
    elif risk_level == "MEDIUM":
        actions.append(
            "Suggestion, not a guaranteed fix: spot-check seller readiness and warehouse cutoff for this order."
        )
        actions.append(
            "Suggestion, not a guaranteed fix: keep the promised window unchanged unless operations finds a concrete constraint."
        )
    else:
        actions.append(
            "Suggestion: routine processing is reasonable on this estimate, but the score is still experimental."
        )
    sellers = _as_number(payload.get("seller_count"))
    if sellers is not None and sellers > 1:
        actions.append(
            "Suggestion: multiple sellers are listed; check whether items ship together or need separate tracking."
        )
    cust = str(payload.get("customer_state") or "").strip().upper()
    sell = str(payload.get("seller_state") or "").strip().upper()
    if cust and sell and cust != sell:
        actions.append(
            "Suggestion: customer and seller states differ; review transit time assumptions for this lane."
        )
    actions.append(
        "These checks are optional. They do not guarantee on-time delivery and should not replace operations judgment."
    )
    return actions


def experimental_caveats():
    notes = [
        "Experimental model estimate, not a guaranteed delay and not production-ready.",
        "The demo still uses the saved baseline threshold 0.40; that cut is not claimed to be optimal.",
        "Use only information available at order time. Do not send actual delivery timestamps or review outcomes.",
    ]
    if COMPARISON_PATH.exists():
        notes.append(
            "Phase 1 chronological evaluation on the latest 20% of purchases was weak "
            "(precision 0.044, recall 0.199, F1 0.072, PR-AUC 0.049 at the validation-chosen threshold 0.45). "
            "Random-holdout scores are more optimistic because they mix later orders into training."
        )
    return notes


def make_prediction(payload, bundle):
    if not isinstance(payload, dict):
        raise TypeError("Payload must be a JSON object.")
    leaked = sorted(POST_ORDER_FIELDS.intersection(payload.keys()))
    if leaked:
        raise ValueError(
            "Post-order fields are not allowed as prediction inputs: " + ", ".join(leaked)
        )
    cols = bundle["feature_cols"]
    row = {c: payload.get(c, None) for c in cols}
    X = pd.DataFrame([row], columns=cols)
    probability = float(bundle["model"].predict_proba(X)[0, 1])
    threshold = float(bundle.get("threshold", 0.4))
    risk = "HIGH" if probability >= 0.70 else ("MEDIUM" if probability >= threshold else "LOW")
    explanation = experimental_caveats()
    explanation.append(
        "The numeric score is the saved Random Forest's estimated probability of a late delivery. "
        "Per-prediction feature importance was not computed."
    )
    return {
        "delay_risk_probability": round(probability, 4),
        "risk_level": risk,
        "threshold": threshold,
        "explanation": explanation,
        "experimental": True,
        "is_guarantee": False,
        "model_status": "experimental_hackathon_prototype",
        "observed_order_facts": observed_order_facts(payload),
        "suggested_actions": suggested_actions(risk, payload),
    }


class VercelPathMiddleware:
    """WSGI middleware ensuring clean routing regardless of Vercel serverless function rewrites."""
    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        # 1. Recover original request path and query string from Vercel edge proxy headers if present
        matched = (
            environ.get("HTTP_X_MATCHED_PATH")
            or environ.get("HTTP_X_VERCEL_MATCHED_PATH")
            or environ.get("HTTP_X_FORWARDED_URI")
        )
        if matched:
            parts = matched.split("?", 1)
            raw_path = parts[0]
            if len(parts) > 1 and not environ.get("QUERY_STRING"):
                environ["QUERY_STRING"] = parts[1]
            if raw_path not in ("/api/index", "/api/index.py"):
                environ["PATH_INFO"] = raw_path

        # 2. If PATH_INFO is a Vercel serverless function prefix, normalize to root or subpath
        path = environ.get("PATH_INFO", "")
        for prefix in ("/api/index.py", "/api/index"):
            if path == prefix:
                environ["PATH_INFO"] = "/"
                break
            elif path.startswith(prefix + "/"):
                environ["PATH_INFO"] = path[len(prefix):]
                break

        return self.wsgi_app(environ, start_response)


def create_app(bundle=None):
    if bundle is None:
        if not MODEL_PATH.exists():
            raise FileNotFoundError("Model not found. Run: python run_all.py train")
        bundle = joblib.load(MODEL_PATH)
    app = Flask(__name__, template_folder=str(ROOT / "templates"), static_folder=str(ROOT / "static"))

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "project": "DeliveryGuard AI"})

    @app.get("/api/metrics")
    def metrics():
        if not METRICS_PATH.exists():
            return jsonify({"error": "Metrics not found. Train the model first."}), 404
        return jsonify(json.loads(METRICS_PATH.read_text(encoding="utf-8")))

    @app.get("/api/comparison")
    def comparison():
        if not COMPARISON_PATH.exists():
            return jsonify({"error": "Phase 1 comparison not found. Run: python run_all.py compare"}), 404
        return jsonify(json.loads(COMPARISON_PATH.read_text(encoding="utf-8")))

    @app.post("/api/predict")
    def predict():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Send a JSON object in the request body."}), 400
        try:
            return jsonify(make_prediction(payload, bundle))
        except Exception as exc:
            return jsonify({"error": str(exc)}), 400

    @app.get("/api/analytics/overview")
    def analytics_overview():
        summary_path = REPORTS / "analysis" / "delay_analysis_summary.json"
        if not summary_path.exists():
            from analysis.delay_analysis import run_full_delay_analysis
            run_full_delay_analysis()
        data = json.loads(summary_path.read_text(encoding="utf-8"))
        return jsonify(data.get("overall_summary", {}))

    @app.get("/api/analytics/by-category")
    def analytics_by_category():
        summary_path = REPORTS / "analysis" / "delay_analysis_summary.json"
        if not summary_path.exists():
            from analysis.delay_analysis import run_full_delay_analysis
            run_full_delay_analysis()
        data = json.loads(summary_path.read_text(encoding="utf-8"))
        items = data.get("by_category", [])
        min_n = request.args.get("min_n", type=int)
        if min_n is not None:
            items = [x for x in items if x.get("n_orders", 0) >= min_n]
        sort_by = request.args.get("sort_by", "late_rate")
        if sort_by in ("late_rate", "n_orders", "relative_risk"):
            items = sorted(items, key=lambda x: x.get(sort_by) or 0, reverse=True)
        limit = request.args.get("limit", type=int)
        if limit is not None and limit > 0:
            items = items[:limit]
        return jsonify({"categories": items, "count": len(items)})

    @app.get("/api/analytics/by-region")
    def analytics_by_region():
        summary_path = REPORTS / "analysis" / "delay_analysis_summary.json"
        if not summary_path.exists():
            from analysis.delay_analysis import run_full_delay_analysis
            run_full_delay_analysis()
        data = json.loads(summary_path.read_text(encoding="utf-8"))
        dim = request.args.get("dimension", "customer_state")
        key_map = {
            "customer_state": "by_customer_state",
            "customer_macro_region": "by_customer_macro_region",
            "seller_state": "by_seller_state",
            "route_pair": "by_route_pair",
        }
        target_key = key_map.get(dim, "by_customer_state")
        items = data.get(target_key, [])
        min_n = request.args.get("min_n", type=int)
        if min_n is not None:
            items = [x for x in items if x.get("n_orders", 0) >= min_n]
        limit = request.args.get("limit", type=int)
        if limit is not None and limit > 0:
            items = items[:limit]
        return jsonify({"dimension": dim, "regions": items, "count": len(items)})

    @app.get("/api/analytics/by-shipping")
    def analytics_by_shipping():
        summary_path = REPORTS / "analysis" / "delay_analysis_summary.json"
        if not summary_path.exists():
            from analysis.delay_analysis import run_full_delay_analysis
            run_full_delay_analysis()
        data = json.loads(summary_path.read_text(encoding="utf-8"))
        proxy_type = request.args.get("proxy_type", "all")
        result = {
            "shipping_mode_status": "NOT_AVAILABLE_IN_DATASET",
            "explanation": "Olist dataset does not record carrier service tier. Valid order-time logistics proxies are provided.",
        }
        if proxy_type in ("all", "same_state"):
            result["same_state"] = data.get("by_shipping_same_state", [])
        if proxy_type in ("all", "freight_bins"):
            result["freight_bins"] = data.get("by_shipping_freight_bins", [])
        if proxy_type in ("all", "freight_ratio"):
            result["freight_ratio"] = data.get("by_shipping_freight_ratio", [])
        if proxy_type in ("all", "promised_window"):
            result["promised_window"] = data.get("by_shipping_promised_window", [])
        return jsonify(result)

    @app.get("/api/analytics/factors")
    def analytics_factors():
        summary_path = REPORTS / "analysis" / "delay_analysis_summary.json"
        if not summary_path.exists():
            from analysis.delay_analysis import run_full_delay_analysis
            run_full_delay_analysis()
        data = json.loads(summary_path.read_text(encoding="utf-8"))
        return jsonify({
            "factors": data.get("order_time_factor_rankings", []),
            "disclaimer": "Rankings reflect statistical association effect sizes (Cramér's V / Point-Biserial r), NOT causal proof."
        })

    @app.get("/api/analytics/recommendations")
    def analytics_recommendations():
        rec_path = REPORTS / "analysis" / "operational_recommendations.json"
        if not rec_path.exists():
            from analysis.recommendations import generate_recommendations
            generate_recommendations()
        items = json.loads(rec_path.read_text(encoding="utf-8"))
        rec_type = request.args.get("type", "all")
        if rec_type in ("data-observed", "model-derived"):
            items = [x for x in items if x.get("type") == rec_type]
        return jsonify({"recommendations": items, "count": len(items)})

    @app.get("/api/analytics/model-evaluation")
    def analytics_model_eval():
        eval_path = REPORTS / "model_evaluation.json"
        if not eval_path.exists():
            from analysis.model_evaluation import run_model_comparison
            run_model_comparison()
        return jsonify(json.loads(eval_path.read_text(encoding="utf-8")))

    @app.get("/favicon.ico")
    def favicon():
        return "", 204

    @app.route("/api/index", methods=["GET", "POST"])
    @app.route("/api/index.py", methods=["GET", "POST"])
    def vercel_entrypoint_alias():
        if request.method == "POST":
            return predict()
        return home()

    @app.get("/")
    def home():
        template_path = ROOT / "templates" / "index.html"
        if template_path.exists():
            return render_template("index.html")
        return render_template_string(
            "<!doctype html><html><head><title>DeliveryGuard AI</title></head><body>"
            "<h1>DeliveryGuard AI</h1><p>EXPERIMENTAL estimate — not a guaranteed delay</p>"
            "<form action='/api/predict'><button>Estimate delay risk</button></form></body></html>"
        )

    # Wrap WSGI app with path normalization middleware for Vercel serverless runtime
    app.wsgi_app = VercelPathMiddleware(app.wsgi_app)
    return app


def run_api():
    import os
    app = create_app()
    port = int(os.environ.get("PORT", 5000))
    host = os.environ.get("HOST", "0.0.0.0")
    print(f"DeliveryGuard AI is running at http://{host}:{port}")
    print(f"API health: http://{host}:{port}/api/health")
    app.run(host=host, port=port, debug=False)

def main():
    cmd = sys.argv[1].lower() if len(sys.argv) > 1 else "help"
    if cmd == "train":
        train()
    elif cmd == "compare":
        compare()
    elif cmd == "api":
        run_api()
    elif cmd == "help":
        print(
            "Commands:\n"
            "  python run_all.py train    - build dataset, train and evaluate model\n"
            "  python run_all.py compare  - threshold grid + chronological split (does not overwrite baseline)\n"
            "  python run_all.py api      - launch dashboard and prediction API"
        )
    else:
        raise SystemExit(f"Unknown command: {cmd}")

if __name__ == "__main__":
    main()

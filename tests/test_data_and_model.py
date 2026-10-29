import json
from pathlib import Path

import joblib
import pandas as pd

from run_all import (
    FEATURE_COLS,
    METRICS_PATH,
    MODEL_PATH,
    POST_ORDER_FIELDS,
    SAMPLE_ORDER,
    apply_city_grouping,
    make_prediction,
)

ROOT = Path(__file__).resolve().parents[1]


def test_feature_columns_are_order_time_only():
    blocked = {
        "order_delivered_customer_date",
        "order_delivered_carrier_date",
        "order_estimated_delivery_date",
        "review_score",
        "review_comment_message",
    }
    assert blocked.isdisjoint(FEATURE_COLS)
    assert POST_ORDER_FIELDS.isdisjoint(FEATURE_COLS)


def test_city_grouping_uses_training_maps_only():
    train = pd.DataFrame({
        "customer_city": ["alpha"] * 90 + ["train_only"],
        "seller_city": ["beta"] * 91,
    })
    test = pd.DataFrame({
        "customer_city": ["alpha", "unseen_city"],
        "seller_city": ["beta", "other_seller"],
    })
    grouped_train, maps = apply_city_grouping(train, top_n=1)
    grouped_test, _ = apply_city_grouping(test, top_maps=maps)
    assert "alpha" in maps["customer_city"]
    assert "unseen_city" not in maps["customer_city"]
    assert grouped_train["customer_city"].iloc[0] == "alpha"
    assert grouped_test["customer_city"].tolist() == ["alpha", "other"]
    assert grouped_test["seller_city"].tolist() == ["beta", "other"]


def test_baseline_metrics_file_unchanged():
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    assert metrics["threshold"] == 0.4
    assert metrics["precision"] == 0.11224489795918367
    assert metrics["recall"] == 0.8223642172523962
    assert metrics["f1"] == 0.19752896938070755
    assert metrics["roc_auc"] == 0.7130198586204766
    assert metrics["pr_auc"] == 0.22172715126647183
    assert metrics["rows_used"] == 96470


def test_model_loads_and_predicts():
    bundle = joblib.load(MODEL_PATH)
    assert bundle["threshold"] == 0.4
    assert bundle["feature_cols"] == FEATURE_COLS
    result = make_prediction(SAMPLE_ORDER, bundle)
    assert result["risk_level"] in {"LOW", "MEDIUM", "HIGH"}
    assert 0.0 <= result["delay_risk_probability"] <= 1.0
    assert result["threshold"] == 0.4
    assert result["experimental"] is True
    assert result["is_guarantee"] is False
    assert isinstance(result["explanation"], list)
    assert any("not a guaranteed delay" in line.lower() or "not a guaranteed" in line.lower() for line in result["explanation"])
    assert any("not measured feature importances" in fact for fact in result["observed_order_facts"])
    assert any("not a guaranteed fix" in action or "do not guarantee" in action.lower() for action in result["suggested_actions"])


def test_prediction_rejects_post_order_fields():
    bundle = joblib.load(MODEL_PATH)
    payload = dict(SAMPLE_ORDER)
    payload["order_delivered_customer_date"] = "2018-08-01"
    try:
        make_prediction(payload, bundle)
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "Post-order fields" in str(exc)


def test_prediction_accepts_missing_optional_inputs():
    bundle = joblib.load(MODEL_PATH)
    result = make_prediction({}, bundle)
    assert "delay_risk_probability" in result
    assert result["risk_level"] in {"LOW", "MEDIUM", "HIGH"}

import json
from pathlib import Path
import pandas as pd
import pytest

from run_all import FEATURE_COLS, POST_ORDER_FIELDS, build_frame, ROOT, REPORTS


def test_no_post_order_field_in_feature_columns():
    forbidden = {
        "order_delivered_customer_date",
        "order_delivered_carrier_date",
        "review_score",
        "review_comment_message",
        "review_comment_title",
        "shipping_limit_date",
        "order_approved_at",
    }
    assert forbidden.isdisjoint(FEATURE_COLS)
    assert POST_ORDER_FIELDS.isdisjoint(FEATURE_COLS)


def test_chronological_split_integrity():
    data = build_frame().sort_values("order_purchase_timestamp").reset_index(drop=True)
    n = len(data)
    train_end = int(n * 0.70)
    val_end = int(n * 0.80)

    train_df = data.iloc[:train_end]
    val_df = data.iloc[train_end:val_end]
    test_df = data.iloc[val_end:]

    # Check date boundaries: strictly non-overlapping
    assert train_df["order_purchase_timestamp"].max() <= val_df["order_purchase_timestamp"].min()
    assert val_df["order_purchase_timestamp"].max() <= test_df["order_purchase_timestamp"].min()

    # Zero row overlap
    train_ids = set(train_df["order_id"])
    val_ids = set(val_df["order_id"])
    test_ids = set(test_df["order_id"])

    assert train_ids.isdisjoint(val_ids)
    assert val_ids.isdisjoint(test_ids)
    assert train_ids.isdisjoint(test_ids)
    assert len(train_ids) + len(val_ids) + len(test_ids) == n


def test_model_evaluation_metrics_consistency():
    eval_file = REPORTS / "model_evaluation.json"
    assert eval_file.exists()
    payload = json.loads(eval_file.read_text(encoding="utf-8"))
    split = payload["split_definition"]
    assert split["train_rows"] == 67529
    assert split["val_rows"] == 9647
    assert split["test_rows"] == 19294
    assert split["train_late_rate"] > split["val_late_rate"] > split["test_late_rate"]

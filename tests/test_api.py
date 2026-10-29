import json

from run_all import METRICS_PATH, SAMPLE_ORDER


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert body["project"] == "DeliveryGuard AI"


def test_metrics_match_baseline_file(client):
    response = client.get("/api/metrics")
    assert response.status_code == 200
    body = response.get_json()
    saved = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    assert body["precision"] == saved["precision"]
    assert body["threshold"] == saved["threshold"]
    assert body["pr_auc"] == saved["pr_auc"]


def test_comparison_reports_weak_chrono_metrics(client):
    response = client.get("/api/comparison")
    assert response.status_code == 200
    chrono = response.get_json()["chronological_split_new_model"]
    chosen = chrono["test_at_chosen_threshold"]
    assert chosen["precision"] == 0.04391088038070517
    assert chosen["recall"] == 0.19882468168462292
    assert chrono["test_ranking"]["pr_auc"] == 0.04919059926433987


def test_predict_valid_order(client):
    response = client.post("/api/predict", json=SAMPLE_ORDER)
    assert response.status_code == 200
    body = response.get_json()
    assert body["risk_level"] in {"LOW", "MEDIUM", "HIGH"}
    assert "delay_risk_probability" in body
    assert body["threshold"] == 0.4
    assert isinstance(body["explanation"], list)
    assert body["experimental"] is True
    assert "observed_order_facts" in body
    assert "suggested_actions" in body


def test_predict_rejects_non_object(client):
    response = client.post("/api/predict", json=["not", "an", "object"])
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_predict_rejects_empty_body(client):
    response = client.post("/api/predict", data="not-json", content_type="application/json")
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_predict_rejects_delivery_timestamp(client):
    payload = dict(SAMPLE_ORDER)
    payload["review_score"] = 1
    response = client.post("/api/predict", json=payload)
    assert response.status_code == 400
    assert "Post-order" in response.get_json()["error"]


def test_dashboard_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "DeliveryGuard AI" in html
    assert "not a guaranteed delay" in html.lower()
    assert "/api/predict" in html
    assert "Estimate delay risk" in html

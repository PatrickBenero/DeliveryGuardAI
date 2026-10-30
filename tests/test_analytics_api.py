import pytest


def test_analytics_overview_contract(client):
    res = client.get("/api/analytics/overview")
    assert res.status_code == 200
    data = res.get_json()
    assert data["total_orders_in_raw_dataset"] == 99441
    assert data["total_eligible_analyzed"] == 96470
    assert data["total_excluded"] == 2971
    tgt = data["target_definition"]
    assert tgt["on_time_count"] + tgt["late_count"] == 96470
    assert 0.080 <= tgt["overall_late_rate"] <= 0.082


def test_analytics_by_category_contract(client):
    res = client.get("/api/analytics/by-category?min_n=100")
    assert res.status_code == 200
    data = res.get_json()
    assert "categories" in data
    assert len(data["categories"]) > 0
    first = data["categories"][0]
    assert "late_rate" in first
    assert "ci_lower" in first
    assert "ci_upper" in first
    assert "n_orders" in first
    assert first["n_orders"] >= 100


def test_analytics_by_region_contract(client):
    for dim in ["customer_state", "customer_macro_region", "seller_state", "route_pair"]:
        res = client.get(f"/api/analytics/by-region?dimension={dim}")
        assert res.status_code == 200
        data = res.get_json()
        assert data["dimension"] == dim
        assert len(data["regions"]) > 0


def test_analytics_by_shipping_contract(client):
    res = client.get("/api/analytics/by-shipping?proxy_type=all")
    assert res.status_code == 200
    data = res.get_json()
    assert data["shipping_mode_status"] == "NOT_AVAILABLE_IN_DATASET"
    assert "same_state" in data
    assert "freight_bins" in data
    assert "freight_ratio" in data
    assert "promised_window" in data


def test_analytics_factors_contract(client):
    res = client.get("/api/analytics/factors")
    assert res.status_code == 200
    data = res.get_json()
    factors = data["factors"]
    assert len(factors) >= 10
    top = factors[0]
    assert top["rank"] == 1
    assert "effect_size" in top
    assert "association_metric" in top
    assert "disclaimer" in top


def test_analytics_recommendations_contract(client):
    res = client.get("/api/analytics/recommendations?type=all")
    assert res.status_code == 200
    data = res.get_json()
    recs = data["recommendations"]
    assert len(recs) >= 4
    for r in recs:
        assert r["type"] in {"data-observed", "model-derived"}
        assert "observed_evidence" in r
        assert "proposed_action" in r
        assert "limitation_uncertainty" in r


def test_analytics_model_evaluation_contract(client):
    res = client.get("/api/analytics/model-evaluation")
    assert res.status_code == 200
    data = res.get_json()
    assert "split_definition" in data
    assert "model_candidates" in data
    assert "trivial_baselines" in data
    assert "diagnostic_analysis" in data

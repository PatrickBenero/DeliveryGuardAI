import pytest
from run_all import SAMPLE_ORDER


def test_homepage_resolves_200(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "DeliveryGuard AI" in res.get_data(as_text=True)


def test_health_resolves_200(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "ok"
    assert data["project"] == "DeliveryGuard AI"


def test_vercel_entrypoint_aliases_resolve_200(client):
    # Tests that /api/index and /api/index.py return 200 (not 404)
    res_index = client.get("/api/index")
    assert res_index.status_code == 200
    assert "DeliveryGuard AI" in res_index.get_data(as_text=True)

    res_py = client.get("/api/index.py")
    assert res_py.status_code == 200
    assert "DeliveryGuard AI" in res_py.get_data(as_text=True)


def test_middleware_normalizes_rewritten_paths(client):
    # Simulates Vercel proxy rewriting /api/health to /api/index/api/health
    res1 = client.get("/api/index/api/health")
    assert res1.status_code == 200
    assert res1.get_json()["status"] == "ok"

    res2 = client.get("/api/index.py/api/health")
    assert res2.status_code == 200
    assert res2.get_json()["status"] == "ok"


def test_middleware_normalizes_rewritten_post_predict(client):
    # Simulates Vercel proxy rewriting POST /api/predict
    res = client.post("/api/index/api/predict", json=SAMPLE_ORDER)
    assert res.status_code == 200
    assert "delay_risk_probability" in res.get_json()


def test_all_analytics_endpoints_resolve_200(client):
    endpoints = [
        "/api/analytics/overview",
        "/api/analytics/by-category?min_n=100&sort_by=late_rate",
        "/api/analytics/by-region?dimension=customer_state&min_n=100",
        "/api/analytics/by-shipping?proxy_type=same_state",
        "/api/analytics/factors",
        "/api/analytics/model-evaluation",
        "/api/analytics/recommendations?type=all",
    ]
    for ep in endpoints:
        res = client.get(ep)
        assert res.status_code == 200, f"Endpoint {ep} failed with status {res.status_code}"


def test_static_css_and_js_resolve_200(client):
    res_css = client.get("/static/css/style.css")
    assert res_css.status_code == 200
    assert "text/css" in res_css.content_type

    res_js = client.get("/static/js/app.js")
    assert res_js.status_code == 200
    assert ("javascript" in res_js.content_type or "text/plain" in res_js.content_type)


def test_favicon_returns_204(client):
    res = client.get("/favicon.ico")
    assert res.status_code == 204


def test_middleware_restores_path_from_x_matched_path(client):
    # Simulates Vercel rewriting request destination to /api/index with X-Matched-Path header
    res = client.get("/api/index", headers={"X-Matched-Path": "/api/health"})
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"

    res_cat = client.get("/api/index", headers={"X-Matched-Path": "/api/analytics/by-category?min_n=50"})
    assert res_cat.status_code == 200
    assert "categories" in res_cat.get_json()


def test_invalid_routes_return_404(client):
    res = client.get("/non_existent_page_12345")
    assert res.status_code == 404

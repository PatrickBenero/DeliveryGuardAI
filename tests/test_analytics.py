import math
import numpy as np
import pytest
from analysis.delay_analysis import (
    compute_wilson_ci,
    benjamini_hochberg,
    cramers_v,
    analyze_dimension,
)
from analysis.recommendations import generate_recommendations


def test_wilson_score_interval_hand_computed_fixture():
    # Hand calculation test:
    # Let n = 100, k = 10, confidence = 0.95 -> z = 1.959963984540054
    # p = 0.10
    # denominator = 1 + (1.959964^2 / 100) = 1 + 0.03841459 = 1.03841459
    # center = (0.10 + 0.03841459 / 2) / 1.03841459 = 0.1192073 / 1.03841459 = 0.114797
    # sd = sqrt((0.1 * 0.9 + (1.959964^2 / 400)) / 100) / 1.03841459
    #    = sqrt((0.09 + 0.0096036) / 100) / 1.03841459
    #    = sqrt(0.000996036) / 1.03841459 = 0.03156 / 1.03841459 = 0.030392
    # lower = 0.114797 - 1.959964 * 0.030392 = 0.114797 - 0.059569 = 0.055228
    # upper = 0.114797 + 0.059569 = 0.174366
    p, low, high = compute_wilson_ci(10, 100, confidence=0.95)
    assert p == 0.10
    assert abs(low - 0.0552) < 0.005
    assert abs(high - 0.1744) < 0.005
    assert 0.0 <= low <= p <= high <= 1.0


def test_wilson_ci_boundary_cases():
    # k = 0, n = 50
    p0, low0, high0 = compute_wilson_ci(0, 50)
    assert p0 == 0.0
    assert low0 == 0.0
    assert high0 > 0.0  # Wilson interval for 0 is strictly > 0

    # k = n = 50
    p1, low1, high1 = compute_wilson_ci(50, 50)
    assert p1 == 1.0
    assert low1 < 1.0
    assert high1 == 1.0

    # n = 0
    pz, lz, hz = compute_wilson_ci(0, 0)
    assert (pz, lz, hz) == (0.0, 0.0, 0.0)


def test_benjamini_hochberg_fdr_control():
    # Test monotonic adjustment and upper bound at 1.0
    raw_p = [0.01, 0.04, 0.03, 0.20, None]
    adj_p = benjamini_hochberg(raw_p)
    assert adj_p[4] is None
    assert all(a is not None and 0.0 <= a <= 1.0 for a in adj_p[:4])
    # Adjusted p-values must be greater than or equal to raw p-values
    for r, a in zip(raw_p[:4], adj_p[:4]):
        assert a >= r


def test_cramers_v_bounds():
    # Completely independent 2x2 table: V should be 0.0
    indep = np.array([[50, 50], [50, 50]])
    assert cramers_v(indep) == 0.0

    # Strongly associated table: V should be > 0.5
    assoc = np.array([[100, 0], [0, 100]])
    v = cramers_v(assoc)
    assert v > 0.5


def test_minimum_sample_suppression():
    import pandas as pd
    # Create synthetic dataset with small group (n=10) and large group (n=150)
    df = pd.DataFrame({
        "category": ["small_group"] * 10 + ["large_group"] * 150,
        "late_delivery": [1] * 5 + [0] * 5 + [1] * 20 + [0] * 130,
        "purchase_period_quarter": ["2018Q1"] * 160,
    })
    results = analyze_dimension(df, group_col="category", min_n=100)
    small = next(r for r in results if r["group_key"] == "small_group")
    large = next(r for r in results if r["group_key"] == "large_group")

    assert small["status"] == "insufficient_sample"
    assert small["relative_risk"] is None
    assert small["p_value_adjusted"] is None
    assert large["status"] == "sufficient_sample"
    assert large["relative_risk"] is not None


def test_recommendations_enforce_evidence_and_types():
    recs = generate_recommendations()
    assert len(recs) >= 4
    for r in recs:
        assert r["type"] in {"data-observed", "model-derived"}
        assert len(r["observed_evidence"]) > 10
        assert len(r["sample_size_comparison"]) > 5
        assert len(r["proposed_action"]) > 10
        assert len(r["limitation_uncertainty"]) > 10
        assert "rule_id" in r

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REPORTS = ROOT / "reports"
ANALYSIS_REPORTS = REPORTS / "analysis"

# Macro-regions mapping for Brazilian states according to IBGE
STATE_TO_MACRO_REGION = {
    "SP": "Southeast", "RJ": "Southeast", "MG": "Southeast", "ES": "Southeast",
    "PR": "South", "SC": "South", "RS": "South",
    "BA": "Northeast", "PE": "Northeast", "CE": "Northeast", "MA": "Northeast",
    "PB": "Northeast", "RN": "Northeast", "AL": "Northeast", "PI": "Northeast", "SE": "Northeast",
    "DF": "Central-West", "GO": "Central-West", "MT": "Central-West", "MS": "Central-West",
    "AM": "North", "PA": "North", "RO": "North", "TO": "North", "AC": "North", "AP": "North", "RR": "North",
}


def compute_wilson_ci(k: int, n: int, confidence: float = 0.95) -> Tuple[float, float, float]:
    """Compute rate and two-sided Wilson score confidence interval for a binomial proportion.
    
    Formula:
      p_mid = (k + z^2 / (2n)) / (1 + z^2 / n)
      half = (z / (1 + z^2 / n)) * sqrt((k*(n-k)/n^3) + (z^2 / (4n^2)))
    """
    if n <= 0:
        return 0.0, 0.0, 0.0
    p = float(k) / float(n)
    alpha = 1.0 - confidence
    z = stats.norm.ppf(1.0 - alpha / 2.0)
    denominator = 1.0 + (z ** 2) / n
    center_adjusted_probability = (p + (z ** 2) / (2.0 * n)) / denominator
    adjusted_standard_deviation = math.sqrt((p * (1.0 - p) + (z ** 2) / (4.0 * n)) / n) / denominator
    lower = max(0.0, center_adjusted_probability - z * adjusted_standard_deviation)
    upper = min(1.0, center_adjusted_probability + z * adjusted_standard_deviation)
    return float(p), float(lower), float(upper)


def benjamini_hochberg(p_values: List[Optional[float]]) -> List[Optional[float]]:
    """Apply Benjamini-Hochberg FDR control to a list of p-values (ignoring None)."""
    valid_indices = [i for i, p in enumerate(p_values) if p is not None and not np.isnan(p)]
    if not valid_indices:
        return [None] * len(p_values)

    valid_p = [p_values[i] for i in valid_indices]
    m = len(valid_p)
    sorted_order = sorted(range(m), key=lambda idx: valid_p[idx])
    adjusted = [0.0] * m

    cum_min = 1.0
    for rank in range(m, 0, -1):
        idx = sorted_order[rank - 1]
        p = valid_p[idx]
        adj = (p * m) / rank
        cum_min = min(cum_min, adj)
        adjusted[idx] = min(1.0, cum_min)

    result: List[Optional[float]] = list(p_values)
    for orig_idx, adj_p in zip(valid_indices, adjusted):
        result[orig_idx] = float(adj_p)
    return result


def cramers_v(confusion_matrix_2d: np.ndarray) -> float:
    """Calculate Cramér's V for categorical association."""
    chi2 = stats.chi2_contingency(confusion_matrix_2d)[0]
    n = confusion_matrix_2d.sum()
    if n == 0:
        return 0.0
    r, k = confusion_matrix_2d.shape
    phi2 = chi2 / n
    phi2corr = max(0.0, phi2 - ((k - 1) * (r - 1)) / (n - 1))
    rcorr = r - ((r - 1) ** 2) / (n - 1)
    kcorr = k - ((k - 1) ** 2) / (n - 1)
    denom = min((kcorr - 1), (rcorr - 1))
    if denom <= 0:
        return 0.0
    return float(np.sqrt(phi2corr / denom))


def load_full_analytical_frame() -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Load and merge raw Olist tables with explicit order-time features and target."""
    raw_dir = RAW
    orders = pd.read_csv(raw_dir / "olist_orders_dataset.csv")
    items = pd.read_csv(raw_dir / "olist_order_items_dataset.csv")
    customers = pd.read_csv(raw_dir / "olist_customers_dataset.csv")
    sellers = pd.read_csv(raw_dir / "olist_sellers_dataset.csv")
    products = pd.read_csv(raw_dir / "olist_products_dataset.csv")
    payments = pd.read_csv(raw_dir / "olist_order_payments_dataset.csv")
    translations_path = raw_dir / "product_category_name_translation.csv"
    translations = pd.read_csv(translations_path) if translations_path.exists() else pd.DataFrame()

    total_orders_raw = len(orders)

    # Conversion of timestamps
    orders["order_purchase_timestamp"] = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce")
    orders["order_estimated_delivery_date"] = pd.to_datetime(orders["order_estimated_delivery_date"], errors="coerce")
    orders["order_delivered_customer_date"] = pd.to_datetime(orders["order_delivered_customer_date"], errors="coerce")

    # Item aggregates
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

    # Product enrichment
    if not translations.empty:
        products = products.merge(translations, on="product_category_name", how="left")
    else:
        products["product_category_name_english"] = products["product_category_name"]

    products["product_category_name_english"] = products["product_category_name_english"].fillna(
        products["product_category_name"]
    ).fillna("unknown")

    # Payments aggregates
    payments["payment_value"] = pd.to_numeric(payments["payment_value"], errors="coerce").fillna(0)
    payments["payment_installments"] = pd.to_numeric(payments["payment_installments"], errors="coerce").fillna(0)
    pay_agg = payments.groupby("order_id").agg(
        payment_value=("payment_value", "sum"),
        payment_installments=("payment_installments", "max"),
        payment_type=("payment_type", "first"),
    ).reset_index()

    # Merging
    data = orders.merge(item_agg, on="order_id", how="left")
    data = data.merge(pay_agg, on="order_id", how="left")
    data = data.merge(customers[["customer_id", "customer_state", "customer_city"]], on="customer_id", how="left")
    data = data.merge(
        sellers[["seller_id", "seller_state", "seller_city"]].rename(columns={"seller_id": "first_seller_id"}),
        on="first_seller_id", how="left"
    )
    data = data.merge(
        products[["product_id", "product_category_name", "product_category_name_english",
                  "product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm"]].rename(
            columns={"product_id": "first_product_id"}
        ),
        on="first_product_id", how="left"
    )

    # Exclusions accounting
    non_delivered = orders[orders["order_status"] != "delivered"]
    status_breakdown = non_delivered["order_status"].value_counts().to_dict()
    missing_delivery_date = orders[orders["order_status"].eq("delivered") & orders["order_delivered_customer_date"].isna()]

    # Eligible filter matching original baseline
    eligible = (
        data["order_status"].eq("delivered")
        & data["order_delivered_customer_date"].notna()
        & data["order_estimated_delivery_date"].notna()
        & data["order_purchase_timestamp"].notna()
    )
    df = data[eligible].copy().reset_index(drop=True)

    # Target
    df["late_delivery"] = (
        df["order_delivered_customer_date"] > df["order_estimated_delivery_date"]
    ).astype(int)

    # Order-time derived calendar fields
    purchase = df["order_purchase_timestamp"]
    df["purchase_year"] = purchase.dt.year
    df["purchase_month"] = purchase.dt.month
    df["purchase_dayofweek"] = purchase.dt.dayofweek
    df["purchase_hour"] = purchase.dt.hour
    df["purchase_is_weekend"] = (purchase.dt.dayofweek >= 5).astype(int)
    df["purchase_period_quarter"] = purchase.dt.to_period("Q").astype(str)

    # Geographic derived features
    df["customer_state"] = df["customer_state"].fillna("UNKNOWN").astype(str).str.upper().str.strip()
    df["seller_state"] = df["seller_state"].fillna("UNKNOWN").astype(str).str.upper().str.strip()
    df["customer_macro_region"] = df["customer_state"].map(STATE_TO_MACRO_REGION).fillna("Other")
    df["seller_macro_region"] = df["seller_state"].map(STATE_TO_MACRO_REGION).fillna("Other")
    df["is_same_state"] = (df["customer_state"] == df["seller_state"]).astype(int)
    df["route_state_pair"] = df["seller_state"] + " -> " + df["customer_state"]

    # Order-time logistics and financial proxies
    df["freight_to_price_ratio"] = df["freight_value"] / np.maximum(df["order_price"], 1.0)
    df["promised_delivery_window_days"] = (
        (df["order_estimated_delivery_date"] - df["order_purchase_timestamp"]).dt.total_seconds() / 86400.0
    ).round(1)
    df["volumetric_liters"] = (
        (df["product_length_cm"].fillna(0) * df["product_height_cm"].fillna(0) * df["product_width_cm"].fillna(0)) / 1000.0
    ).round(2)
    df["product_weight_kg"] = (df["product_weight_g"].fillna(0) / 1000.0).round(2)

    exclusion_summary = {
        "total_orders_in_raw_dataset": int(total_orders_raw),
        "total_eligible_analyzed": int(len(df)),
        "total_excluded": int(total_orders_raw - len(df)),
        "exclusion_reasons": {
            "non_delivered_orders": int(len(non_delivered)),
            "non_delivered_breakdown": {str(k): int(v) for k, v in status_breakdown.items()},
            "delivered_but_missing_delivery_date": int(len(missing_delivery_date)),
            "missing_timestamps_or_other": int((total_orders_raw - len(df)) - len(non_delivered) - len(missing_delivery_date)),
        },
        "target_definition": {
            "formula": "order_delivered_customer_date > order_estimated_delivery_date",
            "boundary": "strict_inequality (> is late, <= is on_time)",
            "on_time_count": int((df['late_delivery'] == 0).sum()),
            "late_count": int((df['late_delivery'] == 1).sum()),
            "overall_late_rate": float(df['late_delivery'].mean()),
        }
    }

    return df, exclusion_summary


def analyze_dimension(
    df: pd.DataFrame,
    group_col: str,
    target_col: str = "late_delivery",
    min_n: int = 100,
    time_col: str = "purchase_period_quarter",
    label_lookup: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """Perform group-level delay analysis with Wilson CIs, chi-square test, relative risk, and temporal consistency."""
    overall_n = len(df)
    overall_late = int(df[target_col].sum())
    overall_rate = overall_late / overall_n

    groups = df.groupby(group_col)
    records: List[Dict[str, Any]] = []
    p_values: List[Optional[float]] = []

    # Get distinct quarters for temporal consistency
    quarters = sorted(df[time_col].unique())

    for group_name, gdf in groups:
        n = len(gdf)
        late = int(gdf[target_col].sum())
        on_time = n - late
        rate, ci_lower, ci_upper = compute_wilson_ci(late, n)

        display_name = str(group_name)
        if label_lookup and display_name in label_lookup:
            display_name = label_lookup[display_name]

        if n < min_n:
            records.append({
                "group_key": str(group_name),
                "display_name": display_name,
                "n_orders": int(n),
                "late_orders": int(late),
                "on_time_orders": int(on_time),
                "late_rate": round(rate, 4),
                "ci_lower": round(ci_lower, 4),
                "ci_upper": round(ci_upper, 4),
                "relative_risk": None,
                "p_value_raw": None,
                "p_value_adjusted": None,
                "is_statistically_significant": False,
                "is_consistently_elevated": False,
                "status": "insufficient_sample",
                "sample_note": f"Sample size n={n} < threshold {min_n}; excluded from rankings.",
            })
            p_values.append(None)
        else:
            # 2x2 contingency table: [[late_group, on_time_group], [late_rest, on_time_rest]]
            rest_late = overall_late - late
            rest_on_time = (overall_n - overall_late) - on_time
            contingency = np.array([[late, on_time], [rest_late, rest_on_time]])
            try:
                _chi2, p_val, _dof, _expected = stats.chi2_contingency(contingency, correction=True)
            except Exception:
                p_val = 1.0

            rel_risk = (rate / overall_rate) if overall_rate > 0 else 1.0

            # Temporal consistency test across quarters with at least 15 orders in quarter
            elevated_quarters = 0
            eligible_quarters = 0
            for q in quarters:
                q_sub = gdf[gdf[time_col] == q]
                q_total_sub = df[df[time_col] == q]
                if len(q_sub) >= 15 and len(q_total_sub) > 0:
                    q_rate = q_sub[target_col].mean()
                    q_overall = q_total_sub[target_col].mean()
                    eligible_quarters += 1
                    if q_rate > q_overall:
                        elevated_quarters += 1

            is_consistent = (
                ci_lower > overall_rate
                and eligible_quarters >= 2
                and (elevated_quarters / eligible_quarters) >= 0.60
            )

            records.append({
                "group_key": str(group_name),
                "display_name": display_name,
                "n_orders": int(n),
                "late_orders": int(late),
                "on_time_orders": int(on_time),
                "late_rate": round(rate, 4),
                "ci_lower": round(ci_lower, 4),
                "ci_upper": round(ci_upper, 4),
                "relative_risk": round(rel_risk, 3),
                "p_value_raw": float(p_val),
                "p_value_adjusted": None,
                "is_statistically_significant": False,
                "is_consistently_elevated": is_consistent,
                "status": "sufficient_sample",
                "sample_note": "Sufficient sample",
            })
            p_values.append(p_val)

    # Benjamini-Hochberg adjustment
    adjusted_p = benjamini_hochberg(p_values)
    for rec, adj in zip(records, adjusted_p):
        if adj is not None:
            rec["p_value_adjusted"] = round(adj, 6)
            rec["is_statistically_significant"] = bool(adj < 0.05 and (rec["relative_risk"] or 1.0) != 1.0)

    # Sort: sufficient sample by late rate descending, then insufficient sample
    sufficient = [r for r in records if r["status"] == "sufficient_sample"]
    insufficient = [r for r in records if r["status"] == "insufficient_sample"]
    sufficient.sort(key=lambda x: x["late_rate"], reverse=True)
    insufficient.sort(key=lambda x: x["n_orders"], reverse=True)

    return sufficient + insufficient


def compute_order_time_factor_rankings(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Rank order-time factors by statistical association effect size (Cramer's V or point-biserial).
    
    CRITICAL: Label explicitly as statistical association, NOT causation.
    """
    y = df["late_delivery"].to_numpy()
    factors = []

    # Categorical / binned variables for Cramer's V
    cat_vars = {
        "customer_state": "Customer State",
        "customer_macro_region": "Customer Macro-Region",
        "seller_state": "Seller State",
        "seller_macro_region": "Seller Macro-Region",
        "product_category_name_english": "Product Category",
        "is_same_state": "Intrastate vs Interstate Lane (Same State)",
        "payment_type": "Payment Method",
        "purchase_month": "Purchase Calendar Month",
        "purchase_dayofweek": "Day of Week of Purchase",
        "purchase_is_weekend": "Weekend Purchase Indicator",
    }

    for col, display in cat_vars.items():
        if col in df:
            contingency = pd.crosstab(df[col].astype(str), df["late_delivery"]).to_numpy()
            v = cramers_v(contingency)
            factors.append({
                "factor_name": col,
                "display_name": display,
                "variable_type": "categorical",
                "association_metric": "Cramér's V",
                "effect_size": round(float(v), 4),
                "interpretation": "Measure of categorical association with late delivery outcome [0 to 1]",
                "disclaimer": "Statistical association only; does not demonstrate causality.",
            })

    # Numeric variables for Point-Biserial correlation
    num_vars = {
        "freight_value": "Freight Cost (BRL)",
        "freight_to_price_ratio": "Freight-to-Price Ratio",
        "promised_delivery_window_days": "Promised Delivery Window (Days)",
        "order_price": "Total Order Merchandise Price",
        "product_weight_kg": "Product Catalog Weight (kg)",
        "volumetric_liters": "Product Volumetric Size (Liters)",
        "item_count": "Number of Items in Order",
        "seller_count": "Number of Distinct Sellers",
        "payment_installments": "Payment Installments Selected",
        "purchase_hour": "Purchase Hour of Day",
    }

    for col, display in num_vars.items():
        if col in df:
            valid = df[[col, "late_delivery"]].dropna()
            r_pb, p_val = stats.pointbiserialr(valid["late_delivery"], valid[col])
            factors.append({
                "factor_name": col,
                "display_name": display,
                "variable_type": "numeric",
                "association_metric": "Point-Biserial r",
                "effect_size": round(float(abs(r_pb)), 4),
                "raw_correlation": round(float(r_pb), 4),
                "p_value": float(p_val),
                "interpretation": f"Linear correlation with delay outcome (r = {r_pb:+.3f})",
                "disclaimer": "Statistical association only; does not demonstrate causality.",
            })

    # Sort descending by effect size
    factors.sort(key=lambda x: x["effect_size"], reverse=True)
    for rank, f in enumerate(factors, start=1):
        f["rank"] = rank

    return factors


def run_full_delay_analysis() -> Dict[str, Any]:
    """Execute complete end-to-end delay analysis and save all tabular reports."""
    ANALYSIS_REPORTS.mkdir(exist_ok=True, parents=True)
    df, overall_summary = load_full_analytical_frame()

    # 1. Product Analysis: Category
    by_category = analyze_dimension(
        df, group_col="product_category_name_english", min_n=100
    )
    pd.DataFrame(by_category).to_csv(ANALYSIS_REPORTS / "by_category.csv", index=False)

    # 1b. Product Analysis: Weight Bins
    df["weight_bin"] = pd.cut(
        df["product_weight_kg"],
        bins=[-np.inf, 0.5, 2.0, 5.0, np.inf],
        labels=["< 0.5kg (Light)", "0.5kg - 2kg (Medium)", "2kg - 5kg (Heavy)", "> 5kg (Very Heavy)"]
    )
    by_weight = analyze_dimension(df, group_col="weight_bin", min_n=100)
    pd.DataFrame(by_weight).to_csv(ANALYSIS_REPORTS / "by_product_weight.csv", index=False)

    # 1c. Product Analysis: Price Bins
    df["price_bin"] = pd.cut(
        df["order_price"],
        bins=[-np.inf, 50.0, 100.0, 250.0, np.inf],
        labels=["Under R$50 (Budget)", "R$50 - R$100 (Standard)", "R$100 - R$250 (Mid-tier)", "Over R$250 (Premium)"]
    )
    by_price = analyze_dimension(df, group_col="price_bin", min_n=100)
    pd.DataFrame(by_price).to_csv(ANALYSIS_REPORTS / "by_order_price.csv", index=False)

    # 2. Regional Analysis: Customer State
    by_customer_state = analyze_dimension(df, group_col="customer_state", min_n=100)
    pd.DataFrame(by_customer_state).to_csv(ANALYSIS_REPORTS / "by_customer_state.csv", index=False)

    # 2b. Regional Analysis: Macro Regions
    by_customer_region = analyze_dimension(df, group_col="customer_macro_region", min_n=100)
    pd.DataFrame(by_customer_region).to_csv(ANALYSIS_REPORTS / "by_customer_macro_region.csv", index=False)

    # 2c. Regional Analysis: Seller State
    by_seller_state = analyze_dimension(df, group_col="seller_state", min_n=100)
    pd.DataFrame(by_seller_state).to_csv(ANALYSIS_REPORTS / "by_seller_state.csv", index=False)

    # 2d. Regional Analysis: Interstate Routes (State Pairs with n >= 100)
    by_route = analyze_dimension(df, group_col="route_state_pair", min_n=100)
    pd.DataFrame(by_route).to_csv(ANALYSIS_REPORTS / "by_route_pair.csv", index=False)

    # 3. Shipping Proxies Analysis (Explicitly labeled as Order-Time Proxies)
    # 3a. Same state vs Cross-state
    df["same_state_label"] = df["is_same_state"].map({1: "Intrastate (Same State)", 0: "Interstate (Cross-State)"})
    by_same_state = analyze_dimension(df, group_col="same_state_label", min_n=100)
    pd.DataFrame(by_same_state).to_csv(ANALYSIS_REPORTS / "by_shipping_same_state.csv", index=False)

    # 3b. Freight value bins
    df["freight_bin"] = pd.cut(
        df["freight_value"],
        bins=[-np.inf, 15.0, 25.0, 50.0, np.inf],
        labels=["Low (< R$15)", "Standard (R$15 - R$25)", "High (R$25 - R$50)", "Very High (> R$50)"]
    )
    by_freight = analyze_dimension(df, group_col="freight_bin", min_n=100)
    pd.DataFrame(by_freight).to_csv(ANALYSIS_REPORTS / "by_shipping_freight_bins.csv", index=False)

    # 3c. Freight to price ratio
    df["freight_ratio_bin"] = pd.cut(
        df["freight_to_price_ratio"],
        bins=[-np.inf, 0.15, 0.30, 0.50, np.inf],
        labels=["< 15% (Low freight share)", "15% - 30% (Moderate)", "30% - 50% (High freight share)", "> 50% (Freight exceeds half price)"]
    )
    by_freight_ratio = analyze_dimension(df, group_col="freight_ratio_bin", min_n=100)
    pd.DataFrame(by_freight_ratio).to_csv(ANALYSIS_REPORTS / "by_shipping_freight_ratio.csv", index=False)

    # 3d. Promised Delivery Window Days
    df["promised_window_bin"] = pd.cut(
        df["promised_delivery_window_days"],
        bins=[-np.inf, 14.0, 21.0, 30.0, np.inf],
        labels=["<= 14 days (Short)", "15 - 21 days (Standard)", "22 - 30 days (Extended)", "> 30 days (Long window)"]
    )
    by_promised_window = analyze_dimension(df, group_col="promised_window_bin", min_n=100)
    pd.DataFrame(by_promised_window).to_csv(ANALYSIS_REPORTS / "by_shipping_promised_window.csv", index=False)

    # 4. Factor Rankings (Output 1)
    factor_rankings = compute_order_time_factor_rankings(df)
    pd.DataFrame(factor_rankings).to_csv(ANALYSIS_REPORTS / "order_time_factor_rankings.csv", index=False)

    full_results = {
        "overall_summary": overall_summary,
        "by_category": by_category,
        "by_product_weight": by_weight,
        "by_order_price": by_price,
        "by_customer_state": by_customer_state,
        "by_customer_macro_region": by_customer_region,
        "by_seller_state": by_seller_state,
        "by_route_pair": by_route,
        "by_shipping_same_state": by_same_state,
        "by_shipping_freight_bins": by_freight,
        "by_shipping_freight_ratio": by_freight_ratio,
        "by_shipping_promised_window": by_promised_window,
        "order_time_factor_rankings": factor_rankings,
    }

    with open(ANALYSIS_REPORTS / "delay_analysis_summary.json", "w", encoding="utf-8") as f:
        json.dump(full_results, f, indent=2)

    print(f"Delay analysis successfully generated and saved to {ANALYSIS_REPORTS}")
    return full_results


if __name__ == "__main__":
    run_full_delay_analysis()

# Leakage Audit & Temporal Split Integrity Report

## Executive Summary
A comprehensive audit of the DeliveryGuard AI data pipeline was conducted to guarantee that **no post-order information, outcome timestamps, or downstream events leak into the feature matrix, API inference, or dashboard representations**.

---

## 1. Feature Origin & Permissibility Audit

| Column / Variable | Category | Source File | Status in Model / API | Leakage Verdict |
| :--- | :--- | :--- | :--- | :--- |
| `item_count` | Order Aggregation | `olist_order_items_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `order_price` | Financial | `olist_order_items_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `freight_value` | Financial | `olist_order_items_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `seller_count` | Logistics Proxy | `olist_order_items_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `payment_value` | Financial | `olist_order_payments_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `payment_installments`| Financial | `olist_order_payments_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `payment_type` | Financial | `olist_order_payments_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `purchase_month` | Calendar | `olist_orders_dataset.csv` (`order_purchase_timestamp`) | Feature | **CLEAN**: Known at checkout |
| `purchase_dayofweek`| Calendar | `olist_orders_dataset.csv` (`order_purchase_timestamp`) | Feature | **CLEAN**: Known at checkout |
| `purchase_hour` | Calendar | `olist_orders_dataset.csv` (`order_purchase_timestamp`) | Feature | **CLEAN**: Known at checkout |
| `purchase_is_weekend`| Calendar | `olist_orders_dataset.csv` (`order_purchase_timestamp`) | Feature | **CLEAN**: Known at checkout |
| `customer_state` | Geography | `olist_customers_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `customer_city` | Geography | `olist_customers_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `seller_state` | Geography | `olist_sellers_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `seller_city` | Geography | `olist_sellers_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `product_category_name`| Product | `olist_products_dataset.csv` | Feature | **CLEAN**: Known at checkout |
| `order_delivered_customer_date` | Outcome Timestamp | `olist_orders_dataset.csv` | Target Generation Only | **BLOCKED**: Forbidden as feature; rejected by API |
| `order_delivered_carrier_date` | Shipping Event | `olist_orders_dataset.csv` | Excluded | **BLOCKED**: Carrier handover occurs post-checkout |
| `order_approved_at` | Payment Event | `olist_orders_dataset.csv` | Excluded | **BLOCKED**: Approval occurs post-checkout |
| `review_score` | Post-Delivery Feedback | `olist_order_reviews_dataset.csv` | Excluded | **BLOCKED**: Review generated post-delivery |
| `review_comment_message`| Post-Delivery Feedback | `olist_order_reviews_dataset.csv` | Excluded | **BLOCKED**: Review generated post-delivery |
| `shipping_limit_date` | Seller Target Date | `olist_order_items_dataset.csv` | Excluded | **BLOCKED**: Marketplace operational deadline |

---

## 2. API Schema & Input Guardrails
The `/api/predict` endpoint explicitly enforces input validation:
```python
POST_ORDER_FIELDS = {
    "order_delivered_customer_date",
    "order_delivered_carrier_date",
    "review_score",
    "review_comment_message",
    "review_comment_title",
    "shipping_limit_date",
    "order_approved_at",
}
```
Any request containing any of these keys is immediately rejected with HTTP status `400 Bad Request` and an explicit error explanation.

---

## 3. Chronological Split Integrity Audit
To ensure zero lookahead bias, the chronological evaluation splits the 96,470 orders purely by `order_purchase_timestamp`:

1. **Training Partition (Earliest 70%)**:
   - Count: 67,529 orders
   - Time window: `2016-09-15 12:16:38` to `2018-04-15 20:12:35`
   - Late delivery rate: 9.03%
2. **Validation Partition (Middle 10%)**:
   - Count: 9,647 orders
   - Time window: `2018-04-15 20:17:11` to `2018-05-26 18:16:57`
   - Late delivery rate: 7.35%
3. **Test Partition (Latest 20%)**:
   - Count: 19,294 orders
   - Time window: `2018-05-26 18:18:03` to `2018-08-29 15:00:37`
   - Late delivery rate: 5.29%

### Boundary Verification:
- $\max(\text{Train Time}) < \min(\text{Val Time})$: `2018-04-15 20:12:35` < `2018-04-15 20:17:11` (Strictly non-overlapping, verified).
- $\max(\text{Val Time}) < \min(\text{Test Time})$: `2018-05-26 18:16:57` < `2018-05-26 18:18:03` (Strictly non-overlapping, verified).
- Row and order ID overlap across partitions: **Exactly 0 overlapping records**.
- Preprocessing transformation fit: Target encodings and city frequency mappings for chronological evaluation are fit **strictly on the training partition** and applied via out-of-fold lookup to validation and test sets.

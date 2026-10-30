# Target Definition: Late Delivery

## Official Problem Context
**DT-LSC-09 — Flag Orders at Risk of Late Delivery**
The objective is to identify patterns associated with late deliveries and flag orders at risk using only information available when an order is placed.

## Target Formula and Columns
The binary classification target `late_delivery` is defined as:
```text
late_delivery = 1 if order_delivered_customer_date > order_estimated_delivery_date else 0
```
Source columns from `olist_orders_dataset.csv`:
- `order_delivered_customer_date`: The recorded timestamp when the customer received the parcel.
- `order_estimated_delivery_date`: The estimated delivery date communicated to the customer at order checkout.

## Boundary and Tie Handling
- **Strict Inequality (`>`)**: An order is classified as **Late (1)** strictly when `order_delivered_customer_date > order_estimated_delivery_date`.
- If an order is delivered exactly on the estimated delivery date or earlier (`order_delivered_customer_date <= order_estimated_delivery_date`), it is classified as **On-Time (0)**.

## Cohort Selection & Exclusion Criteria
Out of the 99,441 total orders in the Olist dataset:
1. **Included Eligible Orders**:
   - `order_status == 'delivered'`
   - `order_purchase_timestamp.notna()`
   - `order_estimated_delivery_date.notna()`
   - `order_delivered_customer_date.notna()`
   - Total eligible cohort: **96,470 orders** (7,826 late, 88,644 on-time; **8.11% late delivery rate**).
2. **Excluded Orders (2,971 orders)**:
   - Orders without a customer delivery timestamp (2,965 orders): includes `canceled` (625), `unavailable` (609), `shipped` / in-transit (1,107), `invoiced` (314), `processing` (301), `created` (5), `approved` (2), plus 2 delivered orders with missing delivery date records.
   - Orders with missing purchase timestamp or estimated delivery date (6 orders).
   - *Honest Selection Bias Note*: Because training and evaluation require an observed delivery date, only delivered orders can be definitively labeled. The operational impact of cancelled/lost packages is documented as an inherent limitation of historical e-commerce delivery benchmarking.

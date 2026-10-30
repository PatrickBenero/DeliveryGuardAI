# Unavailable Comparisons & Valid Order-Time Proxies

## Requirement Dimension Analysis: DT-LSC-09
The hackathon problem statement requests identifying patterns associated with late deliveries across:
1. **Products**
2. **Shipping Modes**
3. **Regions**

---

### 1. Products: FULLY SUPPORTED
- **Dataset Source**: `olist_products_dataset.csv`, `olist_order_items_dataset.csv`, `product_category_name_translation.csv`.
- **Available Fields**:
  - `product_category_name` and English translation `product_category_name_english`.
  - Physical attributes: `product_weight_g`, `product_length_cm`, `product_height_cm`, `product_width_cm`, volumetric size ($L \times W \times H$).
  - Commercial attributes: `price`, `product_photos_qty`, `product_description_lenght`, `product_name_lenght`.
- **Status**: Implemented and fully compared.

---

### 2. Shipping Modes: NOT AVAILABLE IN OLIST DATASET (Proxies Implemented)
- **Investigation of Raw Data**:
  An exhaustive column inspection of all 9 CSV files in `data\raw\` (`olist_orders_dataset.csv`, `olist_order_items_dataset.csv`, `olist_order_payments_dataset.csv`, `olist_customers_dataset.csv`, `olist_sellers_dataset.csv`, `olist_products_dataset.csv`, `olist_order_reviews_dataset.csv`, `olist_geolocation_dataset.csv`, and `product_category_name_translation.csv`) reveals that **no explicit carrier service tier or shipping mode attribute** (e.g., "Standard", "Express", "Same-Day", "Air", "Ground") exists in the Brazilian Olist marketplace dataset.
- **Why Post-Order Carrier Events Cannot Be Used**:
  Fields such as `order_delivered_carrier_date` record when the carrier actually accepted the parcel, which occurs days after order placement. Using carrier handover time or carrier identity inferred post-dispatch would cause direct post-order data leakage.
- **Valid Order-Time Shipping Proxies Implemented**:
  In strict adherence to the competition guidelines, rather than omitting this dimension or fabricating shipping tiers, DeliveryGuard AI computes and visualizes verified order-time proxies for logistics friction:
  1. `freight_value` (BRL): Absolute freight fee charged to customer at checkout.
  2. `freight_to_price_ratio`: Proportion of logistics cost relative to order merchandise value (`freight_value / order_price`).
  3. `promised_delivery_window_days`: Number of calendar days between purchase timestamp and estimated delivery date (`(estimated_date - purchase_timestamp).dt.days`).
  4. `is_same_state`: Whether seller and customer reside in the same state (local vs cross-state fulfillment).
  5. `package_weight_kg`: Aggregated item weight from product catalog.
  6. `seller_count`: Number of distinct sellers involved in the order.
  7. `item_count`: Total parcel quantity.
- **Labeling Standard**: In all reports, API responses, and dashboard visuals, these factors are explicitly designated as **"Shipping & Logistics Proxies (Order-Time)"**, never falsely marketed as carrier service levels.

---

### 3. Regions: FULLY SUPPORTED
- **Dataset Source**: `olist_customers_dataset.csv`, `olist_sellers_dataset.csv`.
- **Available Fields**:
  - Customer Geography: `customer_state` (27 Brazilian federative units), `customer_city`.
  - Seller Geography: `seller_state`, `seller_city`.
  - Interstate Lane Routes: `route_state_pair` (`seller_state -> customer_state`), e.g., `SP -> RJ`, `SP -> SP`, `SP -> BA`.
  - Intrastate vs Interstate: `same_state` indicator (1 if seller and customer states match, 0 otherwise).
- **Macro-Region Grouping (IBGE Definition)**:
  - Southeast (Sudeste): SP, RJ, MG, ES
  - South (Sul): PR, SC, RS
  - Northeast (Nordeste): BA, PE, CE, MA, PB, RN, AL, PI, SE
  - Central-West (Centro-Oeste): DF, GO, MT, MS
  - North (Norte): AM, PA, RO, TO, AC, AP, RR
- **Status**: Implemented and fully compared.

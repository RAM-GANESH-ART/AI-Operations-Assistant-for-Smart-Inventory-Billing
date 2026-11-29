# AI Operations Assistant for Smart Inventory & Billing (`SmartStock AI`)
> **GLA University – Semester 3 Main Project**  
> **Live Demo**: [https://stockcast-ai.vercel.app](https://stockcast-ai.vercel.app)  
> **Domain**: Retail Demand Forecasting, Smart Inventory Optimization & Point-of-Sale Operations  
> **Tech Stack**: React 19 + TypeScript + Vite + Chart.js • FastAPI + Uvicorn • LightGBM (`LGBM-B2C-TWEEDIE-V2`) • PostgreSQL 16  
> **Target**: 7-Day Forward Product Demand (`Future7DayDemand` in units)

---

## 📊 Model Performance & Evolution

The predictive engine forecasts **7-day forward product demand (`Future7DayDemand`)** using strictly chronological train/validation/test splits with a **7-day calendar purge buffer** at all split boundaries to prevent lookahead bias and target leakage.

### 1. B2C Champion Model: LightGBM Tweedie (`LGBM-B2C-TWEEDIE-V2`)

Trained in `notebooks/05_lgbm_tweedie_optimization.ipynb` using **42 causal lag, rolling, exponential moving average (EMA), zero-ratio, momentum, calendar, price, and store-volume features** on the B2C retail segment (`Quantity <= 50`):

| Model Architecture | Test MAE ↓ | Test RMSE ↓ | Test $R^2$ ↑ | MAE Improvement vs. Level 0 | Status |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **B2C Level 0 Baseline (Global Mean)** | `26.0193` | `58.5954` | `-0.0445` | *Baseline* | Naive Reference |
| **B2C Level 1 Baseline (Product Historical Mean)** | `18.5774` | `50.6446` | `+0.2197` | +28.60% | Historical Heuristic |
| **LGBM B2C Tweedie (`LGBM-B2C-TWEEDIE-V2`)** ⭐ | **`13.5213`** | **`32.8778`** | **`+0.6712`** | **+48.03%** | **Active Production Model** |

#### Validation Experiments (`lgbm_b2c_validation_experiments.csv`)

| Experiment Model | Validation MAE ↓ | Validation RMSE ↓ | Validation $R^2$ ↑ | Training Time |
| :--- | :---: | :---: | :---: | :---: |
| **`LGBM-B2C-Tweedie-1.15`** ⭐ | **9.3051** | **22.4755** | **0.6164** | **13.07 s** |
| `LGBM-B2C-L2` | 9.4411 | 22.4771 | 0.6163 | 10.93 s |
| `LGBM-B2C-Tweedie-1.25` | 9.2671 | 22.4969 | 0.6157 | 15.16 s |

#### Top Feature Importances (`lgbm_b2c_feature_importance.csv`)

| Rank | Feature | Split Importance | Operational Meaning |
| :---: | :--- | :---: | :--- |
| 1 | `WeekOfYear` | `3310` | Seasonal week-of-year demand cycle |
| 2 | `AvgUnitPrice` | `2300` | Price-elasticity signal per product |
| 3 | `HistoricalMean` | `1968` | Long-run SKU demand baseline |
| 4 | `StoreRollingSum_7` | `1819` | Store-wide 7-day customer footfall/volume |
| 5 | `DayOfMonth` | `1499` | Intra-month payday/restocking cycle |
| 6 | `HistoricalStd` | `1350` | Demand volatility per SKU |
| 7 | `Momentum_30_90` | `1161` | Medium- vs long-term velocity trend |
| 8 | `EMA_30` | `892` | 30-day exponentially weighted sales trend |
| 9 | `RollingMean_90` | `805` | Quarterly rolling demand average |
| 10 | `Momentum_7_30` | `749` | Recent weekly surge vs monthly norm |

### 2. Earlier All-Segment Random Forest Benchmark (`RF-DEPTH-10`)

Prior 10-feature baseline across the unfiltered dataset (`289,777` holdout rows, retained in `optimized_random_forest_demand_model.joblib` for comparison):

| Model Architecture | Test MAE ↓ | Test RMSE ↓ | Test $R^2$ ↑ |
| :--- | :---: | :---: | :---: |
| Level 0 Baseline (`18.3150` Global Mean) | `38.9465` | `188.9420` | `-0.0077` |
| Level 1 Baseline (Product Historical Mean) | `28.7596` | `182.2648` | `+0.0623` |
| Initial Random Forest Regressor | `26.4215` | `178.5120` | `+0.1004` |
| Optimized Random Forest (`RF-DEPTH-10`) | `24.2222` | `174.7635` | `+0.1379` |

---

## 📦 Store Operations, Reorder Engine & Live POS Sync

- **Active Store Catalog & Background ML Ledger**: PostgreSQL manages **100 active store products** across 7 categories (`Bakery`, `Beverages`, `Dairy`, `Grocery`, `Household`, `Personal`, `Snacks`) alongside 1.46M+ historical UCI retail daily ledger rows for ML feature history.
- **Live POS → ML Feedback Loop**: Every completed checkout in `BillingService.process_checkout()` deducts inventory with row-level `SELECT ... FOR UPDATE` locks, creates invoice & movement records, and atomically UPSERTs today's sold quantity into `daily_product_sales` (`CURRENT_DATE`), immediately updating AI demand curves and store analytics.
- **SRS Reorder Quantity Formula (`reorder_engine.py`)**:
  $$\text{SuggestedOrderQty} = \lceil\max(0, \text{PredictedDemand7Day} + \text{SafetyStock} - \text{AvailableStock})\rceil$$
  where $\text{AvailableStock} = \text{CurrentStock} - \text{ReservedStock}$.
- **Reorder Point & Unified Risk Classification**:
  $$\text{ReorderPoint} = (\text{AvgDailyDemand} \times \text{LeadTimeDays}) + \text{SafetyStock}$$
  Used consistently across both **AI Demand Forecasting** and **Smart Reorder Recommendations**:
  - **High** (`OUT_OF_STOCK`, `CRITICAL`, or `AvailableStock < PredictedDemand7Day`)
  - **Medium** (`REORDER_REQUIRED`)
  - **Low** (`HEALTHY`, `OVERSTOCKED`)
- **Level 0 Fallback (FR-2.4)**: Applies `LEVEL_0_GLOBAL_TRAINING_MEAN_7DAY = 18.3150` if a product lacks 7 days of sales history or model inference fails.
- **Shop Owner Manual Override (FR-2.5)**: Supports per-SKU purchase order quantity overrides with live reorder cost calculation.

---

## 📁 Repository Structure

```text
├── .gitignore
├── README.md
├── DATA_DICTIONARY.md
├── SRS_v1.0_22515500047_Smart_inventory_.pdf
└── smart-inventory-ai/
    ├── backend/
    │   ├── main.py                                 # FastAPI app, lifespan ML loading & CORS
    │   ├── routers/
    │   │   ├── products.py                         # Active catalog browsing, search & stock filtering
    │   │   ├── forecast.py                         # Single-SKU daily ML curves & batched top forecasts
    │   │   ├── reorder.py                          # Reorder recommendations, categories & risk status
    │   │   ├── billing.py                          # POS checkout, atomic invoices & GST receipts
    │   │   ├── dashboard.py                        # Executive KPIs, stock alerts & category breakdown
    │   │   └── reports.py                          # Store analytics (daily trend, category, weekday)
    │   └── tests/
    │       └── test_api.py                         # 18-test FastAPI endpoint & idempotency suite
    ├── frontend/
    │   ├── public/assets/charts/                   # Matplotlib static figures generated from DB
    │   ├── src/
    │   │   ├── components/                         # Dashboard, Billing, Transactions, Inventory,
    │   │   │                                       # Forecasting, Reorder, Reports, Settings, Modals
    │   │   ├── services/api.ts                     # Centralized FastAPI client
    │   │   ├── types/index.ts                      # TypeScript data contracts
    │   │   ├── App.tsx                             # Navigation shell & live POS refresh hooks
    │   │   └── index.css                           # Dark operational theme styles
    │   ├── package.json                            # React 19, TypeScript, Vite & Chart.js 4
    │   └── vite.config.ts                          # Vite dev server & /api proxy to FastAPI
    ├── data/
    │   ├── Online Retail.xlsx                      # Raw UCI Online Retail dataset
    │   └── processed_daily_sales.csv               # Cleaned daily sales grid
    ├── database/
    │   ├── schema.sql                              # PostgreSQL 16 relational schema (7 core tables)
    │   ├── connection.py                           # Connection pool & transaction context manager
    │   ├── init_db.py                              # Database initialization & schema deployment
    │   ├── import_sales.py                         # Bulk COPY & aggregate validation
    │   ├── seed_demo_data.py                       # Demo seeding utilities
    │   └── test_database.py                        # 12-test PostgreSQL integrity & concurrency suite
    ├── models/
    │   ├── optimized_demand_model_lgbm.joblib      # Active champion model (LGBM-B2C-TWEEDIE-V2)
    │   └── optimized_random_forest_demand_model.joblib # Prior all-segment RF-DEPTH-10 baseline
    ├── notebooks/
    │   ├── 01_data_preprocessing.ipynb             # Ingestion, cleaning & calendar expansion
    │   ├── 02_baseline.ipynb                       # Level 0 & Level 1 naive/historical baselines
    │   ├── 03_feature_engineering_random_forest.ipynb # 10-feature RF pipeline
    │   ├── 04_model_experimentation.ipynb          # Validation tuning & holdout evaluation
    │   └── 05_lgbm_tweedie_optimization.ipynb      # B2C segmentation & 42-feature LightGBM Tweedie
    ├── results/
    │   ├── lgbm_b2c_final_comparison.csv
    │   ├── lgbm_b2c_validation_experiments.csv
    │   ├── lgbm_b2c_feature_importance.csv
    │   └── ...
    └── services/
        ├── reorder_engine.py                       # Inventory classification & reorder math
        ├── test_reorder_engine.py                  # Unit test suite for reorder engine
        ├── billing_service.py                      # ACID checkout, row locks & daily sales sync
        └── idempotency_service.py                  # PostgreSQL Idempotency-Key deduplication
```

---

## 🗄️ Database Architecture (PostgreSQL 16)

1. **`users`**: Operator accounts and RBAC (`OWNER`, `MANAGER`, `CASHIER`).
2. **`products`**: SKU catalog with `is_active` scoping, category taxonomy, unit price, and integrity constraints (`current_stock >= 0`, `reserved_stock <= current_stock`, `unit_price >= 0`, `lead_time_days > 0`).
3. **`stock_movements`**: Immutable audit ledger tracking stock deductions and adjustments.
4. **`daily_product_sales`**: Daily product sales history combining UCI historical records and live POS store transactions.
5. **`demand_forecasts`**: Demand prediction audit tracking.
6. **`invoices`**: Customer invoices with tax-inclusive 5% GST receipt consistency and payment methods (`CASH`, `CARD`, `UPI`, `CREDIT`).
7. **`invoice_items`**: Itemized invoice lines linking quantities, unit prices, and SKUs.

*(Transactional checkout employs `SELECT ... FOR UPDATE` pessimistic locking to prevent overselling under concurrent requests, plus `idempotency_keys` SHA-256 verification for safe POS retries.)*

---

## 🚀 Backend REST API Endpoints

| Method | Endpoint | Description |
| :---: | :--- | :--- |
| `GET` | `/`, `/api/health` | API health check and loaded ML model status |
| `GET` | `/docs` | Interactive Swagger UI API documentation |
| `GET` | `/api/products` | Browse active catalog with pagination, search, category & low-stock filtering |
| `GET` | `/api/products/{stock_code}` | Detailed stock thresholds and valuation for a SKU |
| `GET` | `/api/forecast/{stock_code}` | 7-day `LGBM-B2C-TWEEDIE-V2` forecast, real past 7 days, weekday-calibrated daily curve, and risk status |
| `GET` | `/api/forecast-top` | Batched LightGBM 7-day predictions across all active store items |
| `GET` | `/api/reorder-recommendations` | Automated reorder quantities, unit pricing, categories, and priority status |
| `POST` | `/api/billing/checkout` | Atomic POS checkout, invoice creation, stock deduction, and live `daily_product_sales` sync (`Idempotency-Key` supported) |
| `GET` | `/api/invoices`, `/api/invoices/{invoice_no}` | Invoice history with itemized line counts and printable receipt details |
| `GET` | `/api/dashboard/summary` | Store KPIs, top inventory valuation chart data, category counts, and critical alerts |
| `GET` | `/api/reports/analytics` | Timeframe (`30`, `7`, `today`) & category-filtered daily trends, category revenue shares, top items, and weekday sales |

---

## 🛠️ Quickstart & Testing

1. **Install Python Dependencies**:
   ```bash
   pip install pandas numpy scikit-learn lightgbm openpyxl matplotlib joblib jupyter psycopg2-binary sqlalchemy fastapi uvicorn pydantic httpx
   ```

2. **Verify Reorder Engine, Database & API Test Suites**:
   ```bash
   cd smart-inventory-ai
   python services/test_reorder_engine.py
   python -m unittest backend.tests.test_api database.test_database -v
   ```

3. **Start FastAPI Backend (`http://127.0.0.1:8000`)**:
   ```bash
   cd smart-inventory-ai/backend
   python -m uvicorn main:app --host 127.0.0.1 --port 8000
   ```
   Swagger documentation is available at `http://127.0.0.1:8000/docs`.

4. **Install Frontend Packages & Start Vite Dev Server (`http://127.0.0.1:5173`)**:
   ```bash
   cd smart-inventory-ai/frontend
   npm install
   npm run dev -- --host 127.0.0.1 --port 5173
   ```

5. **Model Inference Example**:
   ```python
   import joblib

   artifact = joblib.load("smart-inventory-ai/models/optimized_demand_model_lgbm.joblib")
   model = artifact["model"]
   features = artifact["feature_columns"]  # 42 causal features
   print("Loaded:", artifact["model_version"], "| Features:", len(features))
   ```

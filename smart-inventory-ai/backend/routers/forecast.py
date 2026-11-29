"""
Demand Forecasting Router
Serves 7-day demand predictions from the loaded ML model (LGBM-B2C-TWEEDIE-V2).
Provides real historical 7-day sales and weekday-calibrated daily forecast curves
from PostgreSQL `daily_product_sales`, plus batched top-demand predictions.
"""

from datetime import timedelta
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from connection import get_connection
from reorder_engine import (
    ProductInventoryItem,
    ReorderRecommendationEngine,
    StockStatus,
)

router = APIRouter()
_risk_engine = ReorderRecommendationEngine(default_lead_time_days=3)

# Level 0 fallback constant (from Notebook 02 training mean)
LEVEL_0_FALLBACK = 18.3150


def _classify_risk(
    stock_code: str,
    product_name: str,
    current_stock: int,
    minimum_stock: int,
    safety_stock: int,
    reserved_stock: int,
    unit_price: float,
    lead_time_days: int,
    max_capacity: Optional[int],
    predicted_7day_demand: float,
) -> tuple[str, str]:
    """Compute unified stockout risk and status using ReorderRecommendationEngine."""
    item = ProductInventoryItem(
        stock_code=stock_code,
        product_name=product_name,
        current_stock=int(current_stock),
        minimum_stock=int(minimum_stock or 0),
        safety_stock=int(safety_stock or 0),
        reserved_stock=int(reserved_stock or 0),
        unit_price=float(unit_price),
        lead_time_days=int(lead_time_days or 3),
        max_capacity=max_capacity,
    )
    rec = _risk_engine.evaluate(item, predicted_7day_demand=predicted_7day_demand)
    if rec.stock_status in (StockStatus.OUT_OF_STOCK, StockStatus.CRITICAL) or rec.available_stock < predicted_7day_demand:
        return "High", rec.stock_status.value
    if rec.stock_status == StockStatus.REORDER_REQUIRED:
        return "Medium", rec.stock_status.value
    return "Low", rec.stock_status.value


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------
class DailySeriesPoint(BaseModel):
    date: str
    label: str
    value: float


class ForecastResponse(BaseModel):
    stock_code: str
    product_name: str
    predicted_demand_7day: float
    model_version: str
    is_fallback: bool
    fallback_reason: Optional[str] = None
    average_daily_demand: float
    historical_avg_daily: float = 0.0
    unit_price: float
    current_stock: int
    available_stock: int
    stockout_risk: str = "Low"
    stock_status: str = "HEALTHY"
    past_7_days: list[DailySeriesPoint] = []
    forecast_7_days: list[DailySeriesPoint] = []


class TopForecastItem(BaseModel):
    stock_code: str
    product_name: str
    category: Optional[str] = None
    available_stock: int
    unit_price: float
    predicted_demand_7day: float
    risk: str


class TopForecastResponse(BaseModel):
    model_version: str
    items: list[TopForecastItem]


# ---------------------------------------------------------------------------
# Helpers for feature building and real daily curves
# ---------------------------------------------------------------------------
def _compute_features_from_rows(
    rows: list,
    avg_unit_price: float,
    store_rolling_sum_7: Optional[float],
    feature_columns: list,
) -> Optional[list]:
    """Compute the 42-feature vector from a product's chronological (sale_date, units_sold) rows."""
    import numpy as np
    import pandas as pd

    if len(rows) < 7:
        return None

    last_date = rows[-1][0]
    sales = [float(r[1]) for r in rows]
    s = pd.Series(sales, dtype=float)
    n = len(sales)

    def get_lag(k: int) -> float:
        return sales[-k] if n >= k else 0.0

    target_date = last_date + timedelta(days=1)
    day_of_week = target_date.weekday()

    lag_7 = get_lag(7)
    lag_14 = get_lag(14)
    lag_21 = get_lag(21)
    lag_28 = get_lag(28)
    weekday_lags = [lag_7] + [v for k, v in [(14, lag_14), (21, lag_21), (28, lag_28)] if n >= k]

    rolling_mean_7 = float(s.iloc[-7:].mean())
    rolling_mean_30 = float(s.iloc[-30:].mean())
    rolling_mean_90 = float(s.iloc[-90:].mean())
    rolling_sum_7 = float(s.iloc[-7:].sum())
    prev_week_sum_7 = float(s.iloc[-14:-7].sum()) if n >= 8 else rolling_sum_7
    resolved_store_sum = float(store_rolling_sum_7) if store_rolling_sum_7 is not None else rolling_sum_7

    feature_map = {
        "Lag_1": get_lag(1),
        "Lag_2": get_lag(2),
        "Lag_3": get_lag(3),
        "Lag_7": lag_7,
        "Lag_14": lag_14,
        "Lag_21": lag_21,
        "Lag_28": lag_28,
        "Lag_30": get_lag(30) if n >= 30 else sales[0],
        "SameWeekdayMean_4w": float(np.mean(weekday_lags)),
        "RollingMean_3": float(s.iloc[-3:].mean()),
        "RollingMean_7": rolling_mean_7,
        "RollingMean_14": float(s.iloc[-14:].mean()),
        "RollingMean_30": rolling_mean_30,
        "RollingMean_60": float(s.iloc[-60:].mean()),
        "RollingMean_90": rolling_mean_90,
        "RollingStd_7": float(s.iloc[-7:].std(ddof=1)) if len(s.iloc[-7:]) > 1 else 0.0,
        "RollingStd_30": float(s.iloc[-30:].std(ddof=1)) if len(s.iloc[-30:]) > 1 else 0.0,
        "RollingMax_7": float(s.iloc[-7:].max()),
        "RollingMax_30": float(s.iloc[-30:].max()),
        "RollingMedian_30": float(s.iloc[-30:].median()),
        "RollingQ75_30": float(s.iloc[-30:].quantile(0.75)),
        "RollingSum_7": rolling_sum_7,
        "PrevWeekSum_7": prev_week_sum_7,
        "RollingSum_28": float(s.iloc[-28:].sum()),
        "HistoricalMean": float(s.mean()),
        "HistoricalStd": float(s.std(ddof=1)) if n > 1 else 0.0,
        "EMA_7": float(s.ewm(span=7, min_periods=1).mean().iloc[-1]),
        "EMA_14": float(s.ewm(span=14, min_periods=1).mean().iloc[-1]),
        "EMA_30": float(s.ewm(span=30, min_periods=1).mean().iloc[-1]),
        "ZeroRatio_7": float((s.iloc[-7:] == 0).mean()),
        "ZeroRatio_30": float((s.iloc[-30:] == 0).mean()),
        "Momentum_7_30": rolling_mean_7 / (rolling_mean_30 + 0.1),
        "Momentum_30_90": rolling_mean_30 / (rolling_mean_90 + 0.1),
        "WoW_Diff": rolling_sum_7 - prev_week_sum_7,
        "DayOfWeek": day_of_week,
        "IsWeekend": 1 if day_of_week in (5, 6) else 0,
        "DayOfMonth": target_date.day,
        "WeekOfYear": int(target_date.isocalendar().week),
        "Month": target_date.month,
        "Year": target_date.year,
        "AvgUnitPrice": avg_unit_price,
        "StoreRollingSum_7": resolved_store_sum,
    }

    try:
        return [feature_map[col] for col in feature_columns]
    except KeyError:
        return None


def _build_daily_series(
    rows: list,
    store_dow_means: dict[int, float],
    predicted_7day: float,
) -> tuple[float, list[DailySeriesPoint], list[DailySeriesPoint]]:
    """
    Build real past-7-day sales points from PostgreSQL and distribute the 7-day ML prediction
    across the next 7 calendar days using real SKU + store weekday seasonality.
    """
    from datetime import date

    today = date.today()
    is_current_store = bool(rows) and (today - rows[-1][0]).days <= 30

    if is_current_store:
        anchor_date = max(today, rows[-1][0])
        sales_by_date = {d: float(u) for d, u in rows}
        recent_rows = [
            (anchor_date - timedelta(days=offset), sales_by_date.get(anchor_date - timedelta(days=offset), 0.0))
            for offset in range(6, -1, -1)
        ]
    else:
        anchor_date = rows[-1][0] if rows else today
        recent_rows = rows[-7:] if rows else []

    past_7_days = [
        DailySeriesPoint(
            date=str(d),
            label=(f"Today ({d.day})" if is_current_store and d == today else d.strftime("%b %d")),
            value=round(float(u), 2),
        )
        for d, u in recent_rows
    ]

    hist_avg_daily = (
        round(sum(float(u) for _, u in recent_rows) / len(recent_rows), 2)
        if recent_rows
        else 0.0
    )

    # Compute SKU weekday profile smoothed toward SKU mean + store weekday profile
    sku_overall = (sum(float(u) for _, u in rows) / len(rows)) if rows else 1.0
    sku_dow_vals: dict[int, list[float]] = {w: [] for w in range(7)}
    for d, u in rows:
        sku_dow_vals[d.weekday()].append(float(u))

    store_overall = (sum(store_dow_means.values()) / len(store_dow_means)) if store_dow_means else 1.0
    if store_overall <= 0:
        store_overall = 1.0

    start_date = (anchor_date + timedelta(days=1)) if rows else today
    raw_weights: list[float] = []
    target_dates: list[date] = []

    for offset in range(7):
        d = start_date + timedelta(days=offset)
        w = d.weekday()
        target_dates.append(d)

        # Normalized SKU factor around 1.0 (smoothed to avoid collapsing sparse weekdays to 0)
        sku_list = sku_dow_vals.get(w, [])
        sku_w_mean = (sum(sku_list) / len(sku_list)) if sku_list else sku_overall
        sku_ratio = (sku_w_mean + 0.5 * sku_overall + 0.1) / (1.5 * sku_overall + 0.1)

        # Normalized store-wide active-catalog weekday seasonality around 1.0
        store_w_mean = store_dow_means.get(w, store_overall)
        store_ratio = store_w_mean / store_overall if store_overall > 0 else 1.0

        combined_weight = max(0.25, 0.55 * sku_ratio + 0.45 * store_ratio)
        raw_weights.append(combined_weight)

    weight_sum = sum(raw_weights) or 7.0
    daily_vals = [round(predicted_7day * (w / weight_sum), 2) for w in raw_weights]

    forecast_7_days = [
        DailySeriesPoint(
            date=str(d),
            label=d.strftime("%a %d"),
            value=val,
        )
        for d, val in zip(target_dates, daily_vals)
    ]

    return hist_avg_daily, past_7_days, forecast_7_days


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get("/forecast-top", response_model=TopForecastResponse)
def get_top_forecasts(limit: int = Query(10, ge=1, le=100)):
    """
    Compute real 7-day LightGBM forecasts across all active store items in one batch
    and return the highest-demand items with live stockout risk.
    """
    from main import ml_model
    import pandas as pd

    model_version = ml_model.get("model_version", "Level-0-Fallback") if "model" in ml_model else "Level-0-Fallback"

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT stock_code, product_name, category, unit_price,
                       current_stock, minimum_stock, safety_stock, reserved_stock,
                       lead_time_days, max_capacity
                FROM products
                WHERE is_active = TRUE
                ORDER BY stock_code ASC
            """)
            active_products = cur.fetchall()

            if not active_products:
                return TopForecastResponse(model_version=model_version, items=[])

            active_codes = [p[0] for p in active_products]
            cur.execute("""
                SELECT stock_code, sale_date, units_sold
                FROM daily_product_sales
                WHERE stock_code = ANY(%s)
                ORDER BY stock_code ASC, sale_date ASC
            """, (active_codes,))
            sales_rows = cur.fetchall()

            cur.execute("""
                SELECT sale_date, SUM(units_sold)::float AS daily_total
                FROM daily_product_sales
                GROUP BY sale_date
                ORDER BY sale_date DESC
                LIMIT 100
            """)
            store_daily_rows = cur.fetchall()

    # Group sales rows per SKU
    sales_by_sku: dict[str, list] = {c: [] for c in active_codes}
    for code, sdate, units in sales_rows:
        sales_by_sku[code].append((sdate, units))

    # Build store rolling 7-day average lookup sorted chronologically
    store_daily_sorted = sorted(store_daily_rows, key=lambda x: x[0])

    def store_avg_ending_at(target_end_date) -> Optional[float]:
        recent = [tot for dt, tot in store_daily_sorted if dt <= target_end_date][-7:]
        return (sum(recent) / len(recent)) if recent else None

    feature_rows = []
    feature_indices = []
    if "model" in ml_model:
        feature_cols = ml_model["features"]
        for idx, row in enumerate(active_products):
            code = row[0]
            price = row[3]
            sku_rows = sales_by_sku.get(code, [])
            if len(sku_rows) >= 7:
                last_dt = sku_rows[-1][0]
                feats = _compute_features_from_rows(
                    sku_rows,
                    float(price),
                    store_avg_ending_at(last_dt),
                    feature_cols,
                )
                if feats is not None:
                    feature_rows.append(feats)
                    feature_indices.append(idx)

    preds_by_idx: dict[int, float] = {}
    if feature_rows and "model" in ml_model:
        feature_df = pd.DataFrame(feature_rows, columns=ml_model["features"])
        batch_preds = ml_model["model"].predict(feature_df)
        for idx, pred in zip(feature_indices, batch_preds):
            preds_by_idx[idx] = round(max(0.0, float(pred)), 2)

    results = []
    for idx, (code, name, cat, price, c_stock, min_s, safe_s, res_s, lead_d, max_c) in enumerate(active_products):
        pred7 = preds_by_idx.get(idx, LEVEL_0_FALLBACK)
        avail = int(c_stock) - int(res_s)
        risk, _status = _classify_risk(
            stock_code=code,
            product_name=name,
            current_stock=c_stock,
            minimum_stock=min_s,
            safety_stock=safe_s,
            reserved_stock=res_s,
            unit_price=float(price),
            lead_time_days=lead_d,
            max_capacity=max_c,
            predicted_7day_demand=pred7,
        )
        results.append(
            TopForecastItem(
                stock_code=code,
                product_name=name,
                category=cat,
                available_stock=avail,
                unit_price=float(price),
                predicted_demand_7day=pred7,
                risk=risk,
            )
        )

    results.sort(key=lambda x: x.predicted_demand_7day, reverse=True)
    return TopForecastResponse(model_version=model_version, items=results[:limit])


@router.get("/forecast/{stock_code}", response_model=ForecastResponse)
def get_forecast(stock_code: str):
    """
    Get the 7-day demand forecast and real daily sales/forecast curve for a single product.
    """
    from main import ml_model

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT stock_code, product_name, unit_price, current_stock, reserved_stock,
                       minimum_stock, safety_stock, lead_time_days, max_capacity
                FROM products
                WHERE stock_code = %s
            """, (stock_code,))
            product = cur.fetchone()

            if not product:
                raise HTTPException(status_code=404, detail=f"Product '{stock_code}' not found.")

            p_code, p_name, p_price, p_stock, p_reserved, p_min, p_safe, p_lead, p_max_cap = product
            available = p_stock - p_reserved

            cur.execute("""
                SELECT sale_date, units_sold
                FROM daily_product_sales
                WHERE stock_code = %s
                ORDER BY sale_date ASC
            """, (stock_code,))
            rows = cur.fetchall()

            store_rolling_sum_7 = None
            if rows:
                last_date = rows[-1][0]
                cur.execute("""
                    SELECT AVG(daily_total) FROM (
                        SELECT sale_date, SUM(units_sold) AS daily_total
                        FROM daily_product_sales
                        WHERE sale_date <= %s
                        GROUP BY sale_date
                        ORDER BY sale_date DESC
                        LIMIT 7
                    ) sub
                """, (last_date,))
                store_row = cur.fetchone()
                if store_row and store_row[0] is not None:
                    store_rolling_sum_7 = float(store_row[0])

            # Store-wide active-catalog weekday profile from PostgreSQL for daily decomposition
            cur.execute("""
                SELECT EXTRACT(ISODOW FROM dps.sale_date)::int - 1 AS py_dow,
                       AVG(day_total)::float AS avg_day_units
                FROM (
                    SELECT dps.sale_date, SUM(dps.units_sold) AS day_total
                    FROM daily_product_sales dps
                    JOIN products p ON p.stock_code = dps.stock_code
                    WHERE p.is_active = TRUE
                    GROUP BY dps.sale_date
                ) dps
                GROUP BY py_dow
            """)
            store_dow_means = {int(r[0]): float(r[1]) for r in cur.fetchall() if r[1] and r[1] > 0}

    predicted = None
    is_fallback = True
    fallback_reason = None
    model_version = ml_model.get("model_version", "RF-DEPTH-10")

    if "model" in ml_model:
        try:
            features = _compute_features_from_rows(
                rows,
                float(p_price),
                store_rolling_sum_7,
                ml_model["features"],
            )
            if features is not None:
                import pandas as pd
                feature_df = pd.DataFrame([features], columns=ml_model["features"])
                predicted = float(ml_model["model"].predict(feature_df)[0])
                predicted = max(0.0, predicted)
                is_fallback = False
            else:
                fallback_reason = "Insufficient sales history for feature generation."
        except Exception as e:
            fallback_reason = f"Model prediction error: {str(e)}"
    else:
        fallback_reason = "ML model not loaded. Using Level 0 Training Mean."

    if is_fallback:
        predicted = LEVEL_0_FALLBACK
        model_version = "Level-0-Fallback"

    avg_daily = round(predicted / 7.0, 4)
    hist_avg_daily, past_7_days, forecast_7_days = _build_daily_series(
        rows=rows,
        store_dow_means=store_dow_means,
        predicted_7day=predicted,
    )
    stockout_risk, stock_status = _classify_risk(
        stock_code=p_code,
        product_name=p_name,
        current_stock=p_stock,
        minimum_stock=p_min,
        safety_stock=p_safe,
        reserved_stock=p_reserved,
        unit_price=float(p_price),
        lead_time_days=p_lead,
        max_capacity=p_max_cap,
        predicted_7day_demand=predicted,
    )

    return ForecastResponse(
        stock_code=p_code,
        product_name=p_name,
        predicted_demand_7day=round(predicted, 4),
        model_version=model_version,
        is_fallback=is_fallback,
        fallback_reason=fallback_reason,
        average_daily_demand=avg_daily,
        historical_avg_daily=hist_avg_daily,
        unit_price=float(p_price),
        current_stock=p_stock,
        available_stock=available,
        stockout_risk=stockout_risk,
        stock_status=stock_status,
        past_7_days=past_7_days,
        forecast_7_days=forecast_7_days,
    )


def _build_features(stock_code: str, feature_columns: list) -> Optional[list]:
    """
    Build the feature vector for a product from its historical sales and store volume.
    Preserved for callers (e.g., reorder router) that invoke single-SKU feature extraction.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT sale_date, units_sold
                FROM daily_product_sales
                WHERE stock_code = %s
                ORDER BY sale_date ASC
            """, (stock_code,))
            rows = cur.fetchall()

            if len(rows) < 7:
                return None

            cur.execute("SELECT unit_price FROM products WHERE stock_code = %s", (stock_code,))
            price_row = cur.fetchone()

            last_date = rows[-1][0]
            cur.execute("""
                SELECT AVG(daily_total) FROM (
                    SELECT sale_date, SUM(units_sold) AS daily_total
                    FROM daily_product_sales
                    WHERE sale_date <= %s
                    GROUP BY sale_date
                    ORDER BY sale_date DESC
                    LIMIT 7
                ) sub
            """, (last_date,))
            store_row = cur.fetchone()

    avg_unit_price = float(price_row[0]) if price_row else 0.0
    store_rolling_sum_7 = float(store_row[0]) if (store_row and store_row[0] is not None) else None
    return _compute_features_from_rows(rows, avg_unit_price, store_rolling_sum_7, feature_columns)

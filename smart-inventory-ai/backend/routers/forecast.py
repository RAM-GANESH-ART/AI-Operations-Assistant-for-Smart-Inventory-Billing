"""
Demand Forecasting Router
Serves 7-day demand predictions from the trained Random Forest model.
Falls back to Level 0 Global Training Mean (18.3150) for unknown products.
"""

from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from connection import get_connection

router = APIRouter()

# Level 0 fallback constant (from Notebook 02 training mean)
LEVEL_0_FALLBACK = 18.3150


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------
class ForecastResponse(BaseModel):
    stock_code: str
    product_name: str
    predicted_demand_7day: float
    model_version: str
    is_fallback: bool
    fallback_reason: Optional[str] = None
    average_daily_demand: float
    unit_price: float
    current_stock: int
    available_stock: int


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get("/forecast/{stock_code}", response_model=ForecastResponse)
def get_forecast(stock_code: str):
    """
    Get the 7-day demand forecast for a single product.

    Uses the loaded Random Forest model (RF-DEPTH-10) if available.
    Falls back to Level 0 Training Mean (18.3150) if model is unavailable
    or the product has insufficient history for feature generation.
    """
    # Import here to avoid circular import at module level
    from main import ml_model

    # Validate product exists
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT stock_code, product_name, unit_price, current_stock, reserved_stock
                FROM products
                WHERE stock_code = %s
            """, (stock_code,))
            product = cur.fetchone()

    if not product:
        raise HTTPException(status_code=404, detail=f"Product '{stock_code}' not found.")

    p_code, p_name, p_price, p_stock, p_reserved = product
    available = p_stock - p_reserved

    # Attempt ML prediction
    predicted = None
    is_fallback = True
    fallback_reason = None
    model_version = ml_model.get("model_version", "RF-DEPTH-10")

    if "model" in ml_model:
        try:
            features = _build_features(stock_code, ml_model["features"])
            if features is not None:
                import pandas as pd
                feature_df = pd.DataFrame([features], columns=ml_model["features"])
                predicted = float(ml_model["model"].predict(feature_df)[0])
                predicted = max(0.0, predicted)  # demand cannot be negative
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

    return ForecastResponse(
        stock_code=p_code,
        product_name=p_name,
        predicted_demand_7day=round(predicted, 4),
        model_version=model_version,
        is_fallback=is_fallback,
        fallback_reason=fallback_reason,
        average_daily_demand=avg_daily,
        unit_price=float(p_price),
        current_stock=p_stock,
        available_stock=available,
    )


def _build_features(stock_code: str, feature_columns: list) -> Optional[list]:
    """
    Build the feature vector for a product from its historical sales and store volume.
    Supports both the 42-feature LGBM-TWEEDIE-V2 model and the 10-feature RF fallback.
    Returns None if insufficient history (< 7 days) exists.
    """
    from datetime import timedelta
    import numpy as np
    import pandas as pd

    with get_connection() as conn:
        with conn.cursor() as cur:
            # Fetch chronological sales history for this product
            cur.execute("""
                SELECT sale_date, units_sold
                FROM daily_product_sales
                WHERE stock_code = %s
                ORDER BY sale_date ASC
            """, (stock_code,))
            rows = cur.fetchall()

            if len(rows) < 7:
                return None

            # Fetch unit price from products table
            cur.execute(
                "SELECT unit_price FROM products WHERE stock_code = %s",
                (stock_code,),
            )
            price_row = cur.fetchone()

            last_date = rows[-1][0]
            # Fetch 7-day rolling mean of store-wide daily unit volume ending at last_date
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

    sales = [float(r[1]) for r in rows]
    s = pd.Series(sales, dtype=float)
    n = len(sales)

    def get_lag(k: int) -> float:
        return sales[-k] if n >= k else 0.0

    # Target date T is the day immediately following the latest recorded sale_date (T-1)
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

    avg_unit_price = float(price_row[0]) if price_row else 0.0
    store_rolling_sum_7 = float(store_row[0]) if (store_row and store_row[0] is not None) else rolling_sum_7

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
        "StoreRollingSum_7": store_rolling_sum_7,
    }

    try:
        return [feature_map[col] for col in feature_columns]
    except KeyError:
        return None

"""
Reports Analytics Router
Provides real-time store sales trends, category revenue shares, top-performing products,
day-of-week demand patterns, and inventory health breakdown from PostgreSQL.
"""

from datetime import date, timedelta
from typing import Optional
from fastapi import APIRouter, Query
from pydantic import BaseModel

from connection import get_connection

router = APIRouter()


class DailyTrendPoint(BaseModel):
    date: str
    label: str
    revenue: float
    units: int


class CategoryRevenueItem(BaseModel):
    category: str
    revenue: float
    units: int
    share_pct: float


class TopRevenueItem(BaseModel):
    stock_code: str
    product_name: str
    category: Optional[str] = None
    units_sold: int
    revenue: float


class WeekdaySalesItem(BaseModel):
    day: str
    units: int
    revenue: float


class InventoryHealthBreakdown(BaseModel):
    healthy_count: int
    low_stock_count: int
    critical_count: int


class ReportsAnalyticsResponse(BaseModel):
    timeframe: str
    category: str
    start_date: str
    end_date: str
    total_revenue: float
    total_units: int
    store_total_revenue: float
    daily_trend: list[DailyTrendPoint]
    category_revenue: list[CategoryRevenueItem]
    top_items: list[TopRevenueItem]
    day_of_week: list[WeekdaySalesItem]
    inventory_health: InventoryHealthBreakdown


@router.get("/reports/analytics", response_model=ReportsAnalyticsResponse)
def get_reports_analytics(
    timeframe: str = Query("30", pattern="^(30|7|today)$"),
    category: str = Query("all"),
):
    """
    Aggregate store analytics strictly from live PostgreSQL tables (`daily_product_sales` + `products`).
    """
    cat_filter = None if category.lower() == "all" else category

    with get_connection() as conn:
        with conn.cursor() as cur:
            # Determine window end date from active catalog sales (or CURRENT_DATE for 'today')
            cur.execute("""
                SELECT COALESCE(MAX(dps.sale_date), CURRENT_DATE)
                FROM daily_product_sales dps
                JOIN products p ON p.stock_code = dps.stock_code
                WHERE p.is_active = TRUE
            """)
            max_sale_date = cur.fetchone()[0]

            if timeframe == "today":
                start_date = date.today()
                end_date = date.today()
            elif timeframe == "7":
                end_date = max(max_sale_date, date.today())
                start_date = end_date - timedelta(days=6)
            else:
                end_date = max(max_sale_date, date.today())
                start_date = end_date - timedelta(days=29)

            cat_clause = "AND LOWER(p.category) = LOWER(%s)" if cat_filter else ""
            base_params = [start_date, end_date] + ([cat_filter] if cat_filter else [])

            # 1. Daily Sales Trend & Revenue Dynamics
            cur.execute(
                f"""
                SELECT dps.sale_date,
                       COALESCE(SUM(dps.units_sold), 0)::int AS units,
                       COALESCE(SUM(dps.units_sold * p.unit_price), 0)::float AS revenue
                FROM daily_product_sales dps
                JOIN products p ON p.stock_code = dps.stock_code
                WHERE p.is_active = TRUE
                  AND dps.sale_date BETWEEN %s AND %s
                  {cat_clause}
                GROUP BY dps.sale_date
                ORDER BY dps.sale_date ASC
                """,
                tuple(base_params),
            )
            daily_rows = cur.fetchall()

            daily_map = {r[0]: (int(r[1]), float(r[2])) for r in daily_rows}
            daily_trend: list[DailyTrendPoint] = []
            cursor_date = start_date
            while cursor_date <= end_date:
                units, rev = daily_map.get(cursor_date, (0, 0.0))
                daily_trend.append(
                    DailyTrendPoint(
                        date=str(cursor_date),
                        label=cursor_date.strftime("%b %d"),
                        revenue=round(rev, 2),
                        units=units,
                    )
                )
                cursor_date += timedelta(days=1)

            total_units = sum(d.units for d in daily_trend)
            total_revenue = round(sum(d.revenue for d in daily_trend), 2)

            # 2. Category Revenue Donut (all active categories within the timeframe)
            cur.execute(
                """
                SELECT COALESCE(p.category, 'General') AS cat,
                       COALESCE(SUM(dps.units_sold), 0)::int AS units,
                       COALESCE(SUM(dps.units_sold * p.unit_price), 0)::float AS revenue
                FROM daily_product_sales dps
                JOIN products p ON p.stock_code = dps.stock_code
                WHERE p.is_active = TRUE
                  AND dps.sale_date BETWEEN %s AND %s
                GROUP BY COALESCE(p.category, 'General')
                ORDER BY revenue DESC
                """,
                (start_date, end_date),
            )
            cat_rows = cur.fetchall()
            store_total_revenue = round(sum(float(r[2]) for r in cat_rows), 2)
            denom = store_total_revenue if store_total_revenue > 0 else 1.0
            category_revenue = [
                CategoryRevenueItem(
                    category=r[0],
                    units=int(r[1]),
                    revenue=round(float(r[2]), 2),
                    share_pct=round((float(r[2]) / denom) * 100.0, 1),
                )
                for r in cat_rows
            ]

            # 3. Top High-Revenue Items (up to 10 for chart + table)
            cur.execute(
                f"""
                SELECT p.stock_code,
                       p.product_name,
                       p.category,
                       COALESCE(SUM(dps.units_sold), 0)::int AS units_sold,
                       COALESCE(SUM(dps.units_sold * p.unit_price), 0)::float AS revenue
                FROM daily_product_sales dps
                JOIN products p ON p.stock_code = dps.stock_code
                WHERE p.is_active = TRUE
                  AND dps.sale_date BETWEEN %s AND %s
                  {cat_clause}
                GROUP BY p.stock_code, p.product_name, p.category
                ORDER BY revenue DESC, units_sold DESC
                LIMIT 10
                """,
                tuple(base_params),
            )
            top_items = [
                TopRevenueItem(
                    stock_code=r[0],
                    product_name=r[1],
                    category=r[2],
                    units_sold=int(r[3]),
                    revenue=round(float(r[4]), 2),
                )
                for r in cur.fetchall()
            ]

            # 4. Peak Sales by Day of Week (Mon=1 .. Sun=7)
            cur.execute(
                f"""
                SELECT EXTRACT(ISODOW FROM dps.sale_date)::int AS isodow,
                       COALESCE(SUM(dps.units_sold), 0)::int AS units,
                       COALESCE(SUM(dps.units_sold * p.unit_price), 0)::float AS revenue
                FROM daily_product_sales dps
                JOIN products p ON p.stock_code = dps.stock_code
                WHERE p.is_active = TRUE
                  AND dps.sale_date BETWEEN %s AND %s
                  {cat_clause}
                GROUP BY isodow
                ORDER BY isodow ASC
                """,
                tuple(base_params),
            )
            dow_map = {int(r[0]): (int(r[1]), float(r[2])) for r in cur.fetchall()}
            day_names = {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri", 6: "Sat", 7: "Sun"}
            day_of_week = [
                WeekdaySalesItem(
                    day=day_names[d],
                    units=dow_map.get(d, (0, 0.0))[0],
                    revenue=round(dow_map.get(d, (0, 0.0))[1], 2),
                )
                for d in range(1, 8)
            ]

            # 5. Live Inventory Health Breakdown (respects category filter)
            inv_cat_clause = "AND LOWER(category) = LOWER(%s)" if cat_filter else ""
            inv_params = ([cat_filter] if cat_filter else [])
            cur.execute(
                f"""
                SELECT
                    COUNT(*) FILTER (WHERE (current_stock - reserved_stock) > safety_stock + minimum_stock)::int AS healthy,
                    COUNT(*) FILTER (WHERE (current_stock - reserved_stock) > minimum_stock
                                     AND (current_stock - reserved_stock) <= safety_stock + minimum_stock)::int AS low_stock,
                    COUNT(*) FILTER (WHERE (current_stock - reserved_stock) <= minimum_stock)::int AS critical
                FROM products
                WHERE is_active = TRUE
                  {inv_cat_clause}
                """,
                tuple(inv_params),
            )
            inv_row = cur.fetchone()
            inventory_health = InventoryHealthBreakdown(
                healthy_count=int(inv_row[0]),
                low_stock_count=int(inv_row[1]),
                critical_count=int(inv_row[2]),
            )

    return ReportsAnalyticsResponse(
        timeframe=timeframe,
        category=category,
        start_date=str(start_date),
        end_date=str(end_date),
        total_revenue=total_revenue,
        total_units=total_units,
        store_total_revenue=store_total_revenue,
        daily_trend=daily_trend,
        category_revenue=category_revenue,
        top_items=top_items,
        day_of_week=day_of_week,
        inventory_health=inventory_health,
    )

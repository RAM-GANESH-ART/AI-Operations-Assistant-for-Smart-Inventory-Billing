"""
Dashboard Summary Router
Provides store-level metrics and alerts for the management dashboard.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from connection import get_connection

router = APIRouter()


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------
class DashboardSummary(BaseModel):
    total_products: int
    active_products: int
    out_of_stock_count: int
    critical_stock_count: int
    low_stock_count: int
    healthy_stock_count: int
    total_inventory_units: int
    total_inventory_value: float
    total_invoices: int
    total_revenue: float
    today_invoices: int = 0
    today_revenue: float = 0.0
    daily_sales_records: int
    model_loaded: bool


class TopAlert(BaseModel):
    stock_code: str
    product_name: str
    available_stock: int
    minimum_stock: int
    safety_stock: int
    alert_level: str


class CategoryCount(BaseModel):
    category: str
    count: int


class TopValueProduct(BaseModel):
    stock_code: str
    product_name: str
    stock_value: float


class DashboardResponse(BaseModel):
    summary: DashboardSummary
    top_alerts: list[TopAlert]
    category_breakdown: list[CategoryCount] = []
    top_value_products: list[TopValueProduct] = []


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get("/dashboard/summary", response_model=DashboardResponse)
def get_dashboard_summary():
    """
    Returns store-level metrics:
    - Total products, active products, stock health distribution
    - Total inventory units and valuation
    - Total invoices and revenue
    - Top low-stock / out-of-stock alerts
    """
    from main import ml_model

    with get_connection() as conn:
        with conn.cursor() as cur:
            # Product counts (present active store catalog)
            cur.execute("SELECT COUNT(*) FROM products WHERE is_active = TRUE;")
            total_products = cur.fetchone()[0]
            active_products = total_products

            # Stock health distribution
            cur.execute("""
                SELECT
                    COUNT(*) FILTER (WHERE (current_stock - reserved_stock) <= 0) AS out_of_stock,
                    COUNT(*) FILTER (WHERE (current_stock - reserved_stock) > 0
                                     AND (current_stock - reserved_stock) <= minimum_stock) AS critical,
                    COUNT(*) FILTER (WHERE (current_stock - reserved_stock) > minimum_stock
                                     AND (current_stock - reserved_stock) <= safety_stock + minimum_stock) AS low_stock,
                    COUNT(*) FILTER (WHERE (current_stock - reserved_stock) > safety_stock + minimum_stock) AS healthy
                FROM products
                WHERE is_active = TRUE;
            """)
            health = cur.fetchone()
            out_of_stock = health[0]
            critical = health[1]
            low_stock = health[2]
            healthy = health[3]

            # Inventory totals
            cur.execute("""
                SELECT
                    COALESCE(SUM(current_stock), 0) AS total_units,
                    COALESCE(SUM(current_stock * unit_price), 0) AS total_value
                FROM products WHERE is_active = TRUE;
            """)
            inv = cur.fetchone()
            total_units = inv[0]
            total_value = float(inv[1])

            # Invoice and revenue totals (all-time + today's live sales)
            cur.execute("""
                SELECT
                    COUNT(*)::int,
                    COALESCE(SUM(total_amount), 0),
                    COUNT(*) FILTER (WHERE invoice_date::date = CURRENT_DATE)::int,
                    COALESCE(SUM(total_amount) FILTER (WHERE invoice_date::date = CURRENT_DATE), 0)
                FROM invoices
                WHERE status = 'PAID';
            """)
            billing = cur.fetchone()
            total_invoices = billing[0]
            total_revenue = float(billing[1])
            today_invoices = billing[2]
            today_revenue = float(billing[3])

            # Daily sales records count
            cur.execute("SELECT COUNT(*) FROM daily_product_sales;")
            daily_sales_records = cur.fetchone()[0]

            # Top alerts: products with lowest available stock
            cur.execute("""
                SELECT stock_code, product_name,
                       (current_stock - reserved_stock) AS available_stock,
                       minimum_stock, safety_stock
                FROM products
                WHERE is_active = TRUE
                  AND (current_stock - reserved_stock) <= minimum_stock
                ORDER BY (current_stock - reserved_stock) ASC
                LIMIT 10;
            """)
            alert_rows = cur.fetchall()

            # Real category distribution across categorized retail products
            cur.execute("""
                SELECT category, COUNT(*)::int AS cnt
                FROM products
                WHERE is_active = TRUE AND category IS NOT NULL
                GROUP BY category
                ORDER BY cnt DESC, category ASC;
            """)
            cat_rows = cur.fetchall()

            # Top 5 products by live inventory valuation across real retail products
            cur.execute("""
                SELECT stock_code, product_name,
                       ((current_stock - reserved_stock) * unit_price)::float AS stock_value
                FROM products
                WHERE is_active = TRUE
                  AND stock_code NOT IN ('B', 'BANK CHARGES', 'POST', 'DOT', 'M', 'S', 'D', 'AMAZONFEE', 'CRUK')
                ORDER BY stock_value DESC
                LIMIT 5;
            """)
            top_val_rows = cur.fetchall()

    top_alerts = []
    for a in alert_rows:
        avail = a[2]
        level = "OUT_OF_STOCK" if avail <= 0 else "CRITICAL"
        top_alerts.append(TopAlert(
            stock_code=a[0], product_name=a[1],
            available_stock=avail, minimum_stock=a[3],
            safety_stock=a[4], alert_level=level,
        ))

    category_breakdown = [CategoryCount(category=r[0], count=r[1]) for r in cat_rows]
    top_value_products = [
        TopValueProduct(stock_code=r[0], product_name=r[1], stock_value=round(float(r[2]), 2))
        for r in top_val_rows
    ]

    summary = DashboardSummary(
        total_products=total_products,
        active_products=active_products,
        out_of_stock_count=out_of_stock,
        critical_stock_count=critical,
        low_stock_count=low_stock,
        healthy_stock_count=healthy,
        total_inventory_units=total_units,
        total_inventory_value=total_value,
        total_invoices=total_invoices,
        total_revenue=total_revenue,
        today_invoices=today_invoices,
        today_revenue=today_revenue,
        daily_sales_records=daily_sales_records,
        model_loaded="model" in ml_model,
    )

    return DashboardResponse(
        summary=summary,
        top_alerts=top_alerts,
        category_breakdown=category_breakdown,
        top_value_products=top_value_products,
    )

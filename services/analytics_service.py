"""Pandas-powered analytics and Plotly chart configuration service."""

import calendar
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import plotly.utils
import json

from models import Product, Sale, SaleItem, db
from services.inventory_service import get_inventory_alerts

# Brand palette
PRIMARY = "#166534"
SECONDARY = "#16A34A"
EMERALD_MID = "#22C55E"
EMERALD_LIGHT = "#4ADE80"
MINT = "#86EFAC"
TEAL = "#0F766E"
AMBER = "#D97706"
SLATE = "#64748B"
DANGER = "#DC2626"
BLUE = "#2563EB"
INDIGO = "#4F46E5"

CHART_COLORS = [
    PRIMARY,
    SECONDARY,
    EMERALD_MID,
    "#0D9488",
    "#2563EB",
    "#D97706",
    "#7C3AED",
    "#DB2777",
]


def resolve_date_range(
    period: str = "30d",
    start_str: str | None = None,
    end_str: str | None = None,
) -> tuple[date, date, date, date, str]:
    """Return (start_date, end_date, prev_start, prev_end, normalized_period)."""
    today = date.today()
    period = (period or "30d").lower().strip()

    if period == "today":
        start, end = today, today
    elif period == "7d":
        start, end = today - timedelta(days=6), today
    elif period == "this_month":
        start, end = today.replace(day=1), today
    elif period == "custom" and start_str and end_str:
        try:
            start = date.fromisoformat(start_str)
            end = date.fromisoformat(end_str)
            if start > end:
                start, end = end, start
        except ValueError:
            period = "30d"
            start, end = today - timedelta(days=29), today
    else:
        period = "30d"
        start, end = today - timedelta(days=29), today

    span_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span_days - 1)
    return start, end, prev_start, prev_end, period


def _pct_change(current: float, previous: float) -> float | None:
    if previous == 0:
        return None if current == 0 else 100.0
    return round(((current - previous) / previous) * 100.0, 1)


def _fig_to_dict(fig: go.Figure) -> dict:
    """Serialize Plotly figure to JSON-safe Python dict."""
    return json.loads(json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder))


def _base_layout(title: str = "", height: int = 310) -> dict:
    return {
        "title": {"text": title, "font": {"size": 14, "color": "#1E293B", "family": "Inter, system-ui, sans-serif"}} if title else None,
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "height": height,
        "margin": {"l": 44, "r": 20, "t": 20, "b": 40},
        "font": {"family": "Inter, system-ui, sans-serif", "size": 12, "color": "#475569"},
        "hoverlabel": {
            "bgcolor": "#1E293B",
            "font": {"color": "#FFFFFF", "size": 12, "family": "Inter, system-ui, sans-serif"},
            "bordercolor": "#1E293B",
        },
        "xaxis": {
            "showgrid": False,
            "linecolor": "#E2E8F0",
            "tickfont": {"color": "#64748B", "size": 11},
        },
        "yaxis": {
            "gridcolor": "#F1F5F9",
            "zerolinecolor": "#E2E8F0",
            "tickfont": {"color": "#64748B", "size": 11},
        },
    }


def _empty_chart(message: str = "No sales data for selected period", height: int = 300) -> dict:
    fig = go.Figure()
    layout = _base_layout(height=height)
    layout["xaxis"] = {"visible": False}
    layout["yaxis"] = {"visible": False}
    layout["annotations"] = [
        {
            "text": message,
            "xref": "paper",
            "yref": "paper",
            "x": 0.5,
            "y": 0.5,
            "showarrow": False,
            "font": {"size": 13, "color": "#94A3B8"},
        }
    ]
    fig.update_layout(**layout)
    return _fig_to_dict(fig)


def load_sales_dataframe(start_date: date | None = None, end_date: date | None = None) -> pd.DataFrame:
    """Load sales headers into a Pandas DataFrame."""
    query = db.session.query(
        Sale.sale_id,
        Sale.invoice_number,
        Sale.sale_date,
        Sale.sale_time,
        Sale.user_id,
        Sale.subtotal,
        Sale.discount,
        Sale.total_amount,
    )
    if start_date:
        query = query.filter(Sale.sale_date >= start_date)
    if end_date:
        query = query.filter(Sale.sale_date <= end_date)
    rows = query.all()
    if not rows:
        return pd.DataFrame(
            columns=["sale_id", "invoice_number", "sale_date", "sale_time", "user_id", "subtotal", "discount", "total_amount"]
        )
    df = pd.DataFrame(rows, columns=["sale_id", "invoice_number", "sale_date", "sale_time", "user_id", "subtotal", "discount", "total_amount"])
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df["subtotal"] = df["subtotal"].astype(float)
    df["discount"] = df["discount"].astype(float)
    df["total_amount"] = df["total_amount"].astype(float)
    return df


def load_sale_items_dataframe(start_date: date | None = None, end_date: date | None = None) -> pd.DataFrame:
    """Load joined sale items + product + sale date into a Pandas DataFrame."""
    query = (
        db.session.query(
            SaleItem.sale_item_id,
            SaleItem.sale_id,
            Sale.sale_date,
            SaleItem.product_id,
            Product.name.label("product_name"),
            Product.category,
            SaleItem.quantity,
            SaleItem.price,
            SaleItem.item_total,
        )
        .join(Sale, Sale.sale_id == SaleItem.sale_id)
        .join(Product, Product.product_id == SaleItem.product_id)
    )
    if start_date:
        query = query.filter(Sale.sale_date >= start_date)
    if end_date:
        query = query.filter(Sale.sale_date <= end_date)
    rows = query.all()
    cols = ["sale_item_id", "sale_id", "sale_date", "product_id", "product_name", "category", "quantity", "price", "item_total"]
    if not rows:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(rows, columns=cols)
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df["quantity"] = df["quantity"].astype(int)
    df["price"] = df["price"].astype(float)
    df["item_total"] = df["item_total"].astype(float)
    return df


def _build_daily_revenue_chart(sales_df: pd.DataFrame, start_date: date, end_date: date, metric: str = "revenue") -> dict:
    if sales_df.empty:
        return _empty_chart("No daily sales recorded in this period", height=300)

    daily = sales_df.groupby(sales_df["sale_date"].dt.date).agg(
        revenue=("total_amount", "sum"),
        bills=("sale_id", "count"),
    )
    full_range = pd.date_range(start_date, end_date, freq="D").date
    daily = daily.reindex(full_range, fill_value=0)
    labels = [d.strftime("%d %b") for d in full_range]

    y_vals = daily["revenue"].round(2).tolist() if metric == "revenue" else daily["bills"].tolist()
    y_prefix = "₹" if metric == "revenue" else ""
    hover_label = "Revenue: ₹%{y:,.2f}" if metric == "revenue" else "Bills: %{y}"

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=labels,
            y=y_vals,
            mode="lines+markers" if len(full_range) <= 35 else "lines",
            line={"color": SECONDARY, "width": 2.6, "shape": "spline", "smoothing": 0.6},
            marker={"size": 5, "color": PRIMARY, "line": {"color": "#FFFFFF", "width": 1.2}},
            fill="tozeroy",
            fillcolor="rgba(22, 163, 74, 0.10)",
            hovertemplate="%{x}<br>" + hover_label + "<extra></extra>",
            name="Daily Revenue" if metric == "revenue" else "Daily Bills",
        )
    )
    layout = _base_layout(height=300)
    layout["yaxis"]["tickprefix"] = y_prefix
    if len(full_range) > 14:
        layout["xaxis"]["nticks"] = 10
    fig.update_layout(**layout)
    return _fig_to_dict(fig)


def _build_monthly_revenue_chart(all_sales_df: pd.DataFrame, metric: str = "revenue", items_df: pd.DataFrame | None = None) -> dict:
    if all_sales_df.empty:
        return _empty_chart("No monthly sales data yet", height=300)

    df = all_sales_df.copy()
    df["month_key"] = df["sale_date"].dt.to_period("M")

    if metric == "quantity" and items_df is not None and not items_df.empty:
        idf = items_df.copy()
        idf["month_key"] = idf["sale_date"].dt.to_period("M")
        monthly = idf.groupby("month_key").agg(value=("quantity", "sum")).sort_index()
        y_prefix = ""
        hover = "%{x}<br>Units Sold: %{y:,}<extra></extra>"
        label = "Units Sold"
    else:
        monthly = df.groupby("month_key").agg(value=("total_amount", "sum")).sort_index()
        y_prefix = "₹"
        hover = "%{x}<br>Revenue: ₹%{y:,.2f}<extra></extra>"
        label = "Revenue"

    monthly = monthly.tail(12)
    labels = [f"{calendar.month_abbr[p.month]} {p.year}" for p in monthly.index]
    values = [round(float(v), 2) for v in monthly["value"].tolist()]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=labels,
            y=values,
            marker={
                "color": [PRIMARY if i == len(values) - 1 else SECONDARY for i in range(len(values))],
                "line": {"width": 0},
            },
            hovertemplate=hover,
            name=label,
        )
    )
    layout = _base_layout(height=300)
    layout["yaxis"]["tickprefix"] = y_prefix
    layout["bargap"] = 0.35
    fig.update_layout(**layout)
    return _fig_to_dict(fig)


def _build_category_donut_chart(items_df: pd.DataFrame, metric: str = "revenue") -> dict:
    if items_df.empty:
        return _empty_chart("No category sales data in this period", height=300)

    col = "item_total" if metric == "revenue" else "quantity"
    cat = items_df.groupby("category")[col].sum().sort_values(ascending=False)
    hover = "%{label}<br>₹%{value:,.2f} (%{percent})<extra></extra>" if metric == "revenue" else "%{label}<br>%{value:,} units (%{percent})<extra></extra>"

    fig = go.Figure(
        data=[
            go.Pie(
                labels=cat.index.tolist(),
                values=[round(float(v), 2) for v in cat.values.tolist()],
                hole=0.60,
                marker={"colors": CHART_COLORS[: len(cat)], "line": {"color": "#FFFFFF", "width": 2}},
                textinfo="percent",
                textposition="inside",
                textfont={"color": "#FFFFFF", "size": 11},
                hovertemplate=hover,
            )
        ]
    )
    layout = _base_layout(height=300)
    layout["margin"] = {"l": 10, "r": 10, "t": 15, "b": 15}
    layout["showlegend"] = True
    layout["legend"] = {"orientation": "v", "x": 1.0, "y": 0.5, "font": {"size": 11}}
    fig.update_layout(**layout)
    return _fig_to_dict(fig)


def _build_top_products_chart(items_df: pd.DataFrame, metric: str = "revenue", limit: int = 10) -> dict:
    if items_df.empty:
        return _empty_chart("No product sales in this period", height=330)

    col = "item_total" if metric == "revenue" else "quantity"
    top = (
        items_df.groupby("product_name")[col]
        .sum()
        .sort_values(ascending=False)
        .head(limit)
        .sort_values(ascending=True)
    )
    labels = [name if len(name) <= 24 else name[:22] + "…" for name in top.index.tolist()]
    values = [round(float(v), 2) for v in top.values.tolist()]
    hover = "%{y}<br>Revenue: ₹%{x:,.2f}<extra></extra>" if metric == "revenue" else "%{y}<br>Units Sold: %{x:,}<extra></extra>"

    fig = go.Figure(
        data=[
            go.Bar(
                x=values,
                y=labels,
                orientation="h",
                marker={"color": PRIMARY, "opacity": 0.88},
                hovertemplate=hover,
            )
        ]
    )
    layout = _base_layout(height=330)
    layout["margin"] = {"l": 145, "r": 24, "t": 12, "b": 34}
    layout["xaxis"]["showgrid"] = True
    layout["xaxis"]["gridcolor"] = "#F1F5F9"
    layout["xaxis"]["tickprefix"] = "₹" if metric == "revenue" else ""
    layout["yaxis"]["showgrid"] = False
    fig.update_layout(**layout)
    return _fig_to_dict(fig)


def _build_inventory_overview_chart() -> dict:
    products = Product.query.all()
    if not products:
        return _empty_chart("No products in inventory", height=300)

    rows = []
    for p in products:
        rows.append(
            {
                "category": p.category,
                "status": p.stock_status,
                "stock_qty": p.stock_qty,
            }
        )
    df = pd.DataFrame(rows)
    pivot = df.pivot_table(index="category", columns="status", values="stock_qty", aggfunc="count", fill_value=0)
    categories = pivot.index.tolist()

    fig = go.Figure()
    status_palette = [
        ("In Stock", SECONDARY),
        ("Low Stock", AMBER),
        ("Out of Stock", DANGER),
    ]
    for status, color in status_palette:
        vals = pivot[status].tolist() if status in pivot.columns else [0] * len(categories)
        fig.add_trace(
            go.Bar(
                name=status,
                x=categories,
                y=vals,
                marker={"color": color},
                hovertemplate=f"%{{x}}<br>{status}: %{{y}} products<extra></extra>",
            )
        )
    layout = _base_layout(height=300)
    layout["barmode"] = "stack"
    layout["bargap"] = 0.32
    layout["legend"] = {"orientation": "h", "y": 1.13, "x": 0.5, "xanchor": "center", "font": {"size": 11}}
    layout["yaxis"]["title"] = {"text": "Products", "font": {"size": 11, "color": "#64748B"}}
    fig.update_layout(**layout)
    return _fig_to_dict(fig)


def get_dashboard_data(period: str = "30d", start_str: str | None = None, end_str: str | None = None) -> dict:
    """Compute complete admin dashboard KPIs, charts, alerts, and tables from SQLite."""
    start_date, end_date, prev_start, prev_end, active_period = resolve_date_range(period, start_str, end_str)

    sales_df = load_sales_dataframe(start_date, end_date)
    prev_sales_df = load_sales_dataframe(prev_start, prev_end)
    all_sales_df = load_sales_dataframe()
    items_df = load_sale_items_dataframe(start_date, end_date)
    inventory = get_inventory_alerts()

    total_revenue = round(float(sales_df["total_amount"].sum()), 2) if not sales_df.empty else 0.0
    prev_revenue = round(float(prev_sales_df["total_amount"].sum()), 2) if not prev_sales_df.empty else 0.0

    total_sales = int(len(sales_df))
    prev_total_sales = int(len(prev_sales_df))

    avg_bill = round(total_revenue / total_sales, 2) if total_sales > 0 else 0.0
    prev_avg_bill = round(prev_revenue / prev_total_sales, 2) if prev_total_sales > 0 else 0.0

    # Top-selling products table
    top_products_rows = []
    if not items_df.empty:
        grouped = (
            items_df.groupby(["product_id", "product_name", "category"])
            .agg(units_sold=("quantity", "sum"), revenue=("item_total", "sum"))
            .reset_index()
            .sort_values("revenue", ascending=False)
            .head(8)
        )
        for _, row in grouped.iterrows():
            top_products_rows.append(
                {
                    "product_id": int(row["product_id"]),
                    "name": row["product_name"],
                    "category": row["category"],
                    "units_sold": int(row["units_sold"]),
                    "revenue": round(float(row["revenue"]), 2),
                }
            )

    recent_sales = Sale.query.order_by(Sale.sale_date.desc(), Sale.sale_time.desc(), Sale.sale_id.desc()).limit(8).all()

    return {
        "period": active_period,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "kpis": {
            "total_revenue": total_revenue,
            "revenue_change": _pct_change(total_revenue, prev_revenue),
            "total_sales": total_sales,
            "sales_change": _pct_change(total_sales, prev_total_sales),
            "total_products": inventory["summary"]["total_products"],
            "avg_bill_value": avg_bill,
            "avg_bill_change": _pct_change(avg_bill, prev_avg_bill),
            "low_stock_count": inventory["summary"]["low_stock_count"],
            "out_of_stock_count": inventory["summary"]["out_of_stock_count"],
            "near_expiry_count": inventory["summary"]["near_expiry_count"],
            "expired_count": inventory["summary"]["expired_count"],
        },
        "charts": {
            "daily_revenue": _build_daily_revenue_chart(sales_df, start_date, end_date, "revenue"),
            "monthly_revenue": _build_monthly_revenue_chart(all_sales_df, "revenue"),
            "category_share": _build_category_donut_chart(items_df, "revenue"),
            "top_products": _build_top_products_chart(items_df, "revenue", limit=10),
            "inventory_overview": _build_inventory_overview_chart(),
        },
        "recent_transactions": [s.to_dict() for s in recent_sales],
        "low_stock_alerts": inventory["low_stock"][:6],
        "near_expiry_alerts": (inventory["expired"] + inventory["near_expiry"])[:6],
        "top_products": top_products_rows,
    }


def get_reports_data(
    period: str = "30d",
    start_str: str | None = None,
    end_str: str | None = None,
    view_mode: str = "revenue",
) -> dict:
    """Compute all 10 analytical reports using Pandas for the selected period."""
    view_mode = "quantity" if view_mode == "quantity" else "revenue"
    start_date, end_date, _, _, active_period = resolve_date_range(period, start_str, end_str)

    sales_df = load_sales_dataframe(start_date, end_date)
    all_sales_df = load_sales_dataframe()
    items_df = load_sale_items_dataframe(start_date, end_date)
    all_items_df = load_sale_items_dataframe()
    inventory = get_inventory_alerts()

    total_revenue = round(float(sales_df["total_amount"].sum()), 2) if not sales_df.empty else 0.0
    total_discount = round(float(sales_df["discount"].sum()), 2) if not sales_df.empty else 0.0
    total_bills = int(len(sales_df))
    total_units = int(items_df["quantity"].sum()) if not items_df.empty else 0
    avg_bill_value = round(total_revenue / total_bills, 2) if total_bills > 0 else 0.0

    # Daily Sales Report
    daily_report = []
    if not sales_df.empty:
        d_sales = sales_df.groupby(sales_df["sale_date"].dt.date).agg(
            bills=("sale_id", "count"),
            subtotal=("subtotal", "sum"),
            discount=("discount", "sum"),
            revenue=("total_amount", "sum"),
        )
        d_units = (
            items_df.groupby(items_df["sale_date"].dt.date)["quantity"].sum()
            if not items_df.empty
            else pd.Series(dtype=int)
        )
        d_sales["units"] = d_units.reindex(d_sales.index, fill_value=0)
        d_sales = d_sales.sort_index(ascending=False)
        for d, row in d_sales.iterrows():
            bills = int(row["bills"])
            rev = round(float(row["revenue"]), 2)
            daily_report.append(
                {
                    "date": d.isoformat(),
                    "bills": bills,
                    "units": int(row["units"]),
                    "subtotal": round(float(row["subtotal"]), 2),
                    "discount": round(float(row["discount"]), 2),
                    "revenue": rev,
                    "avg_bill": round(rev / bills, 2) if bills else 0.0,
                }
            )

    # Monthly Sales Report (all available history for trend context)
    monthly_report = []
    if not all_sales_df.empty:
        ms = all_sales_df.copy()
        ms["month_key"] = ms["sale_date"].dt.to_period("M")
        m_agg = ms.groupby("month_key").agg(
            bills=("sale_id", "count"),
            discount=("discount", "sum"),
            revenue=("total_amount", "sum"),
        )
        if not all_items_df.empty:
            mi = all_items_df.copy()
            mi["month_key"] = mi["sale_date"].dt.to_period("M")
            m_units = mi.groupby("month_key")["quantity"].sum()
            m_agg["units"] = m_units.reindex(m_agg.index, fill_value=0)
        else:
            m_agg["units"] = 0
        m_agg = m_agg.sort_index(ascending=False)
        for period_key, row in m_agg.iterrows():
            bills = int(row["bills"])
            rev = round(float(row["revenue"]), 2)
            monthly_report.append(
                {
                    "month": f"{calendar.month_name[period_key.month]} {period_key.year}",
                    "month_key": str(period_key),
                    "bills": bills,
                    "units": int(row["units"]),
                    "discount": round(float(row["discount"]), 2),
                    "revenue": rev,
                    "avg_bill": round(rev / bills, 2) if bills else 0.0,
                }
            )

    # Category-wise Sales Share
    category_report = []
    top_category_name = "-"
    top_category_share = 0.0
    if not items_df.empty:
        cat_agg = (
            items_df.groupby("category")
            .agg(units=("quantity", "sum"), revenue=("item_total", "sum"), lines=("sale_item_id", "count"))
            .reset_index()
        )
        sort_col = "revenue" if view_mode == "revenue" else "units"
        cat_agg = cat_agg.sort_values(sort_col, ascending=False)
        gross_item_rev = float(cat_agg["revenue"].sum())
        gross_units = int(cat_agg["units"].sum())
        for idx, row in cat_agg.iterrows():
            rev = round(float(row["revenue"]), 2)
            units = int(row["units"])
            rev_share = round((rev / gross_item_rev) * 100.0, 2) if gross_item_rev > 0 else 0.0
            qty_share = round((units / gross_units) * 100.0, 2) if gross_units > 0 else 0.0
            category_report.append(
                {
                    "category": row["category"],
                    "units": units,
                    "revenue": rev,
                    "revenue_share": rev_share,
                    "quantity_share": qty_share,
                }
            )
        if category_report:
            top_by_rev = max(category_report, key=lambda c: c["revenue"])
            top_category_name = top_by_rev["category"]
            top_category_share = top_by_rev["revenue_share"]

    # Top 10 Selling Products
    top_products = []
    if not items_df.empty:
        tp = (
            items_df.groupby(["product_id", "product_name", "category"])
            .agg(units=("quantity", "sum"), revenue=("item_total", "sum"))
            .reset_index()
        )
        sort_col = "revenue" if view_mode == "revenue" else "units"
        tp = tp.sort_values(sort_col, ascending=False).head(10)
        for _, row in tp.iterrows():
            top_products.append(
                {
                    "product_id": int(row["product_id"]),
                    "name": row["product_name"],
                    "category": row["category"],
                    "units": int(row["units"]),
                    "revenue": round(float(row["revenue"]), 2),
                }
            )

    # Stock Turnover Analysis (Documented Retail Proxy Method)
    # Formula (Value basis): Turnover = Period Sales Revenue / Current Inventory Value at Retail Price
    # Formula (Unit basis):  Category Turnover = Period Units Sold / Current Units in Stock
    # Assumption: Purchase cost (COGS) and historical daily stock snapshots are not stored in the
    # schema, so current stock at retail price serves as a consistent, transparent proxy denominator.
    current_inventory_value = inventory["summary"]["total_stock_value"]
    current_inventory_units = inventory["summary"]["total_units_in_stock"]
    period_days = max((end_date - start_date).days + 1, 1)

    value_turnover = round(total_revenue / current_inventory_value, 2) if current_inventory_value > 0 else 0.0
    annualized_turnover = round(value_turnover * (365.0 / period_days), 2)
    unit_turnover = round(total_units / current_inventory_units, 2) if current_inventory_units > 0 else 0.0

    # Category-level turnover breakdown
    all_prods = Product.query.all()
    stock_by_cat: dict[str, dict] = {}
    for p in all_prods:
        bucket = stock_by_cat.setdefault(p.category, {"stock_units": 0, "stock_value": 0.0})
        bucket["stock_units"] += p.stock_qty
        bucket["stock_value"] += float(p.stock_value)

    sales_by_cat = {c["category"]: c for c in category_report}
    turnover_by_category = []
    for cat_name in sorted(stock_by_cat.keys()):
        st = stock_by_cat[cat_name]
        sc = sales_by_cat.get(cat_name, {"units": 0, "revenue": 0.0})
        ratio = round(sc["revenue"] / st["stock_value"], 2) if st["stock_value"] > 0 else 0.0
        unit_ratio = round(sc["units"] / st["stock_units"], 2) if st["stock_units"] > 0 else 0.0
        days_of_supply = round((period_days / ratio), 1) if ratio > 0 else None
        turnover_by_category.append(
            {
                "category": cat_name,
                "sold_units": sc["units"],
                "sales_revenue": sc["revenue"],
                "current_units": st["stock_units"],
                "stock_value": round(st["stock_value"], 2),
                "turnover_ratio": ratio,
                "unit_turnover": unit_ratio,
                "days_of_supply": days_of_supply,
            }
        )
    turnover_by_category.sort(key=lambda x: x["turnover_ratio"], reverse=True)

    return {
        "period": active_period,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "period_days": period_days,
        "view_mode": view_mode,
        "kpis": {
            "total_revenue": total_revenue,
            "total_discount": total_discount,
            "total_bills": total_bills,
            "total_units": total_units,
            "avg_bill_value": avg_bill_value,
            "top_category_name": top_category_name,
            "top_category_share": top_category_share,
            "low_stock_count": inventory["summary"]["low_stock_count"],
            "stock_turnover": value_turnover,
            "annualized_turnover": annualized_turnover,
            "unit_turnover": unit_turnover,
            "current_inventory_value": current_inventory_value,
        },
        "charts": {
            "daily_sales": _build_daily_revenue_chart(sales_df, start_date, end_date, view_mode),
            "monthly_sales": _build_monthly_revenue_chart(all_sales_df, view_mode, all_items_df),
            "category_share": _build_category_donut_chart(items_df, view_mode),
            "top_products": _build_top_products_chart(items_df, view_mode, limit=10),
        },
        "daily_report": daily_report,
        "monthly_report": monthly_report,
        "category_report": category_report,
        "top_products": top_products,
        "slow_moving": inventory["slow_moving"],
        "low_stock": inventory["low_stock"],
        "expiry_report": inventory["expired"] + inventory["near_expiry"],
        "turnover_by_category": turnover_by_category,
    }

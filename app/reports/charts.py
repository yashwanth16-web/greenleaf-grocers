"""Plotly chart builders returning responsive HTML divs for Jinja templates."""

import plotly.graph_objects as go

GREEN_PRIMARY = "#1B5E20"
GREEN_ACCENT = "#43A047"
GREEN_PALETTE = [
    "#1B5E20",
    "#2E7D32",
    "#43A047",
    "#66BB6A",
    "#81C784",
    "#F59E0B",
    "#0284C7",
    "#7C3AED",
]

PLOT_CONFIG = {"responsive": True, "displayModeBar": False}


def _empty_chart_html(message: str = "No sales data for the selected period.") -> str:
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font={"size": 14, "color": "#64748B"},
    )
    fig.update_layout(
        height=300,
        margin={"l": 20, "r": 20, "t": 20, "b": 20},
        xaxis={"visible": False},
        yaxis={"visible": False},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig.to_html(full_html=False, include_plotlyjs=False, config=PLOT_CONFIG)


def build_daily_sales_chart(daily_sales: list[dict], metric: str = "revenue") -> str:
    """Line/bar chart of daily revenue (or units sold) with bill counts in hover tooltip."""
    if not daily_sales:
        return _empty_chart_html()

    dates = [row["date"] for row in daily_sales]
    if metric == "quantity":
        y_vals = [row["units_sold"] for row in daily_sales]
        y_title = "Units Sold"
        hover = "<b>%{x}</b><br>Units Sold: %{y}<br>Bills: %{customdata}<extra></extra>"
        color = "#0284C7"
    else:
        y_vals = [row["revenue_float"] for row in daily_sales]
        y_title = "Revenue (₹)"
        hover = "<b>%{x}</b><br>Revenue: ₹%{y:,.2f}<br>Bills: %{customdata}<extra></extra>"
        color = GREEN_PRIMARY

    fig = go.Figure(
        go.Scatter(
            x=dates,
            y=y_vals,
            mode="lines+markers",
            line={"color": color, "width": 2.5},
            marker={"size": 6, "color": color},
            fill="tozeroy",
            fillcolor="rgba(46, 125, 50, 0.12)" if metric == "revenue" else "rgba(2, 132, 199, 0.12)",
            customdata=[row["bill_count"] for row in daily_sales],
            hovertemplate=hover,
        )
    )
    fig.update_layout(
        height=320,
        margin={"l": 50, "r": 20, "t": 18, "b": 40},
        yaxis_title=y_title,
        xaxis_title="Date",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis={"gridcolor": "#E2E8F0"},
        yaxis={"gridcolor": "#E2E8F0", "rangemode": "tozero"},
    )
    return fig.to_html(full_html=False, include_plotlyjs=False, config=PLOT_CONFIG)


def build_monthly_sales_chart(monthly_sales: list[dict], metric: str = "revenue") -> str:
    """Bar chart showing monthly sales trend."""
    if not monthly_sales:
        return _empty_chart_html()

    months = [row["month"] for row in monthly_sales]
    if metric == "quantity":
        y_vals = [row["units_sold"] for row in monthly_sales]
        y_title = "Units Sold"
        hover = "<b>%{x}</b><br>Units: %{y}<br>Bills: %{customdata}<extra></extra>"
        color = "#0284C7"
    else:
        y_vals = [row["revenue_float"] for row in monthly_sales]
        y_title = "Revenue (₹)"
        hover = "<b>%{x}</b><br>Revenue: ₹%{y:,.2f}<br>Bills: %{customdata}<extra></extra>"
        color = GREEN_ACCENT

    fig = go.Figure(
        go.Bar(
            x=months,
            y=y_vals,
            marker_color=color,
            customdata=[row["bill_count"] for row in monthly_sales],
            hovertemplate=hover,
        )
    )
    fig.update_layout(
        height=320,
        margin={"l": 55, "r": 20, "t": 18, "b": 40},
        yaxis_title=y_title,
        xaxis_title="Month",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        yaxis={"gridcolor": "#E2E8F0", "rangemode": "tozero"},
    )
    return fig.to_html(full_html=False, include_plotlyjs=False, config=PLOT_CONFIG)


def build_top_products_chart(top_products: list[dict], metric: str = "revenue") -> str:
    """Horizontal bar chart of top 10 products."""
    if not top_products:
        return _empty_chart_html()

    ordered = list(reversed(top_products))
    names = [row["name"] for row in ordered]
    if metric == "quantity":
        vals = [row["units_sold"] for row in ordered]
        x_title = "Units Sold"
        hover = "<b>%{y}</b><br>Units Sold: %{x}<extra></extra>"
        color = "#0284C7"
    else:
        vals = [row["revenue_float"] for row in ordered]
        x_title = "Gross Item Revenue (₹)"
        hover = "<b>%{y}</b><br>Revenue: ₹%{x:,.2f}<extra></extra>"
        color = GREEN_PRIMARY

    fig = go.Figure(
        go.Bar(
            x=vals,
            y=names,
            orientation="h",
            marker_color=color,
            hovertemplate=hover,
        )
    )
    fig.update_layout(
        height=350,
        margin={"l": 165, "r": 24, "t": 18, "b": 40},
        xaxis_title=x_title,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis={"gridcolor": "#E2E8F0", "rangemode": "tozero"},
    )
    return fig.to_html(full_html=False, include_plotlyjs=False, config=PLOT_CONFIG)


def build_category_share_chart(category_share: list[dict], metric: str = "revenue") -> str:
    """Donut chart showing category-wise sales share."""
    if not category_share:
        return _empty_chart_html()

    labels = [row["category"] for row in category_share]
    if metric == "quantity":
        values = [row["units_sold"] for row in category_share]
        hover = "<b>%{label}</b><br>Units: %{value}<br>Share: %{percent}<extra></extra>"
    else:
        values = [row["revenue_float"] for row in category_share]
        hover = "<b>%{label}</b><br>Revenue: ₹%{value:,.2f}<br>Share: %{percent}<extra></extra>"

    fig = go.Figure(
        go.Pie(
            labels=labels,
            values=values,
            hole=0.48,
            marker={"colors": GREEN_PALETTE[: len(labels)]},
            hovertemplate=hover,
            textinfo="label+percent",
        )
    )
    fig.update_layout(
        height=350,
        margin={"l": 15, "r": 15, "t": 18, "b": 15},
        showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig.to_html(full_html=False, include_plotlyjs=False, config=PLOT_CONFIG)

import numpy as np
import plotly.graph_objects as go
from datetime import datetime
from typing import Optional

from quotes.models import Portfolio, FinancialData, Order, FinancialObject
from quotes.utils.chart_creation import timeframe_to_limit_date

def performance_overview(id_portfolio):
    """
    Create the performance overview table showing portfolio positions.
    """
    ptf = Portfolio.objects.get(id=id_portfolio)
    latest_date = FinancialData.get_price_most_recent_date()
    ytd_start = timeframe_to_limit_date("ytd")

    df = ptf.inventory_df()
    df["Amount_Paid"] = df["PRU"] * df["Number"]

    prices_map = dict(
        FinancialData.objects
        .filter(id_object__in=df["Id"].tolist(), 
                field="NAV", 
                origin="Yahoo Finance", 
                date=latest_date)
        .values_list("id_object_id", "value")
    )
    prices = [prices_map.get(id) for id in df["Id"].tolist()]
    
    df["Current_Value"] = np.multiply(df["Number"], np.array(prices))
    df.sort_values(by="Current_Value", ascending=False, inplace=True)

    df["Pnl"] = df["Current_Value"] - df["Amount_Paid"]
    df["Weight"] = df["Current_Value"] / df["Current_Value"].sum()
    df["Weight"] = df["Weight"].map('{:,.1%}'.format)

    fin_objs_map = {obj.id: obj for obj in FinancialObject.objects.filter(id__in=df["Id"].tolist())}

    # First order date per instrument for inception TR
    first_order_dates = {
        obj_id: Order.objects.filter(portfolio=ptf, id_object_id=obj_id).order_by("date").values_list("date", flat=True).first()
        for obj_id in df["Id"].tolist()
    }

    df["YTD_Total_Return"] = [
        fin_objs_map[id].get_total_return(ytd_start, latest_date)
        for id in df["Id"].tolist()
    ]
    df["TR_Inception"] = [
        fin_objs_map[id].get_total_return(first_order_dates[id], latest_date)
        for id in df["Id"].tolist()
    ]
    df["ROI"] = df["Pnl"] / df["Amount_Paid"]
    df["YTD_Total_Return"] = df["YTD_Total_Return"].apply(
        lambda x: f"({abs(x):.1%})" if x is not None and x < 0 else f"{x:.1%}" if x is not None else None
    )
    df["TR_Inception"] = df["TR_Inception"].apply(
        lambda x: f"({abs(x):.1%})" if x is not None and x < 0 else f"{x:.1%}" if x is not None else None
    )
    df["ROI"] = df["ROI"].apply(
        lambda x: f"({abs(x):.1%})" if x < 0 else f"{x:.1%}"
    )
    
    del df["Id"]

    numeric_cols = ["PRU", "Amount_Paid", "Current_Value"]
    df[numeric_cols] = df[numeric_cols].map('{:,.2f}'.format)
    df["Pnl"] = df["Pnl"].apply(
        lambda x: f"({abs(x):,.2f})" if x < 0 else f"{x:,.2f}"
    )

    return df.to_dict(orient="records")


def get_order_history(portfolio_id):
    """
    Get all orders for a portfolio.
    Returns a list of dicts with order details.
    """
    portfolio = Portfolio.objects.get(id=portfolio_id)
    orders = Order.objects.filter(portfolio=portfolio).order_by('-date')

    l_dicts = []
    for order in orders:
        d = {
            'id': order.id,
            'date': order.date,
            'id_object': order.id_object.name,
            'direction': order.direction,
            'nb_items': order.nb_items,
            'price': order.price,
            'total_fee': order.total_fee,
        }
        l_dicts.append(d)
    return l_dicts

def create_allocation_chart(portfolio_id):
    """
    Create a pie chart showing the allocation of the portfolio.
    """
    ptf = Portfolio.objects.get(id=portfolio_id)
    weights = ptf.get_weights()

    # weights is already {name: percentage}
    labels = list(weights.keys())
    values = list(weights.values())

    fig = go.Figure(data=[go.Pie(
        labels=labels,
        values=values,
        textinfo='label',
        textposition='inside',
        insidetextorientation='radial',
        hovertemplate='<b>%{label}</b><br>Weight: %{percent}<extra></extra>',
        hole=0.3,
        sort=True,  # Already sorted
        direction='clockwise',
    )])

    fig.update_layout(
        title=None, #card header has it
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font=dict(color='white'),
        showlegend=False,
        margin=dict(t=0, b=0, l=0, r=0)
    )
    
    return fig

def create_portfolio_performance_chart(portfolio_id, time_frame='max', start_date: Optional[str]=None, end_date: Optional[str]=None):
    """
    Create a time series chart showing portfolio performance over time.
    Single portfolio version - no legend needed.
    
    Args:
        portfolio_id: Portfolio primary key
        time_frame: '1m', '3m', '6m', 'ytd', '1y', '3y', 'max'
        start_date: Optional custom start date (YYYY-MM-DD string)
        end_date: Optional custom end date (YYYY-MM-DD string)
    
    Returns:
        Plotly Figure
    """
    ptf = Portfolio.objects.get(id=portfolio_id)
    
    # Ensure time series is loaded
    if ptf.ts_cumul_ret is None:
        ptf.get_TS()
    
    # Filter by timeframe
    if start_date and end_date:
        start = datetime.strptime(start_date, '%Y-%m-%d').date()
        end = datetime.strptime(end_date, '%Y-%m-%d').date()
        ts = ptf.ts_cumul_ret[(ptf.ts_cumul_ret.index >= start) & (ptf.ts_cumul_ret.index <= end)]
    else:
        limit_date = timeframe_to_limit_date(time_frame)
        ts = ptf.ts_cumul_ret[ptf.ts_cumul_ret.index >= limit_date]
    
    # Normalize to start at 0% for returns view
    ts_normalized = (ts / ts.iloc[0]) - 1
    
    # Create trace (single line, no need for legend)
    trace = go.Scatter(
        x=list(ts.index),
        y=list(ts_normalized.values),
        line={'color': 'darkorange', 'width': 3},
        hovertemplate='%{x|%d/%m/%Y}<br>Return: %{y:.2%}<extra></extra>'
    )
    
    fig = go.Figure(data=[trace])
    
    # Styling (dark theme, no legend)
    fig.update_layout(
        yaxis={
            'side': 'right',
            'tickformat': '.0%',
            'hoverformat': '.2%',
            'gridwidth': 1,
            'zerolinecolor': 'lightgray',
            'tickfont': {'color': 'white', 'size': 14}
        },
        xaxis={
            'dtick': 'M1',
            'tickformat': '%b\n%Y',
            'ticklabelmode': 'period',
            'showgrid': False,
            'tickfont': {'color': 'white'}
        },
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        showlegend=False,
        margin=dict(t=20, b=40, l=40, r=60),
        hovermode='x',
        hoverlabel=dict(
            font_color='white',
            font_size=14,

        )
    )
    
    return fig
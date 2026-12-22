import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import streamlit as st

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from orders import SOURCE, export, public_orders, read_csv, summary

st.set_page_config(page_title="ProcuraIQ", page_icon="📦", layout="wide")
PUBLIC, COMPANY, UPLOAD, SAMPLE = "Austin public orders", "Company feed", "Upload CSV", "Synthetic demo"
feed = os.getenv("PROCURA_CSV")
sample = HERE.parent / "data" / "procurement_orders.csv"
with st.sidebar:
    st.title("ProcuraIQ")
    source = st.radio("Data source", ([COMPANY] if feed else []) + [PUBLIC, UPLOAD, SAMPLE])
    upload = st.file_uploader("Order file", type="csv") if source == UPLOAD else None
    if source != PUBLIC:
        st.download_button("Download sample CSV", sample.read_bytes(), "example.csv")
    planning_view = st.radio("View", ["Purchase orders", "Monthly planning"]) == "Monthly planning"
    live = source in (PUBLIC, COMPANY)
    auto = live and not planning_view and st.toggle("Check every minute", value=True)
    if live and not (source == PUBLIC and planning_view) and st.button("Refresh now"):
        st.session_state.pop("last_fetch", None)
    st.caption("Public awards use USD. Company, demo and uploaded orders use INR.")

public = source == PUBLIC
symbol = "$" if public else "₹"


def money(amount):
    return f"{symbol}{amount / 100:,.2f}"


def company_bytes():
    if feed.startswith("https://"):
        token = os.getenv("PROCURA_TOKEN")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        result = requests.get(feed, headers=headers, timeout=(8, 25), allow_redirects=False)
        if result.status_code != 200:
            raise ValueError("Company feed unavailable.")
        return result.content
    return Path(feed).read_bytes()


def load():
    now = datetime.now(timezone.utc)
    if live:
        previous = st.session_state.get("last_fetch")
        if previous and previous[0] == source and (now - previous[1]).total_seconds() < 55:
            return previous[2]
    if public:
        df, build = public_orders()
    else:
        raw = company_bytes() if source == COMPANY else (
            upload.getvalue() if source == UPLOAD else sample.read_bytes())
        df = read_csv(raw, now.astimezone(ZoneInfo("Asia/Kolkata")).date())
        build = None
    checked = datetime.now(timezone.utc)
    result = df, build, checked
    if live:
        st.session_state.last_fetch = (source, checked, result)
    return result


from forecast import austin_history, estimate
from orders import API


@st.cache_data(ttl=3600)
def monthly_awards():
    return austin_history(API)


def planning():
    st.title("Monthly planning")
    target = pd.Timestamp.now(tz="America/Chicago" if public else "Asia/Kolkata").date()
    target = pd.Period(target, freq="M")
    measure = "award" if public else "order"
    st.caption(f"All suppliers · {measure.title()} value by month · Excludes the current month and future dates. "
               "These amounts represent commitments, not payments.")
    if public:
        st.caption(f"[Austin goods awards]({SOURCE}) · Full monthly totals independent of the 500-order view · Cached for one hour")
        if st.button("Refresh history"):
            monthly_awards.clear()
        try:
            values, built = monthly_awards()
        except (ValueError, OSError, KeyError, AttributeError, TypeError):
            st.error("Austin history unavailable. Retry or check the source.")
            return
        st.caption(f"Source build {built:%d %b %Y} · Late postings can revise recent totals.")
        if pd.isna(built) or built.to_period("M") < target:
            st.warning("Waiting for a source build covering the previous month.")
            return
    else:
        if source == SAMPLE:
            st.info("The demo covers too little history. Select Austin public orders to see a backtest.")
            return
        if source == UPLOAD and upload is None:
            st.info("Upload a complete order history in the sidebar.")
            return
        try:
            df, _, _ = load()
        except (ValueError, OSError, KeyError, AttributeError, TypeError):
            st.error("Unable to validate order history.")
            return
        values = df.groupby(pd.to_datetime(df.order_date).dt.to_period("M")).amount_cents.sum() / 100
        st.caption("All statuses included, including cancelled orders. Confirm that each month is fully exported.")
        values = values.sort_index().iloc[1:]  # first export month may be partial
        st.caption("The first export month is excluded as potentially incomplete.")
    try:
        table, scores, method, prediction = estimate(values, target)
    except ValueError as exc:
        st.warning(str(exc))
        return
    a, b, c = st.columns(3)
    a.metric(f"{target.start_time:%b %Y} estimate", f"{symbol}{prediction:,.0f}")
    b.metric(f"{(target-1).start_time:%b %Y} actual", f"{symbol}{table.Actual.iloc[-1]:,.0f}")
    c.metric("Mean absolute error", f"{symbol}{scores.loc[method, 'MAE']:,.0f}")
    st.write(f"**{method}** had the lowest average absolute error across {len(table)-3} historical months.")
    if scores.loc[method, "MAE"] >= prediction * .25:
        st.warning("Historical error is at least 25% of this estimate. Review large orders before budgeting.")
    table.index = table.index.astype(str)
    table.index.name = "Month"
    st.line_chart(table[["Actual", method]], color=["#0D9488", "#6366F1"])
    st.subheader("One-month backtest")
    st.caption("Each estimate uses only earlier months. MAE measures average absolute error. RMSE gives larger misses more weight. "
               "Both are in the source currency. These same months were used to choose the method.")
    st.dataframe(scores.round(2))
    table.loc[str(target), method] = prediction
    st.download_button("Download monthly comparison", table.round(2).to_csv().encode(), "monthly_planning.csv")


if planning_view:
    planning()
    st.stop()


@st.fragment(run_every=60 if auto else None)
def dashboard():
    st.title("Purchase orders")
    if source == UPLOAD and upload is None:
        st.info("Choose a CSV in the sidebar. Use one row per order and YYYY-MM-DD dates.")
        return
    try:
        df, build, checked = load()
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        if source in (UPLOAD, SAMPLE) and type(exc) is ValueError:
            st.error(str(exc))
        else:
            st.error("Unable to load or validate this source. Check the feed and retry.")
        return
    if public:
        st.caption(f"[City of Austin]({SOURCE}) · Latest {len(df)} goods orders by award date · "
                   f"Weekly publication · Source build {build} · Latest award {df.order_date.max():%d %b %Y}")
        st.info("Austin publishes award amounts and commodity lines. Delivery status and receipt dates are unavailable.")
    elif source == SAMPLE:
        st.warning("Synthetic orders for demonstration only.")
    elif source == UPLOAD:
        st.caption("Uploaded snapshot · Upload a new file to update these orders.")
    if live:
        st.caption(f"{source} · Last successful check {checked:%d %b %Y, %H:%M:%S} UTC")
    a, b, c = st.columns([2, 1, 1])
    chosen = a.multiselect("Supplier", sorted(df.supplier.unique()), placeholder="All suppliers", key=source+"sup")
    dates = b.date_input("Award dates" if public else "Order dates", value=[], key=source+"dates")
    view = df if not chosen else df[df.supplier.isin(chosen)]
    if len(dates) == 2:
        view = view[view.order_date.dt.date.between(*dates)]
    elif dates:
        st.caption("Select an end date to apply the date range.")
    if public:
        query = c.text_input("Purchase order ID")
        view = view[view.order_id.str.contains(query.strip(), case=False, regex=False)]
    else:
        statuses = c.multiselect("Order status", sorted(df.status.unique()), placeholder="All statuses", key=source+"status")
        if statuses:
            view = view[view.status.isin(statuses)]
    if view.empty:
        st.info("No orders match these filters. Clear a filter to see more orders.")
        return
    stats = summary(view)
    metrics = [("Orders", len(view)), ("Award value" if public else "Order value", money(view.amount_cents.sum()))]
    if public:
        metrics += [("Suppliers", len(stats)), ("Commodity lines", view.lines.sum())]
    else:
        results = view.delivery_result
        valid = results[results.isin(["Late", "On time"])]
        metrics += [("Open", results.isin(["Open", "Overdue"]).sum()),
                    ("Overdue", results.eq("Overdue").sum()), ("Delivered late", results.eq("Late").sum()),
                    ("On time", f"{valid.eq('On time').mean():.1%}" if len(valid) else "N/A")]
    for column, (name, value) in zip(st.columns([1, 2] + [1]*(len(metrics)-2)), metrics):
        column.metric(name, value, border=True)
    left, right = st.columns(2)
    with left:
        st.subheader("Top suppliers by value")
        chart = stats.head(8).reset_index()
        chart["Value"] = chart.amount_cents / 100
        st.bar_chart(chart, x="supplier", y="Value", horizontal=True, sort="-Value", color="#087F76")
    with right:
        if public:
            st.subheader("Value by award date")
            st.bar_chart(view.groupby("order_date").amount_cents.sum() / 100, color="#4065BA")
        else:
            st.subheader("Orders by status")
            st.bar_chart(view.status.value_counts(), color="#4065BA")
    orders, suppliers = st.tabs(["Order details", "Supplier comparison"])
    with orders:
        rows = view.copy()
        if not public and st.checkbox("Only orders needing attention"):
            rows = rows[~rows.delivery_result.isin(["On time", "Closed"])]
        rows["value"] = rows.pop("amount_cents") / 100
        for date in ("order_date", "expected_delivery", "actual_delivery"):
            if date in rows:
                rows[date] = rows[date].dt.date
        if rows.empty:
            st.success("No orders need attention.")
        else:
            rows = rows[["order_id", "supplier", "value"] + [k for k in rows if k not in ("order_id", "supplier", "value")]]
            st.dataframe(rows, hide_index=True, column_config={"value": st.column_config.NumberColumn("Value", format=symbol+"%.2f")})
            st.download_button("Download visible orders", export(view.loc[rows.index]), "orders.csv", "text/csv")
    with suppliers:
        stats["value"] = stats.pop("amount_cents") / 100
        st.dataframe(stats.reset_index(), hide_index=True, column_config={"value": st.column_config.NumberColumn("Value", format=symbol+"%.2f")})
    with st.expander("How metrics are calculated"):
        if public:
            st.write("Each order sums the city's published item totals. Sample commodity shows one description per order. Filters apply to the latest 500 orders.")
        else:
            st.write("Value is quantity × unit price rounded to paise per order. All statuses contribute to value. Open excludes delivered, closed and cancelled orders. Open orders past their expected date in India are overdue. Only delivered orders with both dates count toward the on-time rate. Delivery on the expected date counts as on time.")


dashboard()

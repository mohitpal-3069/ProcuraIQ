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

from finance import PORT, FX, port_records, quote, convert, fiscal, scorecard, money as formatted
INDIA = "India · JNPA contracts"
st.set_page_config(page_title="ProcuraIQ", page_icon="📦", layout="wide")
PUBLIC, COMPANY, UPLOAD, SAMPLE = "Austin public orders", "Company feed", "Upload CSV", "Synthetic demo"
demo_only = globals().get("PUBLIC_DEMO", False)
feed = None if demo_only else os.getenv("PROCURA_CSV")
sample = HERE.parent / "data" / "procurement_orders.csv"
with st.sidebar:
    st.title("ProcuraIQ")
    choices = [INDIA, PUBLIC, SAMPLE] if demo_only else ([COMPANY] if feed else []) + [PUBLIC, INDIA, UPLOAD, SAMPLE]
    source = st.radio("Data source", choices)
    if demo_only:
        st.caption("Public edition · Company feeds and private uploads disabled.")
        if source not in choices:
            st.stop()
    upload = st.file_uploader("Order file", type="csv") if source == UPLOAD else None
    if source not in (PUBLIC, INDIA):
        st.download_button("Download sample CSV", sample.read_bytes(), "example.csv")
    planning_view = st.radio("View", ["Purchase orders", "Monthly planning"]) == "Monthly planning"
    live = source in (PUBLIC, COMPANY)
    auto = live and not planning_view and st.toggle("Check every minute", value=True)
    if live and not (source == PUBLIC and planning_view) and st.button("Refresh now"):
        st.session_state.pop("last_fetch", None)
    usd = source == PUBLIC
    india = source == INDIA
    public = usd or india
    currency = st.selectbox("Display currency", ["USD", "INR"]) if usd else "INR"
    if not usd:
        st.caption("Original values in INR · ₹")
    st.caption("Financial years run April to March.")

@st.cache_data(ttl=3600,show_spinner=False)
def exchange():
    return quote()


def display_rate():
    if currency == "USD" or not usd:
        return 1, None
    try:
        rate, day = exchange()
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        st.error("Exchange rate unavailable. Select USD to see original awards.")
        st.stop()
    st.caption(f"[Frankfurter]({FX}) · USD 1 = ₹{rate:.4f} on {day}. All displayed periods use this rate. Austin awards remain US contracts.")
    if (datetime.now(timezone.utc).date()-day).days>5:
        st.warning("Reference rate is more than five days old.")
    return rate, day


symbol = "$" if currency == "USD" else "₹"


def money(amount):
    return formatted(amount, symbol)


def company_bytes():
    if demo_only:
        raise ValueError("Company feeds disabled")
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
    if india:
        df, build = port_records(), None
    elif usd:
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
    if india:
        st.info("This eight-contract snapshot is not a monthly time series. Choose Austin for a historical backtest.")
        return
    rate, day = display_rate()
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
        table, scores, prediction = table*rate, scores*rate, prediction*rate
    except ValueError as exc:
        st.warning(str(exc))
        return
    a, b, c = st.columns(3)
    a.metric(f"{target.start_time:%b %Y} estimate", money(round(prediction*100)))
    b.metric(f"{(target-1).start_time:%b %Y} actual", money(round(table.Actual.iloc[-1]*100)))
    c.metric("Mean absolute error", money(round(scores.loc[method, "MAE"]*100)))
    st.write(f"**{method}** had the lowest average absolute error across {len(table)-3} historical months.")
    if scores.loc[method, "MAE"] >= prediction * .25:
        st.warning("Historical error is at least 25% of this estimate. Review large orders before budgeting.")
    table.index = table.index.astype(str)
    table.index.name = "Month"
    st.line_chart(table[["Actual", method]], color=["#0D9488", "#6366F1"])
    st.subheader("One-month backtest")
    st.caption("Each estimate uses only earlier months. MAE measures average absolute error. RMSE gives larger misses more weight. "
               "Both use the display currency. These same months were used to choose the method.")
    st.dataframe(scores.round(2))
    table.loc[str(target), method] = prediction
    out = table.round(2).assign(currency=currency)
    if day:
        out["USD_INR"] = rate
        out["rate_date"] = day
        out["original_actual_USD"] = (table.Actual/rate).round(2)
    st.download_button("Download monthly comparison", out.to_csv().encode(), "monthly_planning.csv")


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
    rate, day = display_rate()
    df = df.copy()
    df["financial_year"] = fiscal(df.order_date)
    df["currency"] = currency
    if day:
        df["original_USD"] = df.amount_cents/100
        df["USD_INR"] = rate
        df["rate_date"] = day.isoformat()
        df["amount_cents"] = df.amount_cents.map(lambda v: convert(v,rate))
    if india:
        st.caption(f"[Jawaharlal Nehru Port Authority]({PORT}) · November 2025 · Records 38–45 · Original INR")
        st.info("Selected contracts only. Dates are award dates. Values are commitments, not amounts paid or annual port totals.")
    elif usd:
        st.caption(f"[City of Austin]({SOURCE}) · Latest {len(df)} goods orders by award date · "
                   f"Weekly publication · Source build {build} · Latest award {df.order_date.max():%d %b %Y}")
        st.info("Austin publishes award amounts and commodity lines. Delivery status and receipt dates are unavailable.")
    elif source == SAMPLE:
        st.warning("Synthetic orders for demonstration only.")
    elif source == UPLOAD:
        st.caption("Uploaded snapshot · Upload a new file to update these orders.")
    if live:
        st.caption(f"{source} · Last successful check {checked:%d %b %Y, %H:%M:%S} UTC")
    year = st.selectbox("Financial year · April to March",["All years"]+sorted(df.financial_year.unique(),reverse=True),key=source+"fy")
    if year != "All years":
        df = df[df.financial_year==year]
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
        metrics += [("Suppliers", len(stats)), ("Award dates",view.order_date.nunique()) if india else ("Commodity lines", view.lines.sum())]
    else:
        results = view.delivery_result
        valid = results[results.isin(["Late", "On time"])]
        metrics += [("Open", results.isin(["Open", "Overdue"]).sum()),
                    ("Overdue", results.eq("Overdue").sum()), ("Delivered late", results.eq("Late").sum()),
                    ("On time", f"{valid.eq('On time').mean():.1%}" if len(valid) else "N/A")]
    for column, (name, value) in zip(st.columns([1, 2] + [1]*(len(metrics)-2)), metrics):
        column.metric(name, value, border=True)
    total = int(view.amount_cents.sum())
    if day:
        st.caption(f"Original total USD {view.original_USD.sum():,.2f} · Converted per award to nearest paise")
    st.caption(f"Amounts in {currency} · All metrics use the filtered records.")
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
    orders, suppliers, risks = st.tabs(["Order details", "Supplier comparison","Spend & risk"])
    with risks:
        st.subheader("Supplier concentration")
        if total > 0 and stats.amount_cents.min() >= 0:
            shares = stats.amount_cents/total
            first, top, avg = st.columns(3)
            first.metric("Largest supplier",f"{shares.iloc[0]:.1%}")
            top.metric("Top 5 share",f"{shares.head(5).sum():.1%}")
            avg.metric("Average value",money(round(total/len(view))))
            st.caption("Share of selected value. A high share can reflect a single large contract. Review the underlying scope before drawing conclusions.")
            stats["share_pct"] = (100*shares).round(2)
        st.subheader("Value by financial year")
        annual = view.groupby("financial_year").amount_cents.sum()/100
        st.bar_chart(annual.rename(currency),color="#087F76")
        st.caption("Only the selected orders are included. Partial periods are not annual estimates.")
        if not public:
            st.subheader("Delivery scorecard")
            st.dataframe(scorecard(view),width="stretch")
            st.caption("Mean delay includes zero for early and on-time deliveries. Blank rates indicate no eligible deliveries. Open value excludes completed and cancelled orders.")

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
        if india:
            st.write("One row per selected JNPA contract. Supplier names are normalized for display.")
        elif public:
            st.write("Each order sums the city's published item totals. Sample commodity shows one description per order. Filters apply to the latest 500 orders.")
        else:
            st.write("Value is quantity × unit price rounded to paise per order. All statuses contribute to value. Open excludes delivered, closed and cancelled orders. Open orders past their expected date in India are overdue. Only delivered orders with both dates count toward the on-time rate. Delivery on the expected date counts as on time.")


dashboard()

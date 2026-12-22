from io import BytesIO
from decimal import Decimal, InvalidOperation

import pandas as pd
import requests

API = "https://data.austintexas.gov/resource/3ebq-e9iz.json"
SOURCE = "https://data.austintexas.gov/d/3ebq-e9iz"
DATES = ["order_date", "expected_delivery", "actual_delivery"]
FIELDS = ["order_id", "supplier", "item", "status", "quantity", "unit_price", *DATES]


def cents(value):
    try:
        amount = Decimal(str(value)) * 100
        if not amount.is_finite() or abs(amount) > 10**15:
            raise ValueError
        return int(amount.to_integral_value(rounding="ROUND_HALF_UP"))
    except (InvalidOperation, ValueError, OverflowError):
        raise ValueError("Invalid order amount.") from None


def public_orders():
    group = "purchase_order,award_date,lgl_nm,vendor_code,data_build_date"
    response = requests.get(API, params={
        "$select": group + ",count(*) as lines,sum(itm_tot_am) as total,min(commodity_description) as example",
        "$group": group,
        "$where": "award_date is not null and purchase_order is not null",
        "$order": "award_date DESC,purchase_order DESC",
        "$limit": 500,
    }, timeout=(8, 30))
    response.raise_for_status()
    df = pd.DataFrame(response.json()).rename(columns={
        "purchase_order": "order_id", "lgl_nm": "supplier", "award_date": "order_date",
        "example": "sample_commodity",
    })
    if df.empty or df.order_id.duplicated().any() or df.total.isna().any():
        raise ValueError("Incomplete or ambiguous public order data.")
    df["order_date"] = pd.to_datetime(df.order_date)
    df["supplier"] = df.supplier.fillna(df.vendor_code).fillna("Unknown supplier")
    df["lines"] = df.lines.astype(int)
    df["amount_cents"] = df.pop("total").map(cents)
    build = pd.to_datetime(df.pop("data_build_date")).min().date()
    return df, build


def read_csv(data, today):
    df = pd.read_csv(BytesIO(data), dtype=str, keep_default_na=False)
    missing = set(FIELDS) - set(df.columns)
    if missing:
        raise ValueError("Missing columns — " + ", ".join(sorted(missing)))
    df = df[FIELDS].apply(lambda s: s.str.strip())
    if df.empty or df[FIELDS[:6]].eq("").any().any():
        raise ValueError("Supply orders with IDs, suppliers, items, statuses, quantities and prices.")
    if df.order_id.duplicated().any():
        raise ValueError("Each order ID must appear once.")
    for col in DATES:
        raw = df[col]
        df[col] = pd.to_datetime(raw, format="%Y-%m-%d", errors="coerce")
        if (raw.ne("") & df[col].isna()).any():
            raise ValueError(f"Invalid {col}. Use YYYY-MM-DD.")
    if df.order_date.isna().any():
        raise ValueError("Order dates are required.")
    for col in ["quantity", "unit_price"]:
        if not df[col].str.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,8})?").all():
            raise ValueError(f"Use nonnegative numbers for {col}.")
    df["amount_cents"] = [cents(Decimal(q) * Decimal(p)) for q, p in zip(df.quantity, df.unit_price)]
    if sum(df.amount_cents.tolist()) > 2**63 - 1:
        raise ValueError("Combined order value exceeds supported range.")
    status = df.status.str.casefold()
    done = status.eq("delivered")
    closed = status.isin(["cancelled", "canceled", "closed"])
    eligible = done & df.expected_delivery.notna() & df.actual_delivery.notna()
    late = df.actual_delivery > df.expected_delivery
    df["delivery_result"] = "Open"
    df.loc[closed, "delivery_result"] = "Closed"
    df.loc[done, "delivery_result"] = "Missing dates"
    df.loc[eligible & late, "delivery_result"] = "Late"
    df.loc[eligible & ~late, "delivery_result"] = "On time"
    df.loc[~(closed | done) & (df.expected_delivery < pd.Timestamp(today)), "delivery_result"] = "Overdue"
    return df


def summary(df):
    grouped = df.groupby("supplier")
    table = grouped.agg(orders=("order_id", "size"), amount_cents=("amount_cents", "sum"))
    if "delivery_result" in df:
        counts = pd.crosstab(df.supplier, df.delivery_result).reindex(
            columns=["On time", "Late", "Missing dates", "Overdue"], fill_value=0)
        table["delivered"] = counts.iloc[:, :3].sum(axis=1)
        table["overdue"] = counts["Overdue"]
        table["eligible"] = counts["On time"] + counts["Late"]
        table["on_time"] = (counts["On time"] / table.eligible).map(
            lambda x: "N/A" if pd.isna(x) else f"{x:.1%}")
    return table.sort_values("amount_cents", ascending=False)


def export(df):
    out = df.drop(columns="amount_cents").copy()
    out["order_value"] = df.amount_cents.map(lambda x: f"{Decimal(x) / 100:.2f}")
    for col in out.select_dtypes(include=["object", "string"]):
        if col != "order_value":
            out[col] = out[col].map(lambda x: "'" + x if isinstance(x, str)
                                    and x.lstrip().startswith(("=", "+", "-", "@")) else x)
    return out.to_csv(index=False).encode("utf-8-sig")

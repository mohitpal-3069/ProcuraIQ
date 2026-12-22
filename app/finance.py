from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd
import requests

PORT = "https://www.jnport.gov.in/uploads/content_manager/PPD_Department.pdf#page=5"
FX = "https://api.frankfurter.dev/v1/latest?base=USD&symbols=INR"


def port_records():
    df = pd.read_csv(Path(__file__).resolve().parents[1] / "data/jnpa_nov2025.csv",
                     dtype={"value_inr": str}, parse_dates=["order_date"])
    if df.order_id.duplicated().any() or df.isna().any().any():
        raise ValueError("Invalid port records")
    df["amount_cents"] = df.pop("value_inr").map(lambda v: int(Decimal(v)*100))
    return df


def quote():
    response = requests.get(FX, timeout=(4, 8))
    response.raise_for_status()
    data = response.json()
    rate = float(data["rates"]["INR"])
    day = date.fromisoformat(data["date"])
    if data["base"] != "USD" or not 0 < rate < 10000 or day > date.today():
        raise ValueError("Invalid FX response")
    return rate, day


def convert(amount, rate):
    return int((Decimal(int(amount))*Decimal(str(rate))).quantize(Decimal(1),rounding=ROUND_HALF_UP))


def money(amount, symbol):
    number = int(amount)
    whole, fraction = divmod(abs(number), 100)
    if symbol == "$":
        text = f"{whole:,}"
    else:
        digits = str(whole)
        text, head = digits[-3:], digits[:-3]
        while head:
            text = head[-2:] + "," + text
            head = head[:-2]
    return ("-" if number < 0 else "") + f"{symbol}{text}.{fraction:02}"


def fiscal(dates):
    year = dates.dt.year - (dates.dt.month < 4).astype(int)
    return year.map(lambda y: f"FY {y}–{(y+1)%100:02}")


def scorecard(df):
    eligible = df.delivery_result.isin(["On time", "Late"])
    days = (df.actual_delivery - df.expected_delivery).dt.days.clip(lower=0)
    open_mask = df.delivery_result.isin(["Open","Overdue"])
    work = df.assign(eligible=eligible, punctual=df.delivery_result.eq("On time"),
                     delay=days.where(eligible), missing=df.delivery_result.eq("Missing dates"),
                     overdue=df.delivery_result.eq("Overdue"),
                     open_value=df.amount_cents.where(open_mask,0)/100)
    table = work.groupby("supplier").agg(eligible=("eligible","sum"),punctual=("punctual","sum"),
        mean_delay_days=("delay","mean"),missing_dates=("missing","sum"),
        overdue=("overdue","sum"),open_INR=("open_value","sum"))
    table["on_time_pct"] = table.punctual.div(table.eligible.where(table.eligible>0)).mul(100)
    return table.sort_values(["overdue","open_INR"],ascending=False).round(2)

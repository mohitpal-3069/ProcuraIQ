"""One-month planning estimates from consecutive calendar months."""
import pandas as pd
import requests


def austin_history(api):
    period = "date_trunc_ym(award_date)"
    response = requests.get(api, params={
        "$select": f"{period} as month,sum(itm_tot_am) as total,max(data_build_date) as built",
        "$group": period, "$order": "month DESC", "$limit": 26,
        "$where": "award_date is not null and purchase_order is not null",
    }, timeout=(8, 30))
    response.raise_for_status()
    rows = pd.DataFrame(response.json())
    months = pd.to_datetime(rows.month).dt.to_period("M")
    values = pd.Series(pd.to_numeric(rows.total).values, index=months)
    return values.sort_index(), pd.to_datetime(rows.built).min()


def estimate(values, target):
    """Target is the first month outside the closed reporting window."""
    history = values[values.index < target].sort_index().tail(24)
    if len(history) < 12 or not history.index.equals(
        pd.period_range(end=target - 1, periods=len(history), freq="M")
    ):
        raise ValueError("Need 12–24 consecutive months through the previous month. Check gaps or stale data.")
    if not history.between(0, float("inf"), inclusive="left").all():
        raise ValueError("Check missing, negative or invalid monthly totals.")
    table = history.rename("Actual").to_frame()
    table["Previous month"] = history.shift()
    table["3-month mean"] = history.shift().rolling(3).mean()
    errors = table.iloc[3:, 1:].sub(table.Actual.iloc[3:], axis=0)
    scores = pd.DataFrame({"MAE": errors.abs().mean(), "RMSE": errors.pow(2).mean().pow(.5)})
    method = scores.MAE.idxmin()
    forecast = history.iloc[-1] if method == "Previous month" else history.tail(3).mean()
    return table, scores, method, forecast

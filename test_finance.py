import unittest
from datetime import date
import pandas as pd
from app.finance import convert, fiscal, money, port_records, scorecard
from app.orders import read_csv
from pathlib import Path


class FinanceTests(unittest.TestCase):
    def test_snapshot(self):
        df = port_records()
        self.assertEqual(df.amount_cents.sum(), 92538848847)
        self.assertEqual(set(df.report_row), set(range(38,46)))
        self.assertEqual(fiscal(df.order_date).nunique(), 4)

    def test_boundary(self):
        days = pd.Series(pd.to_datetime(["2025-03-31","2025-04-01"]))
        self.assertEqual(fiscal(days).tolist(), ["FY 2024–25","FY 2025–26"])

    def test_conversion(self):
        self.assertEqual(convert(1,92.5),93)
        self.assertEqual(money(92538848847,"₹"),"₹92,53,88,488.47")
        self.assertEqual(money(123456789,"$"),"$1,234,567.89")

    def test_delivery(self):
        d = read_csv(Path("data/procurement_orders.csv").read_bytes(),date(2026,12,22))
        s = scorecard(d)
        self.assertEqual(s.eligible.sum(),13)
        self.assertEqual(s.punctual.sum(),8)
        self.assertTrue(s.loc[s.eligible==0,"on_time_pct"].isna().all())

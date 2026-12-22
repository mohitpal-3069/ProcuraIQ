import unittest
import pandas as pd
from app.forecast import estimate


class ForecastTests(unittest.TestCase):
    def setUp(self):
        self.month = pd.Period("2026-12", "M")
        self.series = pd.Series(range(1, 14), index=pd.period_range("2025-12", periods=13, freq="M"))

    def test_no_future_leakage(self):
        table, scores, method, value = estimate(self.series, self.month)
        self.assertEqual(value, 12)
        self.assertEqual(table.iloc[3]["3-month mean"], 2)
        self.assertEqual(scores.loc[method, "MAE"], 1)
        self.assertEqual(scores.loc[method, "RMSE"], 1)

    def test_smoothing(self):
        self.series[:] = [1, 4] * 6 + [999]
        _, _, method, value = estimate(self.series, self.month)
        self.assertEqual(method, "3-month mean")
        self.assertEqual(value, 3)

    def test_incomplete(self):
        for bad in [self.series.iloc[:10], self.series.iloc[:-2], self.series.drop(self.series.index[3]),
                    self.series * -1, self.series * float("nan")]:
            with self.assertRaises(ValueError):
                estimate(bad, self.month)

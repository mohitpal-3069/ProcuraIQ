from datetime import date
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from app.orders import read_csv, summary, export

DATA = Path("data/procurement_orders.csv")
TODAY = date(2026, 12, 22)


class Orders(unittest.TestCase):
    def test_sample(self):
        df = read_csv(DATA.read_bytes(), TODAY)
        self.assertEqual(df.amount_cents.sum(), 25817500)
        self.assertEqual(summary(df).eligible.sum(), 13)
        self.assertEqual(df.delivery_result.value_counts().to_dict(),
                         {"Late": 5, "On time": 8, "Overdue": 7})

    def test_dates(self):
        raw = DATA.read_bytes().splitlines()
        df = read_csv(raw[0] + b"\n" + raw[1].rsplit(b",", 1)[0] + b",", TODAY)
        self.assertEqual(df.delivery_result.iloc[0], "Missing dates")
        self.assertEqual(summary(df).on_time.iloc[0], "N/A")
        self.assertEqual(summary(df).delivered.iloc[0], 1)

    def test_invalid(self):
        for old, new in [(b"PO-2002", b"PO-2001"), (b"2026-09-01", b"2026-09-32"),
                         (b",320,", b",NaN,")]:
            with self.assertRaises(ValueError):
                read_csv(DATA.read_bytes().replace(old, new), TODAY)

    def test_export(self):
        df = read_csv(DATA.read_bytes(), TODAY)
        df.loc[0, "supplier"] = "=1+1"
        self.assertIn(b"'=1+1", export(df))

    def test_feed_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed.csv"
            path.write_bytes(DATA.read_bytes())
            with patch.dict(os.environ, PROCURA_CSV=str(path)):
                for script in ["app.py", "app/app.py"]:
                    path.write_bytes(DATA.read_bytes())
                    a = AppTest.from_file(script, default_timeout=45).run()
                    self.assertFalse(a.exception)
                    self.assertEqual(a.metric[0].value, "20")
                    path.write_bytes(b"\n".join(DATA.read_bytes().splitlines()[:2]))
                    a.button[0].click().run()
                    self.assertFalse(a.exception)
                    self.assertEqual(a.metric[0].value, "1")
                    a.checkbox[0].check().run()
                    self.assertTrue(a.success)
                    self.assertFalse(a.exception)


if __name__ == "__main__":
    unittest.main()

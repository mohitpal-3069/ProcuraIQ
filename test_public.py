import os
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest


class PublicEdition(unittest.TestCase):
    @patch.dict(os.environ, PROCURA_CSV="https://example.invalid/private")
    @patch("requests.get", side_effect=AssertionError("Unexpected network call"))
    def test_isolation(self, request):
        app = AppTest.from_file("public_app.py", default_timeout=40).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "8")
        self.assertNotIn("Company feed", app.radio[0].options)
        self.assertNotIn("Upload CSV", app.radio[0].options)
        app.radio[0].set_value("Synthetic demo").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "20")
        request.assert_not_called()

import unittest
from unittest.mock import patch

from live_v7.chartx_index_ticks import mark_nifty_ticks


class TestTickCapture(unittest.TestCase):
    @patch("live_v7.chartx_index_ticks.time.time_ns", return_value=42_000_000)
    def test_ordinals_are_instrument_scoped_and_reset_on_reconnect(self, _):
        quote = {"time": 40, "price": 123.45}
        source = [("NIFTY", quote), ("BANKNIFTY", quote), ("NIFTY", quote)]
        initial = list(mark_nifty_ticks(source, "first"))
        resumed = list(mark_nifty_ticks(source[:1], "second"))
        self.assertEqual(initial[0][1]["capture"],
                         {"connection": "first", "ordinal": 1, "received_ms": 42})
        self.assertEqual(initial[1], ("BANKNIFTY", quote))
        self.assertEqual(initial[2][1]["capture"]["ordinal"], 2)
        self.assertEqual(resumed[0][1]["capture"],
                         {"connection": "second", "ordinal": 1, "received_ms": 42})
        self.assertNotIn("capture", quote)

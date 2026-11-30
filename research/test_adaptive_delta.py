import io
import json
import unittest
from research.adaptive_delta import candles

class DeltaTests(unittest.TestCase):
    def feed(self, rows):
        return lambda *a, **kw: io.BytesIO(json.dumps({"success":True,"result":rows}).encode())
    def rows(self):
        return [dict(time=t,open=100,high=102,low=99,close=101,volume=5) for t in range(0,7200,60)]
    def test_symbols(self):
        for symbol in ("BTCUSD","ETHUSD","SOLUSD"):
            self.assertEqual(len(candles(symbol,"1m",7200,self.feed(self.rows()))),120)
    def test_gap(self):
        rows=self.rows()
        del rows[70]
        with self.assertRaises(ValueError):
            candles("BTCUSD","1m",7200,self.feed(rows))
    def test_stale(self):
        with self.assertRaises(ValueError):
            candles("ETHUSD","1m",7200,self.feed(self.rows()[:-1]))
    def test_open_bar(self):
        rows=self.rows()+[dict(time=7200,open=100,high=102,low=99,close=101,volume=5)]
        self.assertEqual(len(candles("SOLUSD","1m",7200,self.feed(rows))),120)
    def test_invalid_symbol(self):
        with self.assertRaises(ValueError):
            candles("INVALID","1m",7200,self.feed([]))
    def test_conflict(self):
        rows=self.rows()+[dict(time=60,open=100,high=103,low=99,close=101,volume=5)]
        with self.assertRaises(ValueError):
            candles("BTCUSD","1m",7200,self.feed(rows))
if __name__=="__main__":
    unittest.main()

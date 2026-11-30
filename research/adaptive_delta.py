"""Read-only Delta India research feed, independent of broker execution."""
import json
import math
import time
from urllib.request import Request, urlopen
from urllib.parse import urlencode

SYMBOLS = {"BTCUSD", "ETHUSD", "SOLUSD"}
INTERVALS = {"1m": 60, "15m": 900}

def candles(symbol, timeframe, now=None, fetch=urlopen):
    if symbol not in SYMBOLS or timeframe not in INTERVALS:
        raise ValueError("Unsupported research instrument or timeframe")
    step = INTERVALS[timeframe]
    now = int(time.time() if now is None else now)
    end = now - now % step
    start = end - 700 * step
    query = urlencode(dict(symbol=symbol,resolution=timeframe,start=start,end=end))
    req = Request("https://api.india.delta.exchange/v2/history/candles?" + query, headers={"Accept":"application/json"}, method="GET")
    with fetch(req, timeout=10) as response:
        raw = response.read(1600001)
    if len(raw)>1600000:
        raise ValueError("Oversized response")
    body = json.loads(raw)
    if body.get("success") is not True or not isinstance(body.get("result"),list):
        raise ValueError("Provider unavailable")
    rows = {}
    for item in body["result"]:
        t = int(item["time"])
        if t >= 10**12:
            t //= 1000
        o,h,l,c,v = [float(item[k]) for k in ("open","high","low","close","volume")]
        if not all(math.isfinite(x) for x in (o,h,l,c,v)) or min(o,h,l,c)<=0 or v<0 or h<max(o,c) or l>min(o,c) or h<l:
            raise ValueError("Invalid OHLCV")
        if start<=t and t+step<=end and t%step==0:
            row = (t,o,h,l,c,v)
            if t in rows and rows[t]!=row:
                raise ValueError("Conflicting candle")
            rows[t]=row
    bars = [rows[t] for t in sorted(rows)]
    if len(bars)<61 or bars[-1][0]!=end-step or any(b[0]-a[0]!=step for a,b in zip(bars,bars[1:])):
        raise ValueError("Insufficient, stale or gapped candle history")
    return bars

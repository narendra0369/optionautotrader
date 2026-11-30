"""Research-only regime classifier using closed OHLC candles."""
from math import isfinite
from statistics import median

def classify(bars, window=20):
    if window < 5:
        raise ValueError("window must be >= 5")
    if len(bars) < 3*window+1:
        return "insufficient_data"
    b = bars[-(3*window+1):]
    if any(not all(isfinite(v) for v in (x.h,x.l,x.c)) or x.h<x.l or not x.l<=x.c<=x.h or x.c<=0 for x in b):
        return "invalid_data"
    tr = [max(x.h-x.l,abs(x.h-y.c),abs(x.l-y.c))/y.c for y,x in zip(b,b[1:])]
    recent = median(tr[-window:])
    baseline = median(tr[:-window])
    if baseline <= 0 or recent <= 0:
        return "weak"
    if recent > 1.8*baseline:
        return "high_volatility"
    if recent < 0.5*baseline:
        return "weak"
    c = [x.c for x in b[-(window+1):]]
    distance = sum(abs(y-x) for x,y in zip(c,c[1:]))
    efficiency = abs(c[-1]-c[0])/distance if distance else 0
    if efficiency >= 0.45:
        return "trend_up" if c[-1]>c[0] else "trend_down"
    if efficiency <= 0.20:
        return "range"
    return "uncertain"

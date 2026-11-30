"""Offline research only. Timestamps are UTC epoch seconds, candle opens."""
from dataclasses import dataclass
from math import isfinite

@dataclass(frozen=True)
class Bar:
    ts: int
    o: float
    h: float
    l: float
    c: float

def replay(m15, m1, signal, risk_at, session_day, cost_r=0.0, max_daily=2):
    """signal and risk_at receive only closed M15 history.
    M1 gaps during open trades invalidate replay; no invented exits.
    session_day maps timestamp to exchange trading day.
    """
    if not isfinite(cost_r) or cost_r < 0 or max_daily < 1:
        raise ValueError("Invalid replay configuration")
    for bars in (m15,m1):
        if any(a.ts >= b.ts for a,b in zip(bars,bars[1:])):
            raise ValueError("Unsorted or duplicate candles")
        if any(not all(isfinite(v) for v in (b.o,b.h,b.l,b.c)) or b.l>min(b.o,b.c) or b.h<max(b.o,b.c) for b in bars):
            raise ValueError("Invalid OHLC")
    minute = {b.ts:b for b in m1}
    counts = {}
    trades = []
    busy_until = -1
    for i,b in enumerate(m15):
        t = b.ts + 900
        if t <= busy_until or t not in minute:
            continue
        day = session_day(t)
        if counts.get(day,0) >= max_daily:
            continue
        history = tuple(m15[:i+1])
        side = signal(history)
        if side not in (-1,1):
            continue
        risk = risk_at(history)
        if not isfinite(risk) or risk <= 0:
            continue
        entry = minute[t].o
        sl, tp = entry-side*risk, entry+side*2*risk
        counts[day] = counts.get(day,0)+1
        k = t
        while k <= m1[-1].ts:
            if k not in minute:
                raise ValueError("Missing M1 candle during position; session-aware gap handling required")
            x = minute[k]
            stop = x.l <= sl if side == 1 else x.h >= sl
            target = x.h >= tp if side == 1 else x.l <= tp
            if stop or target:
                # SL first on ambiguous candle; adverse opening gaps included.
                exit_price = (min(sl,x.o) if side==1 else max(sl,x.o)) if stop else tp
                trades.append(dict(entry_ts=t,exit_ts=k,side=side,entry=entry,sl=sl,tp=tp,net_r=side*(exit_price-entry)/risk-cost_r,target_hit=not stop))
                busy_until = k
                break
            k += 60
        else:
            return dict(trades=trades,unresolved=1)
    return dict(trades=trades,unresolved=0)

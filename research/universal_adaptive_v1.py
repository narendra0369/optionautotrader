"""Research-only ranking core. No broker calls or order execution."""
from dataclasses import dataclass
from math import sqrt, isfinite

@dataclass(frozen=True)
class Evidence:
    symbol: str
    regime: str
    strategy: str
    wins: int
    losses: int
    net_r: float
    drawdown_r: float
    forward_trades: int
    forward_net_r: float

    def lower_win_bound(self):
        n = self.wins + self.losses
        if n <= 0:
            return 0.0
        p = self.wins / n
        z = 1.96
        return (p + z*z/(2*n) - z*sqrt(p*(1-p)/n+z*z/(4*n*n)))/(1+z*z/n)

def select_candidate(symbol, regime, candidates, min_trades=100, min_forward=30):
    """Only accept separately validated, cost-adjusted evidence.
    Caller must supply non-overlapping chronological validation and forward data.
    """
    eligible = []
    for e in candidates:
        n = e.wins + e.losses
        if e.symbol != symbol or e.regime != regime:
            continue
        if min(e.wins,e.losses,e.forward_trades) < 0 or n < min_trades or e.forward_trades < min_forward:
            continue
        if not all(isfinite(x) for x in (e.net_r,e.drawdown_r,e.forward_net_r)):
            continue
        if e.net_r <= 0 or e.forward_net_r <= 0 or e.drawdown_r < 0 or e.lower_win_bound() <= 1/3:
            continue
        eligible.append(e)
    return max(eligible, key=lambda e:(e.lower_win_bound(),e.net_r/(1+e.drawdown_r)), default=None)

def planned_levels(entry, risk, side):
    """Fixed 1:2 planned reward/risk, before execution costs."""
    if side not in (-1,1) or not isfinite(entry) or not isfinite(risk) or risk <= 0:
        raise ValueError("Invalid entry, risk or side")
    return entry-side*risk, entry+side*2*risk

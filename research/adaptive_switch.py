"""Paper research selection only; no order execution."""
from dataclasses import dataclass
from .universal_adaptive_v1 import select_candidate

@dataclass
class SymbolState:
    active: str | None = None
    pending: str | None = None
    confirmations: int = 0
    last_epoch: int = -1

class AdaptiveSwitch:
    def __init__(self, confirmations=3):
        if confirmations < 2:
            raise ValueError("At least two independent evaluations required")
        self.required = confirmations
        self.states = {}

    def evaluate(self, symbol, regime, evidence, epoch, position_open=False):
        """epoch must identify a new completed research evaluation, not a tick.
        Caller must independently validate evidence freshness and split integrity.
        """
        state = self.states.setdefault(symbol, SymbolState())
        if epoch <= state.last_epoch:
            return state.active
        state.last_epoch = epoch
        if position_open:
            state.pending = None
            state.confirmations = 0
            return state.active
        candidate = None if regime in ("weak","uncertain","invalid_data","insufficient_data") else select_candidate(symbol, regime, evidence)
        if candidate is None:
            state.active = state.pending = None
            state.confirmations = 0
            return None
        name = candidate.strategy
        if name == state.active:
            state.pending = None
            state.confirmations = 0
            return name
        state.active = None
        if state.pending != name:
            state.pending = name
            state.confirmations = 1
        else:
            state.confirmations += 1
        if state.confirmations >= self.required:
            state.active = name
            state.pending = None
            state.confirmations = 0
        return state.active

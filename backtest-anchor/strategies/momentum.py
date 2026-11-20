"""动量策略：N 日收益为正且超过阈值则做多。"""
from __future__ import annotations

import pandas as pd

from .base import Strategy


class MomentumStrategy(Strategy):
    name = "momentum"

    def __init__(self, lookback: int = 20, threshold: float = 0.0, **kwargs):
        super().__init__({**kwargs, "lookback": lookback, "threshold": threshold})
        self.lookback = int(lookback)
        self.threshold = float(threshold)

    def generate_signals(self, prices: pd.DataFrame) -> pd.DataFrame:
        ret = prices / prices.shift(self.lookback) - 1.0
        signals = (ret > self.threshold).astype(float)
        return signals.fillna(0.0)

"""均值回归策略：价格对滚动均值的 z-score 偏离反向建仓。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .base import Strategy


class MeanReversionStrategy(Strategy):
    name = "mean_reversion"

    def __init__(self, window: int = 10, entry_z: float = 1.0, **kwargs):
        super().__init__({**kwargs, "window": window, "entry_z": entry_z})
        self.window = int(window)
        self.entry_z = float(entry_z)

    def generate_signals(self, prices: pd.DataFrame) -> pd.DataFrame:
        logp = np.log(prices)
        mean = logp.rolling(self.window).mean()
        std = logp.rolling(self.window).std()
        z = (logp - mean) / std
        signals = pd.DataFrame(0.0, index=prices.index, columns=prices.columns)
        signals[z < -self.entry_z] = 1.0   # 超卖 -> 做多
        signals[z > self.entry_z] = -1.0   # 超买 -> 做空（P0 纯多头组合会忽略）
        return signals.fillna(0.0)

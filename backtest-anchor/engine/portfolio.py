"""组合构建：把多策略信号聚合为组合目标权重。"""
from __future__ import annotations

import pandas as pd


def long_only_equal_weight(signal: pd.DataFrame) -> pd.DataFrame:
    """组合信号 -> 目标权重（纯多头、等权）。

    忽略做空信号（clip 到 0），对每期有正信号的资产等权分配。
    """
    pos = signal.clip(lower=0.0)
    counts = pos.sum(axis=1)
    weights = pos.div(counts.replace(0, 1), axis=0)
    return weights.fillna(0.0)

"""绩效指标计算。所有结果四舍五入到固定精度以保证字节级确定。"""
from __future__ import annotations

import numpy as np
import pandas as pd

PRECISION = 12


def compute_metrics(equity: pd.Series, returns: pd.Series, periods_per_year: int = 252) -> dict:
    n = len(returns)
    total_return = float(equity.iloc[-1] / equity.iloc[0] - 1.0) if len(equity) > 1 else 0.0
    ann_return = float((1.0 + total_return) ** (periods_per_year / n) - 1.0) if n > 0 else 0.0
    ann_vol = float(returns.std(ddof=1) * np.sqrt(periods_per_year)) if n > 1 else 0.0
    sharpe = float(ann_return / ann_vol) if ann_vol > 0 else 0.0
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    max_drawdown = float(drawdown.min()) if len(drawdown) > 0 else 0.0

    return {
        "total_return": round(total_return, PRECISION),
        "annualized_return": round(ann_return, PRECISION),
        "annualized_volatility": round(ann_vol, PRECISION),
        "sharpe_ratio": round(sharpe, PRECISION),
        "max_drawdown": round(max_drawdown, PRECISION),
    }

"""显式交易成本模型。

所有成本以基点（bps）表示，合计为单边交易成本率，写入 config 参与哈希。
"""
from __future__ import annotations


def cost_rate_bps(cost_model: dict) -> float:
    return (
        float(cost_model.get("commission_bps", 0))
        + float(cost_model.get("slippage_bps", 0))
        + float(cost_model.get("spread_bps", 0))
    )


def cost_rate(cost_model: dict) -> float:
    return cost_rate_bps(cost_model) / 10000.0

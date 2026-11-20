"""默认配置与策略构建。

config 是参与哈希的核心对象：任何参数改动都会改变 config_hash，从而被验证器检测到。
"""
from __future__ import annotations

DEFAULT_CONFIG = {
    "strategies": [
        {"name": "momentum", "params": {"lookback": 20, "threshold": 0.0}},
        {"name": "mean_reversion", "params": {"window": 10, "entry_z": 1.0}},
    ],
    "strategy_weights": {"momentum": 0.5, "mean_reversion": 0.5},
    "cost_model": {"commission_bps": 2, "slippage_bps": 2, "spread_bps": 1},
    "rebalance": "daily",
    "periods_per_year": 252,
}


def build_strategies(config: dict):
    """按 config["strategies"] 实例化策略对象（确定性、纯函数）。"""
    from strategies.momentum import MomentumStrategy
    from strategies.mean_reversion import MeanReversionStrategy

    registry = {
        "momentum": MomentumStrategy,
        "mean_reversion": MeanReversionStrategy,
    }
    out = []
    for spec in config["strategies"]:
        cls = registry[spec["name"]]
        out.append(cls(**spec["params"]))
    return out

"""默认配置与策略构建。

config 是参与哈希的核心对象：任何参数改动都会改变 config_hash，从而被验证器检测到。
"""
from __future__ import annotations

from math import isfinite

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


def resolve_config(config: dict) -> dict:
    """Record the effective settings for every option the audit engine supports."""
    if not isinstance(config, dict):
        raise ValueError("backtest configuration must be a JSON object")
    if set(config) - DEFAULT_CONFIG.keys():
        raise ValueError("unknown backtest configuration key")
    effective = DEFAULT_CONFIG | config
    if effective["rebalance"] != "daily":
        raise ValueError("only daily rebalancing is implemented")
    periods = effective["periods_per_year"]
    if type(periods) is not int or periods < 1:
        raise ValueError("periods_per_year must be a positive integer")

    defaults = {spec["name"]: spec["params"] for spec in DEFAULT_CONFIG["strategies"]}
    strategies = []
    for spec in effective["strategies"]:
        if set(spec) - {"name", "params"} or spec.get("name") not in defaults:
            raise ValueError("unknown strategy or strategy field")
        name = spec["name"]
        supplied = spec.get("params", {})
        if set(supplied) - defaults[name].keys():
            raise ValueError(f"unknown {name} parameter")
        parameters = defaults[name] | supplied
        for key, value in parameters.items():
            if type(defaults[name][key]) is int:
                if type(value) is not int or value < 1:
                    raise ValueError(f"{name}.{key} must be a positive integer")
            else:
                parameters[key] = finite_number(value, f"{name}.{key}")
        # Preserve strategy order because the engine sums in this order.
        strategies.append({"name": name, "params": parameters})

    names = {spec["name"] for spec in strategies}
    weights = effective["strategy_weights"]
    if not names or len(names) != len(strategies) or names != set(weights):
        raise ValueError("strategy_weights must name each strategy exactly once")
    weights = {name: finite_number(value, name) for name, value in weights.items()}
    known_costs = DEFAULT_CONFIG["cost_model"]
    costs = effective["cost_model"]
    if set(costs) - known_costs.keys():
        raise ValueError("unknown cost parameter")
    costs = {key: finite_number(value, key) for key, value in (known_costs | costs).items()}
    if any(value < 0 for value in (*weights.values(), *costs.values())):
        raise ValueError("weights and costs must be nonnegative")
    return effective | {"strategies": strategies, "strategy_weights": weights, "cost_model": costs}


def finite_number(value, name: str) -> float:
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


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

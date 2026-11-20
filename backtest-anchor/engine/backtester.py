"""确定性回测引擎：事件驱动、日频再平衡、显式成本。"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .cost import cost_rate
from .metrics import compute_metrics
from .portfolio import long_only_equal_weight

EPS = 1e-12
PRECISION = 12


@dataclass
class BacktestResult:
    equity_curve: pd.DataFrame
    orders: pd.DataFrame
    fills: pd.DataFrame
    trade_log: pd.DataFrame
    metrics: dict


def run_backtest(
    prices: pd.DataFrame,
    strategies,
    strategy_weights: dict,
    cost_model: dict,
    rebalance: str = "daily",
    periods_per_year: int = 252,
) -> BacktestResult:
    # 1. 各策略信号（纯函数，仅用过去数据）
    combined = pd.DataFrame(0.0, index=prices.index, columns=prices.columns)
    for s in strategies:
        w = float(strategy_weights.get(s.name, 0.0))
        combined = combined + w * s.generate_signals(prices)

    # 2. 目标权重（纯多头等权），并前移一期避免前视偏差
    target = long_only_equal_weight(combined)
    held = target.shift(1).fillna(0.0)

    # 3. 收益与换手
    ret = prices.pct_change().fillna(0.0)
    port_ret = (held * ret).sum(axis=1)
    turnover = (target - held).abs().sum(axis=1)
    rate = cost_rate(cost_model)
    port_ret_net = port_ret - turnover * rate

    # 4. 净值曲线
    equity = (1.0 + port_ret_net).cumprod()
    equity.name = "equity"

    # 5. 订单/成交/日志
    orders, fills, trade_log = build_trades(prices, target, held, cost_model)

    # 6. 指标
    metrics = compute_metrics(equity, port_ret_net, periods_per_year)

    equity_curve = pd.DataFrame({"equity": equity, "return": port_ret_net})
    return BacktestResult(equity_curve, orders, fills, trade_log, metrics)


def build_trades(prices: pd.DataFrame, target: pd.DataFrame, held: pd.DataFrame, cost_model: dict):
    """由权重变化构造订单、成交与交易日志（全成交，无部分成交模型）。"""
    rate = cost_rate(cost_model)
    orders, fills, trade_log = [], [], []
    for t in target.index:
        date_str = t.strftime("%Y-%m-%d")
        for a in target.columns:
            delta = float(target.loc[t, a] - held.loc[t, a])
            if abs(delta) > EPS:
                price = float(prices.loc[t, a])
                cost = abs(delta) * rate
                orders.append({
                    "date": date_str,
                    "asset": a,
                    "target_weight": round(float(target.loc[t, a]), PRECISION),
                    "prev_weight": round(float(held.loc[t, a]), PRECISION),
                    "delta_weight": round(delta, PRECISION),
                })
                fills.append({
                    "date": date_str,
                    "asset": a,
                    "executed_weight": round(float(target.loc[t, a]), PRECISION),
                    "delta_weight": round(delta, PRECISION),
                    "price": round(price, PRECISION),
                    "cost": round(cost, PRECISION),
                })
                trade_log.append({
                    "date": date_str,
                    "asset": a,
                    "delta_weight": round(delta, PRECISION),
                    "cost": round(cost, PRECISION),
                })
    return (
        pd.DataFrame(orders),
        pd.DataFrame(fills),
        pd.DataFrame(trade_log),
    )

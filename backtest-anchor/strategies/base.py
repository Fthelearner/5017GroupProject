"""策略抽象基类。

generate_signals 必须是纯函数：输入价格 DataFrame，输出同形状的信号 DataFrame。
信号语义：+1 = 做多, 0 = 空仓, -1 = 做空。P0 组合层为纯多头，会忽略做空信号。
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class Strategy(ABC):
    name: str = "base"

    def __init__(self, params: dict | None = None):
        self.params = dict(params or {})

    @abstractmethod
    def generate_signals(self, prices: pd.DataFrame) -> pd.DataFrame:
        """返回信号 DataFrame（index/columns 与 prices 一致）。"""
        raise NotImplementedError

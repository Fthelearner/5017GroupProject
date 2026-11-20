"""生成合成价格数据集并冻结为 data/prices_v1.csv。

固定随机种子保证生成结果可复现。数据集一旦生成即视为不可变，
旧版本保留以保证历史运行可复现。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

N_ASSETS = 3
N_DAYS = 600
SEED = 42
START_DATE = "2023-01-02"
OUT = Path(__file__).resolve().parent / "prices_v1.csv"


def generate_prices(n_assets: int = N_ASSETS, n_days: int = N_DAYS, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start=START_DATE, periods=n_days)
    assets = [f"ASSET_{i}" for i in range(n_assets)]
    drifts = rng.normal(0.0003, 0.0002, size=n_assets)
    vols = rng.uniform(0.01, 0.03, size=n_assets)
    rets = rng.normal(loc=drifts, scale=vols, size=(n_days, n_assets))
    prices = 100.0 * np.exp(np.cumsum(rets, axis=0))
    df = pd.DataFrame(prices, index=dates, columns=assets)
    df.index.name = "date"
    return df


def main() -> None:
    df = generate_prices()
    df.to_csv(OUT, float_format="%.12f")
    print(f"wrote {OUT} ({df.shape[0]} rows x {df.shape[1]} assets)")


if __name__ == "__main__":
    main()

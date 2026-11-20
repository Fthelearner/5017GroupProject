"""离线回测流水线：数据 -> 回测 -> 输出 -> 运行清单。

用法:
    python run.py --run-id demo-001 --out-dir runs/demo-001

manifest_hash 是确定性身份（不含 run_id/时间戳），相同输入应产生相同哈希。
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import pandas as pd

from config import DEFAULT_CONFIG, build_strategies
from engine.backtester import run_backtest
from manifest.hashing import sha256_file
from manifest.manifest import build_manifest

DATA_CSV = ROOT / "data" / "prices_v1.csv"
REQUIREMENTS = ROOT / "requirements.txt"


def load_prices(path=DATA_CSV) -> pd.DataFrame:
    return pd.read_csv(path, index_col="date", parse_dates=True)


def collect_environment() -> dict:
    deps_hash = sha256_file(REQUIREMENTS) if REQUIREMENTS.exists() else "unknown"
    return {
        "python_version": platform.python_version(),
        "platform": sys.platform,
        "architecture": platform.machine(),
        "dependencies_hash": deps_hash,
    }


def write_outputs(result, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    result.equity_curve.to_csv(out_dir / "equity_curve.csv", float_format="%.12f")
    result.orders.to_csv(out_dir / "orders.csv", index=False, float_format="%.12f")
    result.fills.to_csv(out_dir / "fills.csv", index=False, float_format="%.12f")
    result.trade_log.to_csv(out_dir / "trade_log.csv", index=False, float_format="%.12f")
    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(result.metrics, f, sort_keys=True, indent=2)


def run_offline(config: dict, run_id: str, out_dir, data_dir=None, code_dirs=None) -> dict:
    data_dir = Path(data_dir) if data_dir else ROOT / "data"
    code_dirs = [Path(d) for d in code_dirs] if code_dirs else [
        ROOT / "strategies", ROOT / "engine", ROOT / "manifest",
    ]
    out_dir = Path(out_dir)

    prices = load_prices()
    strategies = build_strategies(config)
    result = run_backtest(
        prices,
        strategies,
        config["strategy_weights"],
        config["cost_model"],
        config.get("rebalance", "daily"),
        config.get("periods_per_year", 252),
    )
    write_outputs(result, out_dir)

    environment = collect_environment()
    created_at = datetime.now(timezone.utc).isoformat()
    manifest = build_manifest(
        run_id, created_at, environment, data_dir, code_dirs, out_dir, config
    )
    manifest_path = out_dir / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, sort_keys=True, indent=2)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="离线回测流水线")
    parser.add_argument("--run-id", default=None, help="运行标识（默认自动生成）")
    parser.add_argument("--out-dir", default=None, help="输出目录")
    args = parser.parse_args()

    run_id = args.run_id or f"run-{uuid.uuid4().hex[:12]}"
    out_dir = args.out_dir or f"runs/{run_id}"

    manifest = run_offline(DEFAULT_CONFIG, run_id, out_dir)
    print(json.dumps(manifest, indent=2))
    print(f"\nmanifest_hash: {manifest['manifest_hash']}")
    print(f"metrics: {json.dumps(manifest['outputs'], indent=2)}")


if __name__ == "__main__":
    main()

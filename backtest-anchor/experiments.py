"""运行多组配置场景，保存 JSON 结果 + 可视化到 results/。

每组场景的 run 包（manifest.json / metrics.json / equity_curve.csv / orders.csv /
fills.csv / trade_log.csv）保存在 results/<name>/，可视化 PNG 保存在 results/figures/，
汇总对比在 results/summary.json，篡改检测示例在 results/tamper_detection.json。

用法:
    python experiments.py
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from config import DEFAULT_CONFIG
from run import run_offline, collect_environment
from verify import verify_integrity

RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
CODE_DIRS = [ROOT / "strategies", ROOT / "engine", ROOT / "manifest"]
DATA_DIR = ROOT / "data"


def _cfg(**overrides) -> dict:
    c = copy.deepcopy(DEFAULT_CONFIG)
    for k, v in overrides.items():
        c[k] = v
    return c


SCENARIOS = {
    "baseline": {
        "description": "基准：动量(20) + 均值回归(10)，各 50%，成本 5bps",
        "title_en": "Baseline: momentum(20) + mean-reversion(10), 50/50, cost 5bps",
        "config": _cfg(),
    },
    "momentum_only": {
        "description": "仅动量策略（lookback 20）",
        "title_en": "Momentum only (lookback 20)",
        "config": _cfg(
            strategies=[{"name": "momentum", "params": {"lookback": 20, "threshold": 0.0}}],
            strategy_weights={"momentum": 1.0},
        ),
    },
    "mean_reversion_only": {
        "description": "仅均值回归策略（window 10, z=1.0）",
        "title_en": "Mean-reversion only (window 10, z=1.0)",
        "config": _cfg(
            strategies=[{"name": "mean_reversion", "params": {"window": 10, "entry_z": 1.0}}],
            strategy_weights={"mean_reversion": 1.0},
        ),
    },
    "fast_momentum": {
        "description": "短窗口动量（lookback 10）+ 均值回归",
        "title_en": "Fast momentum (lookback 10) + mean-reversion",
        "config": _cfg(
            strategies=[
                {"name": "momentum", "params": {"lookback": 10, "threshold": 0.0}},
                {"name": "mean_reversion", "params": {"window": 10, "entry_z": 1.0}},
            ],
        ),
    },
    "high_cost": {
        "description": "高交易成本（20bps vs 基准 5bps）",
        "title_en": "High transaction cost (20bps vs 5bps)",
        "config": _cfg(cost_model={"commission_bps": 8, "slippage_bps": 8, "spread_bps": 4}),
    },
}


def plot_equity(csv_path: Path, png_path: Path, title: str) -> None:
    df = pd.read_csv(csv_path, index_col="date", parse_dates=True)
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(df.index, df["equity"], label="equity", color="#2563eb", linewidth=1.4)
    ax.set_title(title)
    ax.set_ylabel("equity (start = 1.0)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(png_path, dpi=120)
    plt.close(fig)


def plot_comparison(scenario_names: list[str]) -> None:
    fig, ax = plt.subplots(figsize=(10, 5))
    for name in scenario_names:
        csv = RESULTS / name / "equity_curve.csv"
        df = pd.read_csv(csv, index_col="date", parse_dates=True)
        ax.plot(df.index, df["equity"], label=name, linewidth=1.5)
    ax.set_title("Equity curves across scenarios")
    ax.set_ylabel("equity (start = 1.0)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "equity_curves_comparison.png", dpi=120)
    plt.close(fig)


def main() -> None:
    if RESULTS.exists():
        shutil.rmtree(RESULTS)
    RESULTS.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)

    environment = collect_environment()
    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scenarios": [],
    }

    for name, spec in SCENARIOS.items():
        out_dir = RESULTS / name
        manifest = run_offline(spec["config"], name, out_dir, DATA_DIR, CODE_DIRS)
        plot_equity(out_dir / "equity_curve.csv", FIGURES / f"{name}_equity.png",
                    spec["title_en"])

        with open(out_dir / "metrics.json", encoding="utf-8") as f:
            metrics = json.load(f)

        summary["scenarios"].append({
            "name": name,
            "description": spec["description"],
            "metrics": metrics,
            "manifest_hash": manifest["manifest_hash"],
        })
        print(f"[ok] {name:<22} sharpe={metrics['sharpe_ratio']:<8} "
              f"maxDD={metrics['max_drawdown']:<8} hash={manifest['manifest_hash'][:16]}...")

    plot_comparison(list(SCENARIOS.keys()))

    # 篡改检测演示：以 baseline 为例，改 lookback 20 -> 21
    tampered = copy.deepcopy(DEFAULT_CONFIG)
    tampered["strategies"][0]["params"]["lookback"] = 21
    r = verify_integrity(tampered, RESULTS / "baseline", DATA_DIR, CODE_DIRS, environment)
    tamper_result = {
        "description": "篡改 baseline 的动量 lookback: 20 -> 21",
        "detected_changes": r["changes"],
        "original_manifest_hash": r["manifest"]["manifest_hash"],
        "tampered_recomputed_hash": r["recomputed_hash"],
        "hash_matches": r["hash_matches"],
    }
    summary["tamper_detection"] = tamper_result
    with open(RESULTS / "tamper_detection.json", "w", encoding="utf-8") as f:
        json.dump(tamper_result, f, ensure_ascii=False, indent=2)

    with open(RESULTS / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("\n[ok] tamper_detection ->", tamper_result["detected_changes"])
    print(f"[ok] summary 已写入 {RESULTS / 'summary.json'}")


if __name__ == "__main__":
    main()

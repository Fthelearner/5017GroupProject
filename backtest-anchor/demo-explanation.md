# Demo 说明：功能、链路与结果解读

> 配套：[README.md](README.md) ｜ [design-document.md](../design-document.md) ｜ [roadmap.md](../roadmap.md)
> 结果目录：`results/`（由 `python experiments.py` 生成）

---

## 1. 这个 Demo 是什么

我们做的是一个**「区块链锚定的多策略组合回测与执行框架」**（MSBD5017 Trade 轨道）。

它解决的核心问题是：传统回测结果**不可复现、不可信**。别人没法确认你报告的数字，是用
哪份数据、哪段代码、哪组参数算出来的；也没法确认中间有没有被人改过。

我们的做法是：把每次回测的完整上下文（**数据 + 代码 + 参数 + 输出**）用 SHA-256 哈希打包成
一份 `manifest.json`，再把这份清单的哈希**锚定到区块链上**。之后任何人都能重算哈希、核对链上
记录，从而**独立复现结果、并检测任何改动**。

---

## 2. 功能清单

| 功能 | 说明 | 入口 |
|------|------|------|
| 合成数据生成 | 冻结的版本化价格数据（3 资产 × 600 日） | `data/generate_data.py` |
| 多策略回测 | 动量 + 均值回归两个策略，可组合 | `strategies/`、`engine/` |
| 绩效指标 | Sharpe、最大回撤、年化收益/波动、总收益 | `engine/metrics.py` |
| 运行清单 | 规范化序列化 + 各组件哈希 + manifest_hash | `manifest/` |
| 链上锚定 | Solidity 合约 `ManifestRegistry` 存哈希 | `contracts/`、`chain/` |
| 验证/篡改检测 | 重算哈希、定位被改组件、核对链上 | `verify.py` |
| 多场景实验 | 跑多组配置，产出 JSON + 图 | `experiments.py` |
| 一键演示 | 完整故事一条命令 | `demo.py` |

---

## 3. 完整链路

```mermaid
flowchart LR
    D[版本化数据] --> E[回测引擎]
    C[策略 + 组合 + 成本配置] --> E
    E --> O[订单/成交/日志/净值/指标]
    D --> M[清单生成器]
    C --> M
    E --> M
    O --> M
    M --> H[manifest_hash = SHA-256]
    H --> SC[ManifestRegistry 合约]
    H --> V[验证器: 重算哈希 + 核对链上]
    V --> R[PASS / FAIL + 定位改动]
```

**关键点**：`manifest_hash` 只覆盖**确定性内容**（data/code/config/outputs/environment），
**不含** `run_id` 和生成时间。因此——

> 相同输入 → 相同哈希；任何一处改动 → 哈希必然改变。

这是"可复现"与"可检测篡改"的根基。

---

## 4. 结果解读（结合一组例子）

### 4.1 基准场景（baseline）完整走一遍

配置：动量（回看 20 日）+ 均值回归（窗口 10 日，z 阈值 1.0），各 50% 权重，交易成本 5bps。

回测得到（见 `results/baseline/metrics.json`）：

| 指标 | 值 |
|------|-----|
| 总收益 | +10.05% |
| 年化收益 | +4.10% |
| 年化波动 | 28.05% |
| Sharpe 比率 | 0.146 |
| 最大回撤 | -22.70% |

同时生成了一份 `results/baseline/manifest.json`，其核心字段：

```json
{
  "run_id": "baseline",
  "data":   { "hash": "a3f…" },          // 数据指纹
  "code":   { "hash": "7c1…" },          // 代码指纹
  "config_hash": "49fa…",                // 参数指纹
  "outputs": { "metrics.json": "b8d3…", "trade_log.csv": "4408…", … },
  "manifest_hash": "3cd1ff832b28367ad3478b40a27a3abeaa46d8284ab8e075c0d47ee1c393fa07"
}
```

`manifest_hash = 3cd1ff83…` 就是这一整套"数据+代码+参数+输出"的**唯一指纹**。它被写进了
链上合约 `ManifestRegistry`（`results/` 之外的运行时通过 `python -m cli.anchor` 完成）。

### 4.2 多组配置对比

我们用 `experiments.py` 跑了 5 组不同配置，结果汇总在 `results/summary.json`，
净值曲线对比图在 `results/figures/equity_curves_comparison.png`：

| 场景 | 配置差异 | Sharpe | 总收益 | 最大回撤 |
|------|----------|--------|--------|----------|
| baseline | 动量+均值回归 50/50，成本 5bps | 0.146 | +10.05% | -22.70% |
| momentum_only | 仅动量 | -0.507 | -30.53% | -41.32% |
| mean_reversion_only | 仅均值回归 | 0.295 | +18.79% | -23.95% |
| fast_momentum | 动量回看 10 日（更快） | -0.041 | -2.65% | -27.80% |
| high_cost | 成本 20bps（贵 4 倍） | -0.664 | -38.28% | -44.27% |

### 4.3 这些结果说明了什么

1. **每个配置都有唯一指纹**：上表每一行都对应一个不同的 `manifest_hash`（见 summary.json）。
   这意味着"我跑的是哪个版本"可以被**精确定位和审计**，而不是一句含糊的"大概用了动量策略"。

2. **参数/策略确实影响结果**：同样的引擎，换策略或参数后 Sharpe 从 -0.66 到 +0.29 不等。
   说明引擎在**真实地做回测**，而不是输出固定数字。这是后续做策略研究的基础。

3. **交易成本不可忽略**：把成本从 5bps 提到 20bps，Sharpe 从 0.146 跌到 -0.664。
   这印证了 proposal 里强调的"显式交易成本假设"——不写清楚成本，回测结果会严重失真。

4. **框架能客观比较策略**：在这份合成数据上均值回归（0.295）优于动量（-0.507）。
   注意：这**不构成投资结论**（合成数据 + 未调参），而是证明框架具备"可复现地比较策略"的
   能力——这与 proposal 中"策略盈利能力是独立研究议题"的边界一致。

### 4.4 篡改检测（本项目的核心价值）

`results/tamper_detection.json` 记录了一个实验：把 baseline 的动量回看从 20 改成 21（只改一个数）：

```json
{
  "detected_changes": ["config"],
  "original_manifest_hash": "3cd1ff832b28367ad3478b40a27a3abeaa46d8284ab8e075c0d47ee1c393fa07",
  "tampered_recomputed_hash": "041665d42e48826a7018153cc7d2a95dd782dc3dbde1695676a72c0eba9ef581",
  "hash_matches": false
}
```

结果：
- 验证器**精确定位**到被改的是 `config`（还能进一步定位到 `data`、`code`、`output:<具体文件>`）。
- 重算出的哈希 `0416…` 与原哈希 `3cd1…` **不一致**。

换句话说：**任何人改动数据、参数、代码或结果日志，都无法逃过验证器——链上锚定的哈希
会让改动立刻暴露。** 这就是区块链给回测系统带来的"可信度"。

---

## 5. 一句话总结

> 我们的框架把"回测结果"变成"可审计、可复现、不可篡改的证据"：
> 每个结果都绑定一个唯一的 `manifest_hash`，该哈希锚定在链上；
> 换参数会改变哈希，篡改会被精确定位，而相同输入永远得到相同结果。

## 6. 如何复现

```bash
pip install -r requirements.txt
python data/generate_data.py   # 生成数据（一次）
python experiments.py          # 跑 5 组场景 + 篡改检测，产出 results/
python demo.py                 # 一键演示完整故事
python -m cli.anchor --run-id demo-001   # 回测 + 上链锚定
```

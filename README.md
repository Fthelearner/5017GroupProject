# MSBD5017 课程项目：区块链锚定的多策略组合回测与执行框架

> **轨道**：Trade
> **题目**：Blockchain-Anchored Multi-Strategy Portfolio Back-testing & Execution Framework
> **小组成员**：CHEN, Yongfan; LI, Linglang; WU, Biyang

本项目构建一个多策略组合回测引擎，将每次回测的完整上下文（数据、代码、参数、输出）通过 SHA-256
提交为运行清单，并把清单哈希锚定到链上 Solidity 注册合约，实现**可复现、可审计、不可篡改**的回测验证。

## 目录结构

```
5017pj/
├── materials/
│   ├── proposal/                     # 课程要求 + 项目提案
│   │   ├── MSBD5017 Project Tracks - Data - Trade - Token.docx
│   │   └── proposal.docx
│   ├── schedule/                     # 设计文档 + 执行计划
│   │   ├── design-document.md        # 详细设计文档
│   │   └── roadmap.md                # 时间线与三人分工
│   └── midterm/                      # 中期汇报
│       └── midterm-report.md         # 中期报告
└── backtest-anchor/                  # 代码与实验
    ├── README.md                     # 代码说明与快速开始
    ├── demo-explanation.md           # Demo 功能与链路说明
    ├── results/                      # 实验结果（JSON + 可视化）
    │   └── results_analysis.md       # 各组结果的意义解读
    ├── engine/  strategies/  data/   # 回测引擎 / 策略 / 数据
    ├── manifest/  contracts/  chain/ # 清单哈希 / 合约 / 链上交互
    └── ...
```

## 快速导航

| 想看什么 | 去哪里 |
|----------|--------|
| 项目提案与研究问题 | [materials/proposal/proposal.docx](materials/proposal/proposal.docx) |
| 系统详细设计 | [materials/schedule/design-document.md](materials/schedule/design-document.md) |
| 时间线与分工 | [materials/schedule/roadmap.md](materials/schedule/roadmap.md) |
| 中期报告 | [materials/midterm/midterm-report.md](materials/midterm/midterm-report.md) |
| 代码快速开始 | [backtest-anchor/README.md](backtest-anchor/README.md) |
| Demo 功能与链路 | [backtest-anchor/demo-explanation.md](backtest-anchor/demo-explanation.md) |
| 实验结果解读 | [backtest-anchor/results/results_analysis.md](backtest-anchor/results/results_analysis.md) |

## 运行 Demo

```bash
cd backtest-anchor
pip install -r requirements.txt
python data/generate_data.py     # 生成数据（一次）
python demo.py                   # 一键演示：回测 → 上链 → 篡改检测 → 验证
python experiments.py            # 跑 5 组场景 + 篡改检测，产出 results/
```

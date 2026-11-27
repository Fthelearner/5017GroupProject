# Blockchain-Anchored Multi-Strategy Portfolio Backtesting

**MSBD5017 Trade Track**

**Team members** CHEN, Yongfan · LI, Linglang · WU, Biyang

The project lets third-party auditors reproduce a reported strategy backtest. The publisher seals the market data, effective configuration, source files, runtime and outputs in a run bundle. The auditor checks a digest obtained from an independently retained SQLite checkpoint or a verified on-chain Merkle batch, then reruns the calculation using a trusted checkout.

The evaluation uses frozen Coinbase market data and a fixed parameter grid with a separate holdout window. It measures tamper detection, independent replay, and the costs of append-only logging, individual on-chain commitments, and batch commitments. [Evaluation and raw measurements](backtest-anchor/audit-results/README.md)

## Repository Structure

```text
materials/
  proposal/             Course requirements and proposal
  schedule/             System design and project roadmap
  midterm/              Midterm report
backtest-anchor/
  engine/               Backtest engine
  strategies/           Momentum and mean-reversion strategies
  data/                 Frozen synthetic fixture
  market_data/          Frozen Coinbase fixture and provenance
  manifest/             Manifest serialization and hashing
  contracts/            Solidity registries
  chain/                Deployment and receipt verification
  cli/                  Run publishing and audit commands
  tests/                Regression and adversarial checks
  audit-results/        Audit evaluation and raw measurements
  results/              Original synthetic experiments
```

## Quick Start

```bash
cd backtest-anchor
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python market_study.py --out runs/market-study
python -m unittest discover -s tests -v
```

The demo records eight market-data trials. It commits the ordered batch on a local EVM, checks each proof and rerun, then records an attestation from a separate account. [Setup, deployment, and testing](backtest-anchor/README.md)

## Project Documents

| Document | Description |
| --- | --- |
| [Proposal](materials/proposal/proposal.docx) | Research question and project scope |
| [System design](materials/schedule/design-document.md) | Original design |
| [Roadmap](materials/schedule/roadmap.md) | Milestones and team workstreams |
| [Midterm report](materials/midterm/midterm-report.md) | Midterm implementation and results |
| [CLI runbook](backtest-anchor/README.md) | Setup, independent reruns, and batch verification |
| [Audit evaluation](backtest-anchor/audit-results/README.md) | Real-market study, adversarial cases, and benchmarks |
| [Original demo](backtest-anchor/demo-explanation.md) | Synthetic-data demonstration |
| [Synthetic results](backtest-anchor/results/results_analysis.md) | Original scenario analysis |

# Independent backtest audit evaluation

The audit starts with independently retained evidence and an executable run package. The auditor checks the committed bytes, reruns the declared inputs using a trusted copy of the engine, and compares the equity curve, orders, fills, trade log and metrics. The experiment compares three ways to bind each published result to its evidence.

## Real-market trial

We froze 182 UTC daily closes for BTC-USD and ETH-USD from Coinbase Exchange, January 1 through June 30, 2024. The frozen CSV has SHA-256 `525e3259d7d4490ea74976d80f9e37148a61878b774755e54399b4d1371c7460`. The case uses the existing long-only momentum and mean-reversion engine at equal strategy weights, a simulated 5 bps turnover cost, 365 periods per year and fresh warm-up at each window. [Dataset and provenance](../market_data/coinbase_btc_eth_2024h1.json) · [Coinbase candle specification](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles)

The demonstration writes the plan before its trials. It selects the highest January–March engine score from lookbacks 5, 10, 20 and 40 before running April–June. It publishes every planned result, including the weaker variants. The score is the engine's annualized return divided by annualized volatility. [Retained trial plan](market-study-plan.json) · [Trial results](market-study.json)

| Momentum lookback | Jan–Mar return | Jan–Mar score | Apr–Jun return | Apr–Jun score |
| ---: | ---: | ---: | ---: | ---: |
| 5 | -4.97% | -0.382 | 4.41% | 0.387 |
| 10 | -5.73% | -0.452 | 5.80% | 0.579 |
| 20 | 4.35% | 0.421 | 2.57% | 0.307 |
| 40 | 3.42% | 0.323 | -5.38% | -0.638 |

The selection rule picked **20 days**. Its score moved from 0.421 to 0.307, and it ranked 3 of four in the second window. The published cohort exposes this ranking change and the negative trials. The audit rejected a cohort missing one planned run. In deployment, an independent party must retain the plan before the experiment to substantiate pre-registration. Completeness is relative to that retained plan and the recorded runs.

The study checked 8 committed digests and regenerated all 5 outputs per trial. A separate checkout and a fresh CPython 3.13.7 environment also reproduced all five output hashes for the full 182-day case. CPython 3.14.0 reproduced the same five files and reported a Python version change with exit code 2. [Cross-process replay evidence](cli-integration.json)

## Adversarial cases

Across the four run-content cases below, the shared verifier detected all four. The SQLite witness rejected 2 of 2 committed-history replacements or truncations. A rebuilt log verified against a checkpoint supplied by its own writer, which demonstrates the need for an independent witness. The chain verifier rejected 5 of 5 wrong-context or block substitutions and the Merkle check rejected 5 of 5 modified membership proofs. Run it with `python -m unittest discover -s tests -v`.

| Case | Verified outcome |
| --- | --- |
| One trade-log cell changes while the rest of the bundle is intact | The verifier identifies `outputs/trade_log.csv`. |
| The recorded momentum lookback changes | The verifier identifies `inputs/config.json`. |
| A producer seals output calculated with a different lookback than declared | File and manifest hashes can agree with the published digest. The independent rerun reports `output_mismatch`. |
| Strategy code changes, including a resealed code snapshot | The verifier identifies the changed source, or reports `source_mismatch` against the auditor's trusted checkout. |
| Interpreter version changes | The auditor reruns and reports `environment_drift` when the five artifact hashes match. |
| A proof is presented to a different chain, registry or publisher | The chain verifier rejects it. A fresh local chain with the same chain ID and registry address also fails the receipt and context checks. |
| Committed history is replaced, truncated or reordered | An independent SQLite checkpoint rejects a replaced or shortened prefix. The Merkle root and leaf count bind order and membership. |
| Planned trial is omitted | The retained trial plan rejects the incomplete cohort. |

## Benchmark

Each workload used the same frozen snapshots and strategy settings across methods. Every run had a distinct ID and sealed manifest. Three repetitions per size ran on macOS arm64, CPython 3.13.7, SQLite 3.53.0 and Py-EVM Prague with optimized Solidity 0.8.20. The values are medians. Commit timing starts with prepared bundles and ends at a durable SQLite commit or an EVM receipt. Verification covers the entire commitment list. The batch verifier recomputes the ordered root and checks one receipt for the full list. Build and independent rerun times cover all runs. [Raw measurements](benchmark.json)

| Runs | Bundle build ms | Independent rerun ms | SQLite commit / verify ms | Single-run commit / verify ms | Batch commit / verify ms |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 30.8 | 27.4 | 0.58 / 0.15 | 12.90 / 2.52 | 12.43 / 3.10 |
| 16 | 475.9 | 437.7 | 0.55 / 0.18 | 205.44 / 39.08 | 12.47 / 3.15 |
| 64 | 1,901.5 | 1,780.7 | 0.69 / 0.25 | 856.80 / 162.00 | 13.25 / 3.19 |

The EVM timings are local execution measurements. Public confirmation adds propagation, block inclusion and finality. Batch publication also adds the time spent waiting for the batch to fill. A release policy can balance the wait against fee savings.

| Runs | Shared bundle bytes | SQLite DB + witness bytes | Single-run state bytes | Batch state + index bytes | One batch proof bytes |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 62,699 | 12,288 + 85 | 128 | 32 + 589 | 609 |
| 16 | 1,003,184 | 12,288 + 86 | 2,048 | 32 + 1,596 | 878 |
| 64 | 4,012,736 | 36,864 + 86 | 8,192 | 32 + 4,812 | 1,012 |

State bytes count occupied Solidity storage slots. The legacy layout uses four slots per short run ID and storage reference. The batch uses one packed slot. Event payloads add 320 bytes per single-run transaction or 128 bytes per batch. SQLite bytes are the post-commit database file plus the compact checkpoint. The batch index holds all ordered digests. An auditor checking one run can use the compact proof.

| Runs | Single tx count | Single total gas | Batch tx count | Batch total gas | Gas saved |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 117,208 | 1 | 46,611 | 60.23% |
| 16 | 16 | 1,875,316 | 1 | 46,611 | 97.51% |
| 64 | 64 | 7,501,216 | 1 | 46,611 | 99.38% |

SQLite incurred zero gas and requires an operator to host the database and distribute checkpoints. Deployment is paid once per registry and excluded from the rows above. Measured deployments used 515,675 gas for the legacy registry and 332,054 for the batch registry. The single-run baseline includes the legacy run ID and storage reference, so batching and the narrower storage layout both contribute to the savings.

## Layer 2 fee comparison

We priced the local receipt gas against Ethereum block **26,505,796** and Base block **62,915,772** on November 27, 2026 UTC. The Ethereum quote applies the block base fee and the RPC tip quote. The Base quote includes execution, the L1 data fee estimated by `GasPriceOracle.getL1Fee` on representative unsigned transactions, and the oracle's operator fee. These are read-only fee estimates for the measured workload. [Recorded quotes](fee-quotes.json) · [Ethereum gas](https://ethereum.org/developers/docs/gas/) · [Base network fees](https://docs.base.org/specifications/transactions/network-fees)

| Runs | Ethereum single μETH | Ethereum batch μETH | Base single μETH | Base batch μETH |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 9.7441 | 3.8750 | 0.7041 | 0.2804 |
| 16 | 155.9041 | 3.8750 | 11.2648 | 0.2804 |
| 64 | 623.6126 | 3.8750 | 45.0589 | 0.2804 |

For 64 runs, Base reduced the quoted batch fee by **92.76%** versus the Ethereum batch. With the measured gas and the Base quote held fixed, the batch breaks even at an Ethereum execution price of 0.006015 gwei. Network conditions, inclusion, transaction serialization and oracle settings can change these estimates. Base's inclusion and L1-batch finality are separate stages. [Base finality](https://docs.base.org/specifications/transactions/transaction-finality)

## Trust and operating implications

| Evidence | Enforcement and trust assumptions |
| --- | --- |
| SQLite append-only log | A single writer commits rows atomically. SQL triggers reject ordinary updates and deletes. An auditor-held count and head detect subsequent rewriting of the witnessed history. The operator controls availability and can withhold new runs. |
| Ethereum registry | The auditor pins the chain, registry and publisher, and checks the canonical receipt and optionally its finality. Security depends on the selected chain, registry behavior and the auditor's view of chain state. Run bundles remain off-chain. |
| Base registry | The same commitment contract fits the EVM interface. The quote includes L1 data costs and the audit depends on Base sequencing, its settlement on Ethereum and the selected finality policy. |

The local study used separate publisher and auditor addresses. After the auditor verified all trial digests and reruns, its attestation cost 49,217 gas. The registry blocks self-attestation. A sponsor could read the attestation for an approved auditor and a specific publisher and root before releasing escrow. The value of the attestation depends on the auditor's independence and the verification it performed.

The evidence covers the disclosed inputs, declared experiment and reproducibility of outputs. Market-source authenticity depends on the exchange and its frozen snapshot. Investment claims require wider market coverage and a separate study design.

## Reproduction

Follow the [CLI runbook](../README.md). The 26 regression tests, independent Anvil 1.4.4 exchange of proofs, and three benchmark sizes ran against the local revision. The original synthetic pipeline reproduced its five baseline output hashes. The historical v1 checked-in artifacts carry Windows CRLF hashes. In a temporary copy with those line endings, all five v1 archived manifests verified.

# Backtest Anchor

The publisher seals the exact prices, configuration, engine source, runtime, and five outputs for each run. The auditor obtains the expected digest from an independently retained log checkpoint or a verified on-chain commitment. The auditor uses a trusted checkout to rerun the calculation and compares the SHA-256 hash of each output. [Evaluation and raw measurements](audit-results/README.md)

## Setup

Run the commands from `backtest-anchor/`. The project was tested with CPython 3.13.7 and 3.14.0.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Run packaging and independent replay use the four pinned packages in `requirements-replay.txt`. The first contract compilation downloads Solidity 0.8.20. To install the compiler in the project directory, run the following commands.

```bash
mkdir -p .solcx
export SOLCX_BINARY_PATH="$PWD/.solcx"
python -c "import solcx; solcx.install_solc('0.8.20')"
```

## Publish and Rerun Independently

```bash
python -m cli.audit run runs/market-01 --market
python -m cli.audit run runs/synthetic-01
python -m cli.audit log-append runs/audit.sqlite3 runs/market-01 runs/synthetic-01 > runs/witness-01.json
```

`--market` uses 182 frozen UTC daily closes for BTC-USD and ETH-USD from January through June 2024 and sets 365 periods per year. A run uses the original synthetic prices by default. Use `--data` to supply a CSV with a `date` column and one price column per asset. Use `--config` to supply JSON strategy settings. The run bundle records the effective configuration with defaults applied. The engine supports daily rebalancing. Dates must be unique and increasing, and prices must be positive and finite.

The auditor retains `witness-01.json` independently, receives the run bundle and database, and runs the following commands from a trusted checkout in a separate environment. This example uses the same relative paths for the received files.

```bash
python -m cli.audit log-check runs/audit.sqlite3 runs/witness-01.json > runs/verified-01.json
MARKET_DIGEST=$(python -c 'import json; print(json.load(open("runs/verified-01.json"))["manifest_hashes"][0])')
python -m cli.audit rerun runs/market-01 --expect "$MARKET_DIGEST"
```

- Exit 0 with `exact` indicates that the environment and all five outputs match.
- Exit 2 with `environment_drift` indicates that all outputs match and lists the environment differences.
- Exit 1 identifies an artifact, commitment, source, or execution failure.

The auditor executes the engine from the trusted checkout and checks it against the bundle's `source/` snapshot. Git checks out the source and frozen market data with LF line endings. The manifest digest binds the run ID, declared timestamp, data provenance, runtime package versions, and file inventory. The publisher declares the bundle timestamp. The block containing the commitment supplies the on-chain timestamp. A SQLite checkpoint contains the entry count and hash-chain head. Later appends leave the witnessed prefix verifiable.

## Commit a Batch On Chain

The market study uses local Py-EVM. It records a trial plan, runs four selection-period and four holdout configurations, commits one Merkle root, and replays each run before recording an independent attestation.

```bash
python market_study.py --out runs/market-study
```

To verify a batch across processes, start a local Anvil node in a separate terminal with `anvil --host 127.0.0.1`. The first batch deploys a registry. A subsequent batch can reuse that deployment with `--registry`.

```bash
python -m cli.audit batch-commit runs/market-01 runs/synthetic-01 --rpc http://127.0.0.1:8545 > runs/batch-01.json
python -m cli.audit batch-proof runs/batch-01.json runs/market-01 > runs/market-proof.json
```

Provide the auditor with an independently approved chain ID, registry address, and publisher address. The local demo reads the addresses from the deployment output. On an RPC provider that supports the finalized block tag, add `--finalized` to require that the commitment block has finalized.

```bash
AUDIT_REGISTRY=$(python -c 'import json; print(json.load(open("runs/batch-01.json"))["commitment"]["registry"])')
AUDIT_PUBLISHER=$(python -c 'import json; print(json.load(open("runs/batch-01.json"))["commitment"]["publisher"])')
python -m cli.audit batch-check runs/market-proof.json --rpc http://127.0.0.1:8545 \
  --chain-id 31337 --registry "$AUDIT_REGISTRY" --publisher "$AUDIT_PUBLISHER" > runs/chain-verified.json
CHAIN_DIGEST=$(python -c 'import json; print(json.load(open("runs/chain-verified.json"))["manifest_hash"])')
python -m cli.audit rerun runs/market-01 --expect "$CHAIN_DIGEST"
```

## Tests and Benchmarks

```bash
python -m unittest discover -s tests -v
python benchmark.py --sizes 1 16 64 --repeats 3 --out runs/benchmark.json
python fee_quote.py runs/benchmark.json --out runs/fee-quotes.json
```

The benchmark compares the three commitment methods on matching bundles. It records bundle generation and replay time, commitment and verification time, storage, and gas. The fee script uses public RPC reads to estimate fees from the current Ethereum and Base rates and Base's gas oracle. It prices representative synthetic transaction payloads. [Coinbase candles](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles) · [Base network fees](https://docs.base.org/specifications/transactions/network-fees)

Run the original synthetic-data demo with `python demo.py`. [Original scenario analysis](results/results_analysis.md)

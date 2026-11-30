"""Measure full-workload audit cost on SQLite and a local Prague EVM."""
from __future__ import annotations

import argparse
import json
import platform
import sqlite3
import tempfile
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter

from audit_bundle import build_bundle, rerun_bundle, runtime_identity, write_json
from audit_log import append_manifests, verify_checkpoint
from chain.batches import check_proof, commit_batch, deploy_registry
from chain.chain import SOLC_VERSION, anchor, deploy, get_anchor, local_web3
from market_data.fetch_coinbase import PRICES, PROVENANCE
from manifest.canonical import canonical_json
from merkle import MerkleBatch


def timed(function, *args, **kwargs):
    start = perf_counter()
    result = function(*args, **kwargs)
    return result, (perf_counter() - start) * 1_000


def event_bytes(receipts) -> int:
    return sum(
        len(event["data"]) + sum(len(topic) for topic in event["topics"])
        for receipt in receipts for event in receipt.logs
    )


def single_anchor_workload(w3, registry, publisher, manifests):
    receipts = []
    for manifest in manifests:
        run_id = manifest["run_id"]
        _, receipt = anchor(
            w3, registry, manifest["manifest_hash"], run_id, f"runs/{run_id}", publisher, gas=200_000
        )
        receipts.append(receipt)
    return receipts


def verify_single_anchors(w3, registry, publisher, manifests):
    for manifest in manifests:
        actual, _, name, ref = get_anchor(w3, registry, manifest["manifest_hash"])
        run_id = manifest["run_id"]
        if (actual, name, ref) != (publisher, run_id, f"runs/{run_id}"):
            raise RuntimeError(f"wrong single anchor for {run_id}")


def batch_workload(w3, registry, publisher, hashes):
    batch = MerkleBatch(hashes)
    commitment, receipt = commit_batch(w3, registry, batch, publisher, gas=200_000)
    return {"manifest_hashes": batch.digests, "commitment": commitment}, receipt


def verify_batch_index(w3, registry, publisher, index, hashes):
    batch = MerkleBatch(index["manifest_hashes"])
    commitment = index["commitment"]
    if batch.root != commitment["root"] or batch.digests != tuple(hashes):
        raise RuntimeError("batch index disagrees with the expected workload")
    proof = batch.proof(batch.digests[0]) | {"commitment": commitment}
    check_proof(w3, registry, proof, w3.eth.chain_id, publisher)
    return proof


def measure(count: int, provenance: dict) -> dict:
    with tempfile.TemporaryDirectory(prefix="audit-benchmark-") as temp:
        base = Path(temp)
        paths = [base / f"bench-{index:04d}" for index in range(count)]
        start = perf_counter()
        manifests = [
            build_bundle(path, path.name, {"periods_per_year": 365}, PRICES, provenance)
            for path in paths
        ]
        build_ms = (perf_counter() - start) * 1_000
        hashes = [manifest["manifest_hash"] for manifest in manifests]
        bundle_bytes = sum(file.stat().st_size for path in paths for file in path.rglob("*") if file.is_file())

        start = perf_counter()
        for path, digest in zip(paths, hashes, strict=True):
            report = rerun_bundle(path, digest)
            if report["status"] != "exact":
                raise RuntimeError(f"benchmark rerun failed for {path.name}")
        rerun_ms = (perf_counter() - start) * 1_000

        log = base / "audit.sqlite3"
        checkpoint, log_write = timed(append_manifests, log, hashes)
        prefix, log_verify = timed(verify_checkpoint, log, checkpoint)
        if prefix != hashes:
            raise RuntimeError("retained log checkpoint does not cover the workload")

        w3 = local_web3()
        publisher = w3.eth.accounts[0]
        single, single_deploy = deploy(w3, publisher)
        registry, batch_deploy = deploy_registry(w3, publisher)
        receipts, single_write = timed(single_anchor_workload, w3, single, publisher, manifests)
        _, single_verify = timed(verify_single_anchors, w3, single, publisher, manifests)
        (index, receipt), batch_write = timed(batch_workload, w3, registry, publisher, hashes)
        proof, batch_verify = timed(verify_batch_index, w3, registry, publisher, index, hashes)
        return {
            "bundle_build_ms": build_ms,
            "independent_rerun_ms": rerun_ms,
            "bundle_bytes": bundle_bytes,
            "runs_verified": count,
            "append_only": {
                "commit_ms": log_write,
                "verify_ms": log_verify,
                "database_bytes": log.stat().st_size,
                "witness_bytes": len(canonical_json(checkpoint)),
            },
            "single_transaction_per_run": {
                "commit_ms": single_write,
                "verify_ms": single_verify,
                "transaction_count": len(receipts),
                "execution_gas": sum(item.gasUsed for item in receipts),
                "deployment_gas": single_deploy.gasUsed,
                "logical_state_bytes": 128 * count,  # Four slots per short-ID legacy record.
                "event_payload_bytes": event_bytes(receipts),
            },
            "batch": {
                "commit_ms": batch_write,
                "verify_ms": batch_verify,
                "transaction_count": 1,
                "execution_gas": receipt.gasUsed,
                "deployment_gas": batch_deploy.gasUsed,
                "logical_state_bytes": 32,  # Leaf count and timestamp share one slot.
                "event_payload_bytes": event_bytes([receipt]),
                "index_bytes": len(canonical_json(index)),
                "one_proof_bytes": len(canonical_json(proof)),
            },
        }


def medians(samples: list[dict]) -> dict:
    return {
        key: medians([sample[key] for sample in samples]) if isinstance(value, dict)
        else median(sample[key] for sample in samples)
        for key, value in samples[0].items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 16, 64])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 1 or any(not 1 <= count < 2**32 for count in args.sizes):
        parser.error("positive repetitions and workload sizes in [1, 2**32) are required")
    if args.out.exists():
        parser.error("--out already exists")

    provenance = json.loads(PROVENANCE.read_bytes())
    data = {
        "measured_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": runtime_identity() | {
            "mac_or_kernel_release": platform.release(),
            "sqlite": sqlite3.sqlite_version,
            "eth_tester": version("eth-tester"),
            "py_evm": version("py-evm"),
            "web3": version("web3"),
            "solc": SOLC_VERSION,
            "evm_fork": local_web3().provider.ethereum_tester.backend.chain.get_vm().fork,
        },
        "dataset": provenance,
        "repeats": args.repeats,
        "workloads": [],
    }
    for count in args.sizes:
        samples = [measure(count, provenance) for _ in range(args.repeats)]
        summary = medians(samples)
        data["workloads"].append({"runs": count, "median": summary, "samples": samples})
        print(f"{count:>3} runs: single {summary['single_transaction_per_run']['execution_gas']:,} gas, "
              f"batch {summary['batch']['execution_gas']:,} gas", flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.out, data)


if __name__ == "__main__":
    main()

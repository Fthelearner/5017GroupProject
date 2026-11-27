"""Publish, independently rerun and verify audited backtests."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from audit_bundle import build_bundle, inspect_bundle, read_manifest, rerun_bundle
from audit_log import append_manifests, verify_checkpoint
from market_data.fetch_coinbase import PRICES, PROVENANCE
from merkle import MerkleBatch
from run import DATA_CSV


def load_json(path):
    return json.loads(Path(path).read_bytes())


def bundle_digests(paths) -> list[str]:
    digests = []
    for path in paths:
        digest = read_manifest(path)["manifest_hash"]
        _, changes = inspect_bundle(path, digest)
        if changes:
            raise ValueError(f"{path} has changes: {', '.join(changes)}")
        digests.append(digest)
    return digests


def publish_run(args):
    config = load_json(args.config) if args.config else {}
    if args.market:
        return build_bundle(
            args.out_dir, args.run_id or Path(args.out_dir).name,
            {"periods_per_year": 365} | config, PRICES, load_json(PROVENANCE),
        )
    if args.provenance and not args.data:
        raise ValueError("--provenance requires --data")
    return build_bundle(
        args.out_dir, args.run_id or Path(args.out_dir).name, config,
        args.data or DATA_CSV, load_json(args.provenance) if args.provenance else None,
    )


VARIANT_HELP = "Verified audit bundles to commit in the supplied order"


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="Package inputs and outputs for independent replay")
    run.add_argument("out_dir")
    run.add_argument("--run-id")
    source = run.add_mutually_exclusive_group()
    source.add_argument("--market", action="store_true", help="Use frozen Coinbase daily closes")
    source.add_argument("--data", help="Use the supplied prices CSV")
    run.add_argument("--provenance", help="Dataset JSON for --data")
    run.add_argument("--config", help="Strategy and cost configuration JSON")

    rerun = commands.add_parser("rerun", help="Rerun with auditor-controlled code")
    rerun.add_argument("run_dir")
    rerun.add_argument("--expect", required=True, help="Manifest digest retained by the auditor")

    log = commands.add_parser("log-append", help="Append one workload and emit a witness checkpoint")
    log.add_argument("log")
    log.add_argument("run_dirs", nargs="+", help=VARIANT_HELP)
    log = commands.add_parser("log-check", help="Read the verified prefix from a witness checkpoint")
    log.add_argument("log")
    log.add_argument("checkpoint")

    batch = commands.add_parser("batch-commit", help="Commit one Merkle root and emit its index")
    batch.add_argument("run_dirs", nargs="+", help=VARIANT_HELP)
    batch.add_argument("--rpc", required=True, help="RPC for the persistent chain")
    batch.add_argument("--registry", help="Reuse an existing registry")
    batch.add_argument("--publisher", help="Publisher account unlocked on the selected node")

    proof = commands.add_parser("batch-proof", help="Export one run's inclusion proof")
    proof.add_argument("batch_index")
    proof.add_argument("run_dir")

    check = commands.add_parser("batch-check", help="Check proof with the auditor's pinned chain and registry")
    check.add_argument("proof")
    check.add_argument("--rpc", required=True)
    check.add_argument("--chain-id", type=int, required=True)
    check.add_argument("--registry", required=True)
    check.add_argument("--publisher", required=True)
    check.add_argument("--finalized", action="store_true", help="Require a finalized block")
    return root


def execute(args) -> tuple[dict, int]:
    match args.command:
        case "run":
            manifest = publish_run(args)
            return {"run_id": manifest["run_id"], "manifest_hash": manifest["manifest_hash"]}, 0
        case "rerun":
            report = rerun_bundle(args.run_dir, args.expect)
            status = {"exact": 0, "environment_drift": 2}.get(report["status"], 1)
            return report, status
        case "log-append":
            return append_manifests(args.log, bundle_digests(args.run_dirs)), 0
        case "log-check":
            digests = verify_checkpoint(args.log, load_json(args.checkpoint))
            return {"manifest_hashes": digests, "count": len(digests)}, 0
        case "batch-proof":
            index = load_json(args.batch_index)
            batch = MerkleBatch(index["manifest_hashes"])
            commitment = index["commitment"]
            if batch.root != commitment["root"] or batch.count != commitment["count"]:
                raise ValueError("batch index does not match its commitment")
            return batch.proof(read_manifest(args.run_dir)["manifest_hash"]) | {"commitment": commitment}, 0

    from chain.batches import check_proof, commit_batch, deploy_registry, open_registry
    from chain.chain import get_web3

    w3 = get_web3(args.rpc)
    if args.command == "batch-commit":
        batch = MerkleBatch(bundle_digests(args.run_dirs))
        publisher = args.publisher or w3.eth.accounts[0]
        publisher = w3.to_checksum_address(publisher)
        registry = open_registry(w3, args.registry) if args.registry else deploy_registry(w3, publisher)[0]
        commitment, receipt = commit_batch(w3, registry, batch, publisher)
        return {
            "commitment": commitment,
            "manifest_hashes": batch.digests,
            "gas_used": receipt.gasUsed,
        }, 0
    registry = open_registry(w3, args.registry)
    digest = check_proof(
        w3, registry, load_json(args.proof), args.chain_id, args.publisher, finalized=args.finalized
    )
    return {"manifest_hash": digest}, 0


def main() -> None:
    args = parser().parse_args()
    try:
        result, status = execute(args)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, OverflowError, sqlite3.Error) as error:
        result, status = {"status": "error", "detail": str(error)}, 1
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    raise SystemExit(status)


if __name__ == "__main__":
    main()

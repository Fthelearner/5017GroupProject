"""Run and audit a fixed parameter sweep on two disjoint Coinbase windows."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from audit_bundle import build_bundle, inspect_bundle, rerun_bundle, write_json
from audit_log import append_manifests, verify_checkpoint
from chain.batches import check_proof, commit_batch, deploy_registry
from chain.chain import local_web3
from config import resolve_config
from market_data.fetch_coinbase import PRICES, PROVENANCE
from manifest.canonical import canonical_json
from merkle import MerkleBatch, digest_bytes
from manifest.hashing import sha256_bytes, sha256_file

LOOKBACKS = (5, 10, 20, 40)
WINDOWS = {
    "selection": ("2024-01-01", "2024-04-01"),
    "holdout": ("2024-04-01", "2024-07-01"),
}


def plan_hash(plan: dict) -> str:
    return sha256_bytes(canonical_json(plan))


def prepare_study(out_dir: Path) -> tuple[dict, dict]:
    provenance = json.loads(PROVENANCE.read_bytes())
    if sha256_file(PRICES) != provenance["csv_sha256"]:
        raise ValueError("frozen Coinbase snapshot has changed")
    with PRICES.open(encoding="utf-8", newline="") as source:
        header, *rows = csv.reader(source)
    plan = {
        "dataset_sha256": provenance["csv_sha256"],
        "selection_rule": "highest selection-window sharpe_ratio, ties to the smaller lookback",
        "trials": [],
    }
    splits = {}
    for window, (start, end) in WINDOWS.items():
        path = out_dir / f"{window}.csv"
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(row for row in rows if start <= row[0] < end)
        digest = sha256_file(path)
        splits[window] = path, provenance | {
            "parent_csv_sha256": provenance["csv_sha256"],
            "start_inclusive_utc": start,
            "end_exclusive_utc": end,
            "rows": sum(start <= row[0] < end for row in rows),
            "csv_sha256": digest,
        }
        for lookback in LOOKBACKS:
            config = resolve_config({
                "periods_per_year": 365,
                "strategies": [
                    {"name": "momentum", "params": {"lookback": lookback}},
                    {"name": "mean_reversion"},
                ],
            })
            plan["trials"].append({
                "run_id": f"{window}-{lookback}",
                "window": window,
                "lookback": lookback,
                "csv_sha256": digest,
                "config": config,
            })
    return plan, splits


def verify_cohort(plan: dict, paths, digests) -> None:
    trials = plan["trials"]
    if len(paths) != len(trials) or len(digests) != len(trials):
        raise ValueError("publication omits or adds trials relative to the retained plan")
    commitment = plan_hash(plan)
    for trial, path, digest in zip(trials, paths, digests, strict=True):
        manifest, changes = inspect_bundle(path, digest)
        dataset = manifest["dataset"]
        config = json.loads((path / "inputs/config.json").read_bytes())
        if (
            changes or manifest["run_id"] != trial["run_id"]
            or dataset["csv_sha256"] != trial["csv_sha256"]
            or dataset.get("plan_sha256") != commitment
            or config != trial["config"]
        ):
            raise ValueError(f"publication differs from planned trial {trial['run_id']}")


def run_study(out_dir: Path) -> dict:
    out_dir.mkdir(parents=True)
    plan, splits = prepare_study(out_dir)
    write_json(out_dir / "plan.json", plan)
    commitment = plan_hash(plan)
    published = []
    paths = []
    selected = None
    for trial in plan["trials"]:
        if trial["window"] == "holdout" and selected is None:
            selected = max(published, key=lambda result: (result["sharpe_ratio"], -result["lookback"]))["lookback"]
        path = out_dir / trial["run_id"]
        prices, provenance = splits[trial["window"]]
        manifest = build_bundle(
            path, trial["run_id"], trial["config"], prices, provenance | {"plan_sha256": commitment}
        )
        metrics = json.loads((path / "outputs/metrics.json").read_bytes())
        paths.append(path)
        published.append({
            "run_id": trial["run_id"], "window": trial["window"], "lookback": trial["lookback"],
            "manifest_hash": manifest["manifest_hash"], **metrics,
        })

    digests = [trial["manifest_hash"] for trial in published]
    log_path = out_dir / "audit.sqlite3"
    witness = append_manifests(log_path, digests)
    write_json(out_dir / "witness.json", witness)
    verified = verify_checkpoint(log_path, witness)
    verify_cohort(plan, paths, verified)
    try:
        verify_cohort(plan, paths[:-1], verified[:-1])
    except ValueError as error:
        omission_result = str(error)
    else:
        raise RuntimeError("omission should have been rejected")

    w3 = local_web3()
    publisher, auditor = w3.eth.accounts[:2]
    registry, _ = deploy_registry(w3, publisher)
    batch = MerkleBatch(verified)
    locator, receipt = commit_batch(w3, registry, batch, publisher)
    write_json(out_dir / "batch.json", {"commitment": locator, "manifest_hashes": batch.digests})
    for path, digest in zip(paths, verified, strict=True):
        proof = batch.proof(digest) | {"commitment": locator}
        expected = check_proof(w3, registry, proof, w3.eth.chain_id, publisher)
        replay = rerun_bundle(path, expected)
        if replay["status"] != "exact":
            raise RuntimeError(f"{path.name} failed independent rerun: {replay['status']}")

    transaction = registry.functions.attestBatch(publisher, digest_bytes(batch.root)).transact({"from": auditor})
    attestation = w3.eth.wait_for_transaction_receipt(transaction)
    if attestation.status != 1:
        raise RuntimeError("auditor attestation reverted")
    result = {
        "plan_sha256": commitment,
        "selected_lookback": selected,
        "trials": published,
        "witness": witness,
        "omission_detected": omission_result,
        "local_batch": locator | {"gas_used": receipt.gasUsed},
        "local_auditor": auditor,
        "attestation_gas_used": attestation.gasUsed,
        "exact_reruns": len(verified),
        "output_files_per_run": 5,
    }
    write_json(out_dir / "study.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = run_study(args.out)
    print(f"{result['exact_reruns']} exact reruns; selected lookback {result['selected_lookback']}; {args.out / 'study.json'}")


if __name__ == "__main__":
    main()

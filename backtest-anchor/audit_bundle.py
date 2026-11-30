"""Publish a sealed run package and rerun it with an auditor's trusted checkout."""
from __future__ import annotations

import json
import platform
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from config import resolve_config
from manifest.canonical import canonical_json
from merkle import digest_bytes
from manifest.hashing import sha256_bytes, sha256_file
from run import DATA_CSV, ROOT, execute_backtest

OUTPUTS = ("equity_curve.csv", "orders.csv", "fills.csv", "trade_log.csv", "metrics.json")
INPUTS = ("inputs/prices.csv", "inputs/config.json", "inputs/requirements.txt")
RUNTIME_PACKAGES = ("numpy", "pandas", "python-dateutil", "tzdata")
SCHEMA_VERSION = "2.0"


def write_json(path: Path, document) -> None:
    data = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
    path.write_bytes((data + "\n").encode("utf-8"))


def runtime_identity() -> dict:
    return {
        "implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "platform": sys.platform,
        "architecture": platform.machine(),
        "packages": {name: version(name) for name in RUNTIME_PACKAGES},
    }


def source_files() -> list[Path]:
    # Files imported by the runner, using paths relative to this checkout.
    files = [ROOT / name for name in ("run.py", "config.py")]
    for directory in ("engine", "strategies", "manifest"):
        files.extend((ROOT / directory).glob("*.py"))
    return sorted(path.relative_to(ROOT) for path in files)


def inventory(directory: Path) -> dict[str, str]:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("expected a regular bundle directory")
    result = {}
    for path in sorted(directory.rglob("*")):
        key = path.relative_to(directory).as_posix()
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError(f"non-regular bundle path: {key}")
        if path.is_file() and key != "manifest.json":
            result[key] = sha256_file(path)
    return result


def build_bundle(out_dir, run_id: str, config=None, data_path=DATA_CSV, provenance=None) -> dict:
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a nonempty string")
    destination = Path(out_dir)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    dataset = Path(data_path)
    effective = resolve_config({} if config is None else config)
    environment = runtime_identity()

    with tempfile.TemporaryDirectory(prefix=".audit-run-", dir=destination.parent) as temp:
        bundle = Path(temp) / "bundle"
        (bundle / "inputs").mkdir(parents=True)
        prices = bundle / "inputs/prices.csv"
        shutil.copyfile(dataset, prices)
        data_hash = sha256_file(prices)
        if provenance is None:
            provenance = (
                {"kind": "synthetic", "source": "data/generate_data.py"}
                if dataset.resolve() == DATA_CSV.resolve()
                else {"kind": "supplied", "source": dataset.name}
            )
        if not isinstance(provenance, dict):
            raise ValueError("dataset provenance must be a JSON object")
        if provenance.get("csv_sha256", data_hash) != data_hash:
            raise ValueError("CSV does not match its provenance digest")
        write_json(bundle / "inputs/config.json", effective)
        requirements = "".join(
            f"{name}=={pin}\n" for name, pin in environment["packages"].items()
        )
        (bundle / "inputs/requirements.txt").write_bytes(requirements.encode("ascii"))
        for relative in source_files():
            snapshot = bundle / "source" / relative
            snapshot.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, snapshot)

        execute_backtest(effective, prices, bundle / "outputs")
        content = {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "dataset": provenance | {"csv_sha256": data_hash},
            "environment": environment,
            "files": inventory(bundle),
        }
        manifest = content | {"manifest_hash": sha256_bytes(canonical_json(content))}
        write_json(bundle / "manifest.json", manifest)
        bundle.rename(destination)
    return manifest


def unique_fields(pairs) -> dict:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field in manifest")
    return fields


def read_manifest(run_dir) -> dict:
    path = Path(run_dir) / "manifest.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing regular manifest.json")
    manifest = json.loads(path.read_bytes(), object_pairs_hook=unique_fields)
    if not isinstance(manifest, dict) or manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"expected manifest schema {SCHEMA_VERSION}")
    for field in ("files", "dataset", "environment"):
        if not isinstance(manifest.get(field), dict):
            raise ValueError(f"manifest {field} must be a JSON object")
    if not isinstance(manifest.get("run_id"), str):
        raise ValueError("manifest run_id must be a string")
    digest_bytes(manifest["manifest_hash"])
    return manifest


def inspect_bundle(run_dir, expected_hash: str) -> tuple[dict, list[str]]:
    """Return mismatches against the auditor's independently retained digest."""
    digest_bytes(expected_hash)
    manifest = read_manifest(run_dir)
    content = {key: value for key, value in manifest.items() if key != "manifest_hash"}
    sealed = sha256_bytes(canonical_json(content))
    changes = []
    if sealed != manifest["manifest_hash"]:
        changes.append("manifest")
    if sealed != expected_hash:
        changes.append("commitment")
    recorded = manifest["files"]
    required = set(INPUTS) | {f"outputs/{name}" for name in OUTPUTS}
    if required - recorded.keys() or not any(key.startswith("source/") for key in recorded):
        changes.append("manifest:file_inventory")
    if manifest["dataset"]["csv_sha256"] != recorded.get("inputs/prices.csv"):
        changes.append("manifest:dataset")
    actual = inventory(Path(run_dir))
    changes.extend(key for key in sorted(recorded.keys() | actual.keys()) if recorded.get(key) != actual.get(key))
    return manifest, changes


def rerun_bundle(run_dir, expected_hash: str) -> dict:
    directory = Path(run_dir)
    manifest, changes = inspect_bundle(directory, expected_hash)
    report = {"run_id": manifest["run_id"], "manifest_hash": expected_hash, "changes": changes}
    if changes:
        return report | {"status": "integrity_failed"}

    actual_source = {f"source/{path.as_posix()}": sha256_file(ROOT / path) for path in source_files()}
    recorded = manifest["files"]
    sealed_source = {key: digest for key, digest in recorded.items() if key.startswith("source/")}
    if actual_source != sealed_source:
        changes.extend(
            f"auditor:{key}"
            for key in sorted(actual_source.keys() | sealed_source.keys())
            if actual_source.get(key) != sealed_source.get(key)
        )
        return report | {"status": "source_mismatch"}

    prices = (directory / "inputs/prices.csv").read_bytes()
    config = (directory / "inputs/config.json").read_bytes()
    for name, data in (("inputs/prices.csv", prices), ("inputs/config.json", config)):
        if sha256_bytes(data) != recorded[name]:
            changes.append(name)
    if changes:
        return report | {"status": "integrity_failed"}

    actual_env = runtime_identity()
    claimed_env = manifest["environment"]
    environment_changes = {
        key: {"published": claimed_env.get(key), "auditor": actual_env.get(key)}
        for key in sorted(actual_env.keys() | claimed_env.keys())
        if actual_env.get(key) != claimed_env.get(key)
    }
    with tempfile.TemporaryDirectory(prefix="audit-rerun-") as temp:
        work = Path(temp)
        (work / "prices.csv").write_bytes(prices)
        execute_backtest(resolve_config(json.loads(config)), work / "prices.csv", work)
        reproduce = {name: sha256_file(work / name) for name in OUTPUTS}
    changes.extend(f"outputs/{name}" for name in OUTPUTS if reproduce[name] != recorded[f"outputs/{name}"])
    status = "output_mismatch" if changes else "environment_drift" if environment_changes else "exact"
    return report | {
        "status": status,
        "environment_changes": environment_changes,
        "outputs_reproduced": len(OUTPUTS) - len(changes),
        "rerun_outputs": reproduce,
    }

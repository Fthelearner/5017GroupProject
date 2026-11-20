"""运行清单（Run Manifest）生成。

manifest_hash 覆盖 data/code/config/outputs/environment（确定性身份），
不包含 run_id 与 created_at_utc（纯运行元数据），从而保证相同输入产生相同哈希。
"""
from __future__ import annotations

from pathlib import Path

from .canonical import canonical_json
from .hashing import sha256_bytes, sha256_file, hash_files, hash_file_list


def build_content(config: dict, data_dir, code_dirs, outputs_dir, environment: dict) -> dict:
    """计算参与哈希的确定性内容（不含 run_id / created_at_utc）。"""
    data_files = hash_files(data_dir, extensions=[".csv", ".json", ".parquet"])
    data_hash = hash_file_list(data_files)

    code_files = []
    for d in code_dirs:
        code_files.extend(hash_files(d, extensions=[".py"]))
    code_hash = hash_file_list(code_files)

    outputs = {}
    outputs_dir = Path(outputs_dir)
    if outputs_dir.exists():
        for f in sorted(outputs_dir.rglob("*")):
            if f.is_file() and f.name != "manifest.json":
                outputs[f.name] = sha256_file(f)

    config_hash = sha256_bytes(canonical_json(config))

    return {
        "schema_version": "1.0",
        "data": {"dataset_id": "prices", "version": "v1", "hash": data_hash},
        "code": {"hash": code_hash},
        "config_hash": config_hash,
        "outputs": outputs,
        "environment": environment,
    }


def compute_manifest_hash(content: dict) -> str:
    return sha256_bytes(canonical_json(content))


def build_manifest(
    run_id: str,
    created_at_utc: str,
    environment: dict,
    data_dir,
    code_dirs,
    outputs_dir,
    config: dict,
) -> dict:
    content = build_content(config, data_dir, code_dirs, outputs_dir, environment)
    manifest_hash = compute_manifest_hash(content)

    return {
        "schema_version": "1.0",
        "run_id": run_id,
        "created_at_utc": created_at_utc,
        "environment": environment,
        "data": content["data"],
        "code": content["code"],
        "config": config,
        "config_hash": content["config_hash"],
        "outputs": content["outputs"],
        "manifest_hash": manifest_hash,
    }

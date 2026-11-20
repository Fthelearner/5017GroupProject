"""验证与篡改检测：重算哈希、定位被改组件、对比链上记录。"""
from __future__ import annotations

import json
from pathlib import Path

from manifest.manifest import build_content, compute_manifest_hash


def load_manifest(run_dir) -> dict:
    with open(Path(run_dir) / "manifest.json", "r", encoding="utf-8") as f:
        return json.load(f)


def detect_changes(manifest: dict, content: dict) -> list[str]:
    """对比 manifest 记录与当前重算的 content，返回被改组件列表（含文件级定位）。"""
    changes = []
    if content["data"]["hash"] != manifest["data"]["hash"]:
        changes.append("data")
    if content["code"]["hash"] != manifest["code"]["hash"]:
        changes.append("code")
    if content["config_hash"] != manifest["config_hash"]:
        changes.append("config")
    stored, cur = manifest["outputs"], content["outputs"]
    for k in sorted(set(stored) | set(cur)):
        if stored.get(k) != cur.get(k):
            changes.append(f"output:{k}")
    return changes


def verify_integrity(config: dict, run_dir, data_dir, code_dirs, environment: dict) -> dict:
    """重算内容与清单哈希，返回 (changes, content, recomputed_hash)。"""
    manifest = load_manifest(run_dir)
    content = build_content(config, data_dir, code_dirs, run_dir, environment)
    changes = detect_changes(manifest, content)
    recomputed_hash = compute_manifest_hash(content)
    return {
        "manifest": manifest,
        "content": content,
        "changes": changes,
        "recomputed_hash": recomputed_hash,
        "hash_matches": recomputed_hash == manifest["manifest_hash"],
    }

"""密码学哈希工具：统一 SHA-256。"""
from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_files(directory, extensions=None) -> list[tuple[str, str]]:
    """返回目录下所有文件（按相对路径排序）的 [(relpath, sha256)]。"""
    directory = Path(directory)
    results = []
    for p in sorted(directory.rglob("*")):
        if not p.is_file():
            continue
        if extensions and p.suffix not in extensions:
            continue
        rel = p.relative_to(directory).as_posix()
        results.append((rel, sha256_file(p)))
    return sorted(results)


def hash_file_list(files: list[tuple[str, str]]) -> str:
    """对 [(relpath, sha256)] 列表求聚合哈希。"""
    text = "\n".join(f"{rel}:{h}" for rel, h in sorted(files))
    return sha256_bytes(text.encode("utf-8"))

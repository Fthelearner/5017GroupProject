"""Count-bound, order-sensitive SHA-256 Merkle commitments for run digests."""
from __future__ import annotations

import re

from manifest.hashing import sha256_bytes


def digest_bytes(digest: str) -> bytes:
    if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise ValueError("expected a lowercase SHA-256 hex digest")
    return bytes.fromhex(digest)


def leaf(digest: str) -> str:
    return sha256_bytes(b"\x00" + digest_bytes(digest))


def parent(left: str, right: str) -> str:
    return sha256_bytes(b"\x01" + digest_bytes(left) + digest_bytes(right))


def batch_root(count: int, node: str) -> str:
    return sha256_bytes(b"\x02" + count.to_bytes(4, "big") + digest_bytes(node))


class MerkleBatch:
    def __init__(self, digests):
        self.digests = tuple(digests)
        self.count = len(self.digests)
        if not 0 < self.count < 2**32:
            raise ValueError("batch must contain between 1 and 2**32 - 1 runs")
        nodes = [leaf(digest) for digest in self.digests]
        self._indices = {digest: index for index, digest in enumerate(self.digests)}
        if len(self._indices) != self.count:
            raise ValueError("duplicate manifest in batch")
        self.levels = [nodes]
        while len(nodes) > 1:
            nodes = [
                parent(nodes[i], nodes[min(i + 1, len(nodes) - 1)])
                for i in range(0, len(nodes), 2)
            ]
            self.levels.append(nodes)
        self.root = batch_root(self.count, nodes[0])

    def proof(self, digest: str) -> dict:
        index = self._indices[digest]
        cursor = index
        siblings = []
        for nodes in self.levels[:-1]:
            siblings.append(nodes[min(cursor ^ 1, len(nodes) - 1)])
            cursor //= 2
        return {"manifest_hash": digest, "index": index, "siblings": siblings}


def verify_membership(proof: dict, count: int, root: str) -> bool:
    if type(count) is not int or not 0 < count < 2**32:
        return False
    index, siblings = proof["index"], proof["siblings"]
    if (
        type(index) is not int
        or not 0 <= index < count
        or not isinstance(siblings, list)
        or len(siblings) != (count - 1).bit_length()
    ):
        return False
    node = leaf(proof["manifest_hash"])
    width = count
    for sibling in siblings:
        if (index ^ 1) >= width and sibling != node:
            return False
        node = parent(sibling, node) if index % 2 else parent(node, sibling)
        index //= 2
        width = (width + 1) // 2
    return batch_root(count, node) == root

"""Append-only SQLite records with independently retained prefix checkpoints."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from merkle import digest_bytes
from manifest.hashing import sha256_bytes

GENESIS = "0" * 64


def entry_hash(sequence: int, previous: str, manifest_hash: str) -> str:
    return sha256_bytes(
        b"\x03" + sequence.to_bytes(8, "big") + digest_bytes(previous) + digest_bytes(manifest_hash)
    )


def append_manifests(path, digests) -> dict:
    digests = tuple(digests)
    if not digests:
        raise ValueError("at least one manifest is required")
    for digest in digests:
        digest_bytes(digest)

    with closing(sqlite3.connect(path, isolation_level=None)) as database:
        database.execute("PRAGMA synchronous = FULL")
        database.execute("BEGIN IMMEDIATE")
        database.execute(
            """CREATE TABLE IF NOT EXISTS entries (
                   sequence INTEGER PRIMARY KEY,
                   manifest_hash TEXT UNIQUE NOT NULL,
                   previous_hash TEXT NOT NULL,
                   entry_hash TEXT NOT NULL
               )"""
        )
        for operation in ("UPDATE", "DELETE"):
            database.execute(
                f"""CREATE TRIGGER IF NOT EXISTS deny_{operation.lower()}
                    BEFORE {operation} ON entries BEGIN
                        SELECT RAISE(ABORT, 'audit log is append-only');
                    END"""
            )
        last = database.execute(
            "SELECT sequence, entry_hash FROM entries ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
        sequence, head = last or (0, GENESIS)
        for digest in digests:
            sequence += 1
            next_head = entry_hash(sequence, head, digest)
            database.execute("INSERT INTO entries VALUES (?, ?, ?, ?)", (sequence, digest, head, next_head))
            head = next_head
        database.commit()
    return {"count": sequence, "head": head}


def verify_checkpoint(path, checkpoint: dict) -> list[str]:
    """Return the verified ordered prefix, even if subsequent rows have been appended."""
    count, expected_head = checkpoint["count"], checkpoint["head"]
    if type(count) is not int or not 0 < count < 2**63:
        raise ValueError("checkpoint count must be a positive SQLite row number")
    digest_bytes(expected_head)
    digests = []
    head = GENESIS
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as database:
        for sequence, digest, previous, actual in database.execute(
            "SELECT sequence, manifest_hash, previous_hash, entry_hash FROM entries "
            "WHERE sequence <= ? ORDER BY sequence",
            (count,),
        ):
            expected = entry_hash(sequence, head, digest)
            if sequence != len(digests) + 1 or previous != head or actual != expected:
                raise ValueError(f"broken audit log at sequence {sequence}")
            digests.append(digest)
            head = actual
    if len(digests) != count or head != expected_head:
        raise ValueError("audit log differs from the retained checkpoint")
    return digests

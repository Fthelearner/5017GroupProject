"""规范化 JSON 序列化：参与哈希的对象必须先走这里，保证跨环境字节一致。"""
from __future__ import annotations

import json


def canonical_json(obj) -> bytes:
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")

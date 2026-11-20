"""完整流水线 + 上链锚定。

用法:
    python -m cli.anchor --run-id demo-001 [--rpc http://127.0.0.1:8545]
"""
from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import DEFAULT_CONFIG
from run import run_offline


def main() -> None:
    parser = argparse.ArgumentParser(description="回测 + 上链锚定")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--rpc", default=None, help="本地节点 RPC，缺省用 eth_tester 内存链")
    args = parser.parse_args()

    if args.rpc:
        import os
        os.environ["ETH_RPC_URL"] = args.rpc

    run_id = args.run_id or f"run-{uuid.uuid4().hex[:12]}"
    out_dir = args.out_dir or f"runs/{run_id}"

    # 1. 离线回测 + 生成清单
    manifest = run_offline(DEFAULT_CONFIG, run_id, out_dir)
    manifest_hash = manifest["manifest_hash"]
    print(f"[1/3] 回测完成，manifest_hash = {manifest_hash}")

    # 2. 部署合约 + 锚定
    from chain.chain import get_web3, deploy, anchor

    w3 = get_web3()
    contract, deploy_receipt = deploy(w3)
    print(f"[2/3] 合约已部署 @ {contract.address} (部署 gas={deploy_receipt.gasUsed})")

    storage_ref = f"runs/{run_id}"
    tx_hash, receipt = anchor(w3, contract, manifest_hash, run_id, storage_ref)
    print(f"[3/3] 已锚定 tx={tx_hash.hex()} (anchor gas={receipt.gasUsed})")
    print(f"\nrun_id       : {run_id}")
    print(f"contract     : {contract.address}")
    print(f"manifest_hash: {manifest_hash}")
    print(f"anchor gas   : {receipt.gasUsed}")


if __name__ == "__main__":
    main()

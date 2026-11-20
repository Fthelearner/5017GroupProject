"""中期汇报演示脚本：一条命令跑完整故事。

流程:
  1) 回测 -> 生成运行清单 manifest_hash
  2) 上链锚定（eth_tester 内存链）
  3) 篡改演示：改一个策略参数 -> 检测到 config 被改，manifest_hash 改变
  4) 恢复 -> 重算哈希与链上记录一致 -> PASS

用法:
    python demo.py
"""
from __future__ import annotations

import copy
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from config import DEFAULT_CONFIG
from run import run_offline, collect_environment
from verify import verify_integrity

CODE_DIRS = [ROOT / "strategies", ROOT / "engine", ROOT / "manifest"]
DATA_DIR = ROOT / "data"


def section(title: str) -> None:
    print("\n" + "=" * 64)
    print(title)
    print("=" * 64)


def main() -> None:
    run_id = f"demo-{uuid.uuid4().hex[:8]}"
    out_dir = ROOT / "runs" / run_id
    environment = collect_environment()

    # 1. 回测 + 清单
    section("STEP 1/4  回测 + 生成运行清单")
    manifest = run_offline(DEFAULT_CONFIG, run_id, out_dir, DATA_DIR, CODE_DIRS)
    print(f"  run_id        : {run_id}")
    with open(out_dir / "metrics.json", encoding="utf-8") as f:
        print(f"  metrics       : {f.read().strip()}")
    print(f"  manifest_hash : {manifest['manifest_hash']}")

    # 2. 上链锚定
    section("STEP 2/4  上链锚定（ManifestRegistry）")
    from chain.chain import get_web3, deploy, anchor

    w3 = get_web3()
    contract, deploy_receipt = deploy(w3)
    print(f"  合约已部署 @ {contract.address} (部署 gas={deploy_receipt.gasUsed})")
    tx_hash, receipt = anchor(w3, contract, manifest["manifest_hash"], run_id, f"runs/{run_id}")
    print(f"  anchor tx     : {tx_hash.hex()}")
    print(f"  anchor gas    : {receipt.gasUsed}")
    print(f"  isAnchored    : {contract.functions.isAnchored(w3.to_bytes(hexstr=manifest['manifest_hash'])).call()}")

    # 3. 篡改演示：改策略参数
    section("STEP 3/4  篡改演示：把动量 lookback 20 -> 21")
    tampered = copy.deepcopy(DEFAULT_CONFIG)
    tampered["strategies"][0]["params"]["lookback"] = 21
    result = verify_integrity(tampered, out_dir, DATA_DIR, CODE_DIRS, environment)
    print(f"  检测到改动     : {result['changes']}")
    print(f"  重算哈希       : {result['recomputed_hash']}")
    print(f"  与清单一致?    : {result['hash_matches']}")
    print(f"  与链上一致?    : {result['recomputed_hash'] == manifest['manifest_hash']}")

    # 4. 恢复 + 验证
    section("STEP 4/4  恢复原参数 -> 验证通过")
    result = verify_integrity(DEFAULT_CONFIG, out_dir, DATA_DIR, CODE_DIRS, environment)
    on_chain_ok = contract.functions.isAnchored(
        w3.to_bytes(hexstr=result["recomputed_hash"])
    ).call()
    print(f"  检测到改动     : {result['changes']}")
    print(f"  重算哈希       : {result['recomputed_hash']}")
    print(f"  与清单一致?    : {result['hash_matches']}")
    print(f"  链上存在该哈希? : {on_chain_ok}")

    print("\n" + "=" * 64)
    print("结论：改动可被定位、结果可独立复现、链上锚定不可篡改。")
    print("=" * 64)


if __name__ == "__main__":
    main()

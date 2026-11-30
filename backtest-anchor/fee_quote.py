"""Price the measured gas with block-specific Ethereum and Base fee quotes."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import rlp
from web3 import Web3

from audit_bundle import write_json
from manifest.hashing import sha256_bytes

ETHEREUM_RPC = "https://ethereum-rpc.publicnode.com"
BASE_RPC = "https://mainnet.base.org"
ORACLE = "0x420000000000000000000000000000000000000F"


def network_snapshot(rpc, chain_id: int) -> tuple[Web3, dict]:
    w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 20}))
    if w3.eth.chain_id != chain_id:
        raise ValueError(f"expected chain ID {chain_id}")
    block = w3.eth.get_block("latest")
    return w3, {
        "chain_id": chain_id,
        "block": block.number,
        "block_hash": block.hash.to_0x_hex(),
        "time_utc": datetime.fromtimestamp(block.timestamp, timezone.utc).isoformat(),
        "base_fee_wei": block.baseFeePerGas,
        "priority_fee_quote_wei": w3.eth.max_priority_fee,
    }


def encode(w3, signature, types, values) -> bytes:
    return w3.keccak(text=signature)[:4] + w3.codec.encode(types, values)


def oracle_call(w3, block: int, signature, types, values) -> int:
    data = encode(w3, signature, types, values)
    result = w3.eth.call({"to": ORACLE, "data": data}, block_identifier=block)
    return w3.codec.decode(["uint256"], result)[0]


def fee_row(w3, ethereum: dict, base: dict, gas: int, transactions: int, calldata: bytes) -> dict:
    # Unsigned EIP-1559 serialization with representative public test data and recipient.
    tip = base["priority_fee_quote_wei"]
    unsigned = b"\x02" + rlp.encode([
        base["chain_id"], 0, tip, 2 * base["base_fee_wei"] + tip,
        200_000, bytes.fromhex("1234567890123456789012345678901234567890"),
        0, calldata, [],
    ])
    representative_gas = round(gas / transactions)
    data_fee = oracle_call(w3, base["block"], "getL1Fee(bytes)", ["bytes"], [unsigned])
    operator_fee = oracle_call(w3, base["block"], "getOperatorFee(uint256)", ["uint256"], [representative_gas])
    ethereum_execution = gas * (ethereum["base_fee_wei"] + ethereum["priority_fee_quote_wei"])
    base_execution = gas * (base["base_fee_wei"] + tip)
    base_total = base_execution + (data_fee + operator_fee) * transactions
    return {
        "execution_gas": gas,
        "transactions": transactions,
        "ethereum_total_wei": ethereum_execution,
        "base_total_wei": base_total,
        "base_execution_wei": base_execution,
        "base_l1_data_per_transaction_wei": data_fee,
        "base_operator_per_transaction_wei": operator_fee,
        "ethereum_break_even_effective_gas_price_wei": base_total / gas,
        "representative_unsigned_tx": "0x" + unsigned.hex(),
    }


def quote(benchmark: dict, ethereum_rpc: str, base_rpc: str) -> dict:
    _, ethereum = network_snapshot(ethereum_rpc, 1)
    w3, base = network_snapshot(base_rpc, 8453)
    digest = bytes.fromhex(sha256_bytes(b"MSBD5017 synthetic fee-calibration digest"))
    single_data = encode(
        w3, "anchor(bytes32,string,string)", ["bytes32", "string", "string"],
        [digest, "bench-0000", "runs/bench-0000"],
    )
    workloads = []
    for row in benchmark["workloads"]:
        count = row["runs"]
        measured = row["median"]
        batch_data = encode(w3, "commitBatch(bytes32,uint32)", ["bytes32", "uint32"], [digest, count])
        workloads.append({
            "runs": count,
            "single": fee_row(
                w3, ethereum, base, int(measured["single_transaction_per_run"]["execution_gas"]), count, single_data
            ),
            "batch": fee_row(w3, ethereum, base, int(measured["batch"]["execution_gas"]), 1, batch_data),
        })
    return {
        "basis": "local receipt gas, latest block base fees, RPC tip quotes and read-only Base oracle calls",
        "ethereum": ethereum,
        "base": base,
        "workloads": workloads,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ethereum-rpc", default=ETHEREUM_RPC)
    parser.add_argument("--base-rpc", default=BASE_RPC)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("--out already exists")
    result = quote(json.loads(args.benchmark.read_bytes()), args.ethereum_rpc, args.base_rpc)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.out, result)
    print(f"Quoted Ethereum block {result['ethereum']['block']} and Base block {result['base']['block']}")


if __name__ == "__main__":
    main()

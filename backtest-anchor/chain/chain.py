"""链上锚定：编译合约、部署、调用 anchor。

默认使用 eth_tester/py-evm 内存链（无需任何外部节点，pip 即可），
也可设置环境变量 ETH_RPC_URL 指向 anvil/hardhat 本地节点。
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "contracts" / "src" / "ManifestRegistry.sol"
SOLC_VERSION = "0.8.20"


def get_web3():
    from web3 import Web3

    rpc = os.environ.get("ETH_RPC_URL")
    if rpc:
        return Web3(Web3.HTTPProvider(rpc))

    from eth_tester import EthereumTester, PyEVMBackend
    from web3.providers.eth_tester import EthereumTesterProvider

    tester = EthereumTester(PyEVMBackend())
    return Web3(EthereumTesterProvider(tester))


def compile_contract(path=CONTRACT_PATH):
    import solcx

    if SOLC_VERSION not in solcx.get_installed_solc_versions():
        solcx.install_solc(SOLC_VERSION)
    solcx.set_solc_version(SOLC_VERSION)
    compiled = solcx.compile_files(
        [str(path)], output_values=["abi", "bin"], optimize=True
    )
    contract_id = next(iter(compiled))
    return compiled[contract_id]["abi"], compiled[contract_id]["bin"]


def deploy(w3, account=None):
    abi, bytecode = compile_contract()
    if account is None:
        account = w3.eth.accounts[0]
    factory = w3.eth.contract(abi=abi, bytecode=bytecode)
    tx_hash = factory.constructor().transact({"from": account})
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    contract = w3.eth.contract(address=receipt.contractAddress, abi=abi)
    return contract, receipt


def _to_bytes32(w3, manifest_hash: str):
    """把 64 位 hex 字符串转成 bytes32。"""
    return w3.to_bytes(hexstr=manifest_hash)


def anchor(w3, contract, manifest_hash: str, run_id: str, storage_ref: str, account=None):
    if account is None:
        account = w3.eth.accounts[0]
    h = _to_bytes32(w3, manifest_hash)
    tx_hash = contract.functions.anchor(h, run_id, storage_ref).transact({"from": account})
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    return tx_hash, receipt


def get_anchor(w3, contract, manifest_hash: str):
    h = _to_bytes32(w3, manifest_hash)
    return contract.functions.getAnchor(h).call()

"""Publish batches and verify membership against a pinned registry and publisher."""
from __future__ import annotations

from web3.exceptions import TransactionNotFound

from chain.chain import ROOT, compile_contract, deploy
from merkle import MerkleBatch, digest_bytes, verify_membership

CONTRACT_PATH = ROOT / "contracts/src/BatchManifestRegistry.sol"


def deploy_registry(w3, publisher=None):
    return deploy(w3, publisher, CONTRACT_PATH)


def open_registry(w3, address):
    abi, _ = compile_contract(CONTRACT_PATH)
    return w3.eth.contract(address=w3.to_checksum_address(address), abi=abi)


def commit_batch(w3, registry, batch: MerkleBatch, publisher, *, gas=None):
    options = {"from": publisher}
    if gas is not None:
        options["gas"] = gas
    tx = registry.functions.commitBatch(digest_bytes(batch.root), batch.count).transact(options)
    receipt = w3.eth.wait_for_transaction_receipt(tx)
    if receipt.status != 1:
        raise RuntimeError("batch commitment reverted")
    commitment = {
        "root": batch.root,
        "count": batch.count,
        "registry": registry.address,
        "publisher": w3.to_checksum_address(publisher),
        "chain_id": w3.eth.chain_id,
        "genesis_hash": w3.eth.get_block(0).hash.to_0x_hex(),
        "tx_hash": tx.to_0x_hex(),
        "block_number": receipt.blockNumber,
        "block_hash": receipt.blockHash.to_0x_hex(),
    }
    return commitment, receipt


def check_proof(w3, registry, proof: dict, chain_id: int, publisher, *, finalized=False) -> str:
    committed = proof["commitment"]
    publisher = w3.to_checksum_address(publisher)
    if (
        w3.eth.chain_id != chain_id
        or committed["chain_id"] != chain_id
        or w3.eth.get_block(0).hash.to_0x_hex() != committed["genesis_hash"]
        or committed["registry"] != registry.address
        or committed["publisher"] != publisher
    ):
        raise ValueError("proof belongs to a different chain, registry or publisher")
    root, count = committed["root"], committed["count"]
    if not verify_membership(proof, count, root):
        raise ValueError("invalid Merkle membership")
    try:
        receipt = w3.eth.get_transaction_receipt(committed["tx_hash"])
    except TransactionNotFound as error:
        raise ValueError("batch transaction is absent from the selected chain") from error
    canonical_block = w3.eth.get_block(receipt.blockNumber)
    if (
        receipt.status != 1
        or receipt.blockNumber != committed["block_number"]
        or receipt.blockHash.to_0x_hex() != committed["block_hash"]
        or canonical_block.hash != receipt.blockHash
    ):
        raise ValueError("batch receipt does not match the canonical block")
    if finalized and w3.eth.get_block("finalized").number < receipt.blockNumber:
        raise ValueError("batch block is awaiting finality")
    root_bytes = digest_bytes(root)
    events = registry.events.BatchCommitted().process_receipt(receipt)
    if not any(
        event.address == registry.address
        and event.args.publisher == publisher
        and event.args.root == root_bytes
        and event.args.leafCount == count
        for event in events
    ):
        raise ValueError("receipt does not contain the expected registry event")
    _, on_chain_count = registry.functions.batches(publisher, root_bytes).call()
    if on_chain_count != count:
        raise ValueError("registry does not contain the expected batch")
    return proof["manifest_hash"]

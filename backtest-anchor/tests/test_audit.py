from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from eth_tester.exceptions import TransactionFailed

from audit_bundle import build_bundle, inventory, read_manifest, rerun_bundle, runtime_identity, write_json
from audit_log import append_manifests, verify_checkpoint
from chain.batches import check_proof, commit_batch, deploy_registry
from chain.chain import anchor, deploy, get_anchor, local_web3
from market_data.fetch_coinbase import PRICES, PROVENANCE
from manifest.canonical import canonical_json
from merkle import MerkleBatch, digest_bytes, verify_membership
from manifest.hashing import sha256_bytes, sha256_file

DIGESTS = [sha256_bytes(str(i).encode()) for i in range(33)]


class BundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.source = Path(temporary.name) / "published"
        cls.provenance = json.loads(PROVENANCE.read_bytes())
        cls.manifest = build_bundle(cls.source, "market", {"periods_per_year": 365}, PRICES, cls.provenance)
        cls.digest = cls.manifest["manifest_hash"]

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.bundle = Path(temporary.name) / "copy"
        shutil.copytree(self.source, self.bundle)

    def reseal(self):
        manifest = read_manifest(self.bundle)
        manifest.pop("manifest_hash")
        manifest["files"] = inventory(self.bundle)
        digest = sha256_bytes(canonical_json(manifest))
        write_json(self.bundle / "manifest.json", manifest | {"manifest_hash": digest})
        return digest

    def test_real_market_data_and_five_outputs(self):
        self.assertEqual(sha256_file(self.bundle / "inputs/prices.csv"), self.provenance["csv_sha256"])
        self.assertEqual(len((self.bundle / "outputs/equity_curve.csv").read_text().splitlines()), 183)
        report = rerun_bundle(self.bundle, self.digest)
        self.assertEqual(report["status"], "exact")
        self.assertEqual(report["outputs_reproduced"], 5)

    def test_partial_output_edit_identified(self):
        path = self.bundle / "outputs/trade_log.csv"
        rows = path.read_text().splitlines()
        self.assertGreater(len(rows), 2)
        first = rows[1].split(",")
        first[-1] = "0.000100000000"
        rows[1] = ",".join(first)
        path.write_bytes(("\n".join(rows) + "\n").encode())
        report = rerun_bundle(self.bundle, self.digest)
        self.assertEqual(report["status"], "integrity_failed")
        self.assertEqual(report["changes"], ["outputs/trade_log.csv"])

    def test_hidden_parameter_edit_identified(self):
        path = self.bundle / "inputs/config.json"
        config = json.loads(path.read_bytes())
        config["strategies"][0]["params"]["lookback"] = 21
        write_json(path, config)
        self.assertEqual(rerun_bundle(self.bundle, self.digest)["changes"], ["inputs/config.json"])

    def test_different_parameters_used_before_commit(self):
        alt = self.bundle.parent / "other-parameters"
        config = json.loads((self.bundle / "inputs/config.json").read_bytes())
        config["strategies"][0]["params"]["lookback"] = 5
        build_bundle(alt, "different-lookback", config, PRICES, self.provenance)
        shutil.copytree(alt / "outputs", self.bundle / "outputs", dirs_exist_ok=True)
        locally_resealed = self.reseal()
        self.assertIn("commitment", rerun_bundle(self.bundle, self.digest)["changes"])
        report = rerun_bundle(self.bundle, locally_resealed)
        self.assertEqual(report["status"], "output_mismatch")
        self.assertIn("outputs/equity_curve.csv", report["changes"])

    def test_changed_engine_and_resealed_alternate_code(self):
        code = self.bundle / "source/strategies/momentum.py"
        original = code.read_bytes()
        code.write_bytes(original.replace(b"ret > self.threshold", b"ret >= self.threshold"))
        self.assertNotEqual(code.read_bytes(), original)
        self.assertEqual(
            rerun_bundle(self.bundle, self.digest)["changes"], ["source/strategies/momentum.py"]
        )
        report = rerun_bundle(self.bundle, self.reseal())
        self.assertEqual(report["status"], "source_mismatch")
        self.assertEqual(report["changes"], ["auditor:source/strategies/momentum.py"])

    def test_different_environment_reported_after_rerun(self):
        environment = runtime_identity() | {"python_version": "3.14.0-other"}
        with patch("audit_bundle.runtime_identity", return_value=environment):
            report = rerun_bundle(self.bundle, self.digest)
        self.assertEqual(report["status"], "environment_drift")
        self.assertEqual(report["outputs_reproduced"], 5)
        self.assertIn("python_version", report["environment_changes"])

    def test_manifest_run_id_is_sealed(self):
        manifest = read_manifest(self.bundle)
        write_json(self.bundle / "manifest.json", manifest | {"run_id": "relabeled"})
        self.assertEqual(rerun_bundle(self.bundle, self.digest)["changes"], ["manifest", "commitment"])

    def test_ambiguous_manifest_rejected(self):
        path = self.bundle / "manifest.json"
        raw = path.read_bytes()
        path.write_bytes(b'{"run_id": "alternate", ' + raw[1:])
        with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
            rerun_bundle(self.bundle, self.digest)

    def test_refuses_price_source_mismatch_and_leaves_no_partial_bundle(self):
        out = self.bundle.parent / "invalid"
        with self.assertRaisesRegex(ValueError, "provenance digest"):
            build_bundle(out, "bad", {}, PRICES, self.provenance | {"csv_sha256": DIGESTS[0]})
        self.assertFalse(out.exists())

    def test_rejects_unknown_parameter(self):
        config = json.loads((self.bundle / "inputs/config.json").read_bytes())
        config["strategies"][0]["params"]["unused"] = 7
        with self.assertRaisesRegex(ValueError, "unknown momentum parameter"):
            build_bundle(self.bundle.parent / "bad-config", "bad", config, PRICES)

    def test_existing_run_is_preserved(self):
        with self.assertRaises(FileExistsError):
            build_bundle(self.bundle, "other-id")
        self.assertEqual(read_manifest(self.bundle)["manifest_hash"], self.digest)


class LogTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.log = Path(temporary.name) / "log.sqlite3"
        self.checkpoint = append_manifests(self.log, DIGESTS[:3])

    def test_append_and_verify_retained_prefix_after_new_rows(self):
        latest = append_manifests(self.log, DIGESTS[3:6])
        self.assertEqual(verify_checkpoint(self.log, self.checkpoint), DIGESTS[:3])
        self.assertEqual(verify_checkpoint(self.log, latest), DIGESTS[:6])

    def test_duplicate_rolls_back_all_rows_in_append(self):
        with self.assertRaises(sqlite3.IntegrityError):
            append_manifests(self.log, [DIGESTS[3], DIGESTS[0]])
        latest = append_manifests(self.log, [DIGESTS[3]])
        self.assertEqual(latest["count"], 4)
        self.assertEqual(verify_checkpoint(self.log, latest), DIGESTS[:4])

    def test_update_and_delete_rejected_by_triggers(self):
        for statement in ("DELETE FROM entries WHERE sequence=2", "UPDATE entries SET previous_hash=''"):
            with closing(sqlite3.connect(self.log)) as database:
                with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                    database.execute(statement)

    def test_rebuilt_history_requires_independent_witness(self):
        rewritten = self.log.with_name("replacement.sqlite3")
        new_checkpoint = append_manifests(rewritten, [DIGESTS[0], DIGESTS[4], DIGESTS[2]])
        self.assertEqual(len(verify_checkpoint(rewritten, new_checkpoint)), 3)
        with self.assertRaisesRegex(ValueError, "retained checkpoint"):
            verify_checkpoint(rewritten, self.checkpoint)

    def test_truncated_history_rejected(self):
        shorter = self.log.with_name("truncated.sqlite3")
        append_manifests(shorter, DIGESTS[:2])
        with self.assertRaisesRegex(ValueError, "retained checkpoint"):
            verify_checkpoint(shorter, self.checkpoint)


class MerkleTests(unittest.TestCase):
    def test_all_positions_in_even_and_odd_batches(self):
        for count in (1, 2, 3, 5, 8, 16, 17, 33):
            batch = MerkleBatch(DIGESTS[:count])
            with self.subTest(count=count):
                for digest in batch.digests:
                    self.assertTrue(verify_membership(batch.proof(digest), count, batch.root))

    def test_membership_binds_digest_count_order_and_path_length(self):
        batch = MerkleBatch(DIGESTS[:5])
        proof = batch.proof(DIGESTS[4])
        for corrupted, count in (
            (proof | {"index": 3}, 5),
            (proof | {"manifest_hash": DIGESTS[3]}, 5),
            (proof, 6),
            (proof | {"siblings": proof["siblings"][:-1]}, 5),
            (proof | {"siblings": [DIGESTS[0], *proof["siblings"][1:]]}, 5),
        ):
            self.assertFalse(verify_membership(corrupted, count, batch.root))
        self.assertNotEqual(batch.root, MerkleBatch(reversed(batch.digests)).root)

    def test_empty_and_duplicate_batch_rejected(self):
        for digests in ([], [DIGESTS[0], DIGESTS[0]]):
            with self.assertRaises(ValueError):
                MerkleBatch(digests)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.w3 = local_web3()
        self.publisher, self.auditor = self.w3.eth.accounts[:2]
        self.registry, _ = deploy_registry(self.w3)
        self.batch = MerkleBatch(DIGESTS[:3])
        self.locator, receipt = commit_batch(self.w3, self.registry, self.batch, self.publisher)
        self.assertEqual(receipt.status, 1)
        self.proof = self.batch.proof(DIGESTS[1]) | {"commitment": self.locator}

    def check(self, proof=None, chain_id=None, registry=None, publisher=None):
        return check_proof(
            self.w3, registry or self.registry, proof or self.proof,
            chain_id or self.w3.eth.chain_id, publisher or self.publisher,
        )

    def test_valid_receipt_and_membership(self):
        self.assertEqual(self.check(), DIGESTS[1])

    def test_replay_with_wrong_chain_id_or_registry_or_publisher(self):
        other_registry, _ = deploy_registry(self.w3)
        for options in (
            {"chain_id": 1}, {"registry": other_registry}, {"publisher": self.auditor},
        ):
            with self.subTest(options=options):
                with self.assertRaisesRegex(ValueError, "different chain, registry or publisher"):
                    self.check(**options)

    def test_replay_on_fresh_chain_with_same_id_and_address(self):
        other = local_web3()
        other_registry, _ = deploy_registry(other)
        self.assertEqual(other.eth.chain_id, self.w3.eth.chain_id)
        self.assertEqual(other_registry.address, self.registry.address)
        with self.assertRaises(ValueError):
            check_proof(other, other_registry, self.proof, other.eth.chain_id, self.publisher)

    def test_receipt_must_match_canonical_block(self):
        changed = self.locator | {"block_hash": "0x" + DIGESTS[0]}
        with self.assertRaisesRegex(ValueError, "canonical block"):
            self.check(proof=self.proof | {"commitment": changed})

    def test_batch_cannot_be_overwritten_and_publishers_are_independent(self):
        with self.assertRaises(TransactionFailed):
            commit_batch(self.w3, self.registry, self.batch, self.publisher)
        commit_batch(self.w3, self.registry, self.batch, self.auditor)
        self.assertEqual(self.check(), DIGESTS[1])

    def test_attestation_requires_known_batch_and_distinct_auditor(self):
        function = self.registry.functions.attestBatch
        root = digest_bytes(self.batch.root)
        with self.assertRaises(TransactionFailed):
            function(self.publisher, root).transact({"from": self.publisher})
        with self.assertRaises(TransactionFailed):
            function(self.publisher, digest_bytes(DIGESTS[0])).transact({"from": self.auditor})
        tx = function(self.publisher, root).transact({"from": self.auditor})
        self.assertEqual(self.w3.eth.wait_for_transaction_receipt(tx).status, 1)
        self.assertTrue(self.registry.functions.attestations(self.publisher, root, self.auditor).call())
        with self.assertRaises(TransactionFailed):
            function(self.publisher, root).transact({"from": self.auditor})

    def test_legacy_one_run_anchor_remains_readable_and_immutable(self):
        registry, _ = deploy(self.w3)
        anchor(self.w3, registry, DIGESTS[0], "run", "runs/run")
        with self.assertRaises(TransactionFailed):
            anchor(self.w3, registry, DIGESTS[0], "replacement", "runs/replacement", self.auditor)
        publisher, _, run_id, ref = get_anchor(self.w3, registry, DIGESTS[0])
        self.assertEqual((publisher, run_id, ref), (self.publisher, "run", "runs/run"))

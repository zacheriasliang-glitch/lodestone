"""Synthetic native-reader validation and lexical-label regression checks."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import run_study
import snapshot_native as sn


class NativeSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.workspace = self.root / "source"
        self.records = self.workspace / "organs/bezoar/records"
        self.records.mkdir(parents=True)
        self.active = self.root / "ACTIVE.json"
        self.active.write_text(json.dumps({"memory_workspace": str(self.workspace)}))

    def record(self, **changes):
        value = {"schema": "organ-record/v1", "owner": "bezoar", "kind": "learning-seed",
                 "payload": {"synthetic": True}, "links": []}
        value.update(changes)
        return value

    def put(self, value):
        raw = sn.canonical(value)
        digest = hashlib.sha256(raw).hexdigest()
        path = self.records / (digest + ".json")
        path.write_bytes(raw)
        return "bezoar:" + digest, path, raw

    def test_valid_snapshot_revalidates_same_bytes_and_retains_missing_targets(self):
        links = ["bezoar:" + format(number, "064x") for number in range(32)]
        identity, path, raw = self.put(self.record(links=links))
        destination = self.root / "snapshot"
        manifest = sn.freeze(self.active, destination)
        graph = sn.extract(destination)
        self.assertEqual(path.read_bytes(), raw)
        self.assertEqual(manifest["files"][0]["node"], identity)
        self.assertEqual(graph["outgoing"][identity], ["unresolved:" + target for target in links])
        self.assertEqual(graph["serialized_sorted_link_arrays"], 1)
        self.assertTrue(graph["json_object_key_order_invariant"])

    def test_schema_and_type_failures_are_rejected_by_read_contract(self):
        missing = self.record()
        missing.pop("kind")
        cases = [missing, {"schema": "organ-record/v1", "owner": "bezoar", "links": []},
                 self.record(extra="not permitted"), self.record(kind="INVALID"),
                 self.record(kind=1), self.record(payload=[]), self.record(links={}),
                 self.record(links=[3]), self.record(owner="loom"), []]
        for value in cases:
            with self.subTest(value=value):
                raw = sn.canonical(value)
                identity = "bezoar:" + hashlib.sha256(raw).hexdigest()
                with self.assertRaisesRegex(ValueError, "schema"):
                    sn.validate_record(identity, raw)

    def test_malformed_record_cannot_receive_a_snapshot_manifest(self):
        self.put({"schema": "organ-record/v1", "owner": "bezoar", "links": []})
        destination = self.root / "snapshot"
        with self.assertRaisesRegex(ValueError, "schema"):
            sn.freeze(self.active, destination)
        self.assertFalse((destination / "MANIFEST.json").exists())

    def test_more_than_32_links_and_duplicate_links_are_rejected(self):
        links = ["bezoar:" + format(number, "064x") for number in range(33)]
        for targets in [links, [links[0], links[0]]]:
            with self.subTest(target_count=len(targets)):
                value = self.record(links=targets)
                raw = sn.canonical(value)
                identity = "bezoar:" + hashlib.sha256(raw).hexdigest()
                with self.assertRaisesRegex(ValueError, "schema"):
                    sn.validate_record(identity, raw)

    def test_oversized_record_refused_before_full_read_or_json_parse(self):
        path = self.records / ("0" * 64 + ".json")
        with path.open("wb") as stream:
            stream.truncate(sn.MAX_BYTES + 1)
        with self.assertRaisesRegex(ValueError, "16 MiB"):
            sn.freeze(self.active, self.root / "snapshot")

    def test_ancestor_directory_aliases_are_refused(self):
        for level in ["organs", "owner", "records"]:
            with self.subTest(level=level), tempfile.TemporaryDirectory(dir=self.root) as inner:
                base = Path(inner)
                workspace = base / "source"
                outside = base / "outside"
                outside.mkdir()
                if level == "organs":
                    workspace.mkdir()
                    (workspace / "organs").symlink_to(outside, target_is_directory=True)
                elif level == "owner":
                    (workspace / "organs").mkdir(parents=True)
                    (workspace / "organs/bezoar").symlink_to(outside, target_is_directory=True)
                else:
                    (workspace / "organs/bezoar").mkdir(parents=True)
                    (workspace / "organs/bezoar/records").symlink_to(outside, target_is_directory=True)
                active = base / "ACTIVE.json"
                active.write_text(json.dumps({"memory_workspace": str(workspace)}))
                with self.assertRaisesRegex(ValueError, "Symlink"):
                    sn.freeze(active, base / "snapshot")

    def test_older_malformed_snapshot_is_rejected_on_revalidation(self):
        identity, _, raw = self.put({"schema": "organ-record/v1", "owner": "bezoar", "links": []})
        destination = self.root / "historical-snapshot"
        digest = identity.split(":")[1]
        relative = "records/bezoar/" + digest + ".json"
        path = destination / relative
        path.parent.mkdir(parents=True)
        path.write_bytes(raw)
        (destination / "MANIFEST.json").write_text(json.dumps({
            "schema": "lodestone-private-record-snapshot/v1", "private": True,
            "files": [{"node": identity, "storage_path": relative,
                       "bytes": len(raw), "sha256": digest}]}))
        with self.assertRaisesRegex(ValueError, "schema"):
            sn.extract(destination)


class PrivatePolicyTests(unittest.TestCase):
    def test_unsorted_private_graph_refused_before_outcomes_or_labels(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            graph = root / "graph.json"
            graph.write_text(json.dumps({"nodes": ["n", "a", "z"], "private": True,
                                         "serialized_sorted_link_arrays": 3,
                                         "outgoing": {"n": ["z", "a"], "a": [], "z": []}}))
            with mock.patch.object(run_study, "analyze") as analyze:
                with self.assertRaisesRegex(ValueError, "unsorted"):
                    run_study.run_arm(graph, root / "outcomes")
                analyze.assert_not_called()
            self.assertFalse((root / "outcomes").exists())

    def test_gate_checks_original_handles_and_declared_count(self):
        graph = {"nodes": ["n"], "private": True, "serialized_sorted_link_arrays": 1,
                 "outgoing": {"n": ["unresolved:a", "z"]}}
        run_study.validate_private_order(graph)
        self.assertEqual(graph["outgoing"]["n"], ["unresolved:a", "z"])
        graph["serialized_sorted_link_arrays"] = 0
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            run_study.validate_private_order(graph)

    def test_public_document_order_is_not_forced_to_be_lexical(self):
        run_study.validate_private_order({"nodes": ["n"], "private": False,
                                          "outgoing": {"n": ["z", "a"]}})


if __name__ == "__main__":
    unittest.main()

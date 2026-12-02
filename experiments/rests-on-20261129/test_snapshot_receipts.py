import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import snapshot_receipts as sr


RID = "RCP-20260101T000000Z-0123456789ab"
NAME = "20260101T000000Z__synthetic__" + RID + ".md"
PATH = "receipts/" + NAME


def fenced(document):
    return "```json\n" + json.dumps(document) + "\n```\n"


class ClassificationTests(unittest.TestCase):
    def classify(self, text, path=PATH):
        return sr.classify_receipt(text.encode(), path)

    def test_whole_and_fenced_json_preserve_document(self):
        document = {"receipt_id": RID, "files_read": ["a.txt", "a.txt"], "observed_inputs": {"metadata": "x"}}
        for text in (json.dumps(document), "# Receipt\n" + fenced(document)):
            row = self.classify(text)
            self.assertEqual(row["format"], "JSON")
            self.assertIsNone(row["exclusion"])
            self.assertEqual(row["document"], document)
            self.assertEqual(row["receipt_id"], RID)
            self.assertEqual(row["field_shapes"]["files_read"], "LIST_STRING")
            self.assertEqual(row["field_shapes"]["observed_inputs"], "DICT")

    def test_own_identifier_wins_over_first_prior_object(self):
        prior = {"receipt_id": "RCP-20251231T000000Z-0123456789ab", "files_read": ["prior.txt"]}
        own = {"receipt_id": RID, "files_read": ["own.txt"]}
        row = self.classify(fenced(prior) + fenced({"hashes": {"x": "hash"}}) + fenced(own))
        self.assertEqual(row["document"], own)
        self.assertEqual(row["json_selection"], "FILENAME_ID")

    def test_receipt_shape_is_exact_producer_key_membership(self):
        for key in sr.RECEIPT_KEYS:
            row = self.classify(fenced({key: None}))
            self.assertEqual(row["format"], "JSON")
            self.assertIsNone(row["exclusion"])
        row = self.classify('{"files_read": ["a.txt"]}')
        self.assertEqual(row["exclusion"], "NOT_RECEIPT_JSON_OBJECT")

    def test_multiple_preferred_documents_are_ambiguous(self):
        cases = [fenced({"receipt_id": RID}) * 2,
                 fenced({"operation_name": "one"}) + fenced({"operation_name": "two"})]
        for text in cases:
            row = self.classify(text)
            self.assertEqual(row["exclusion"], "AMBIGUOUS_RECEIPT_JSON")
            self.assertIsNone(row["document"])

    def test_invalid_json_never_falls_back_to_markdown_fields(self):
        cases = [("{broken", "MALFORMED_JSON"),
                 ('{"receipt_id":"a","receipt_id":"b"}', "DUPLICATE_JSON_KEY"),
                 ('{"operation_name":"a","nested":{"x":1,"x":2}}', "DUPLICATE_JSON_KEY"),
                 ('{"operation_name":"a","x":NaN}', "NONFINITE_JSON"),
                 ('{"operation_name":"a","x":1e999}', "NONFINITE_JSON"),
                 ("NaN", "NONFINITE_JSON")]
        for payload, reason in cases:
            for text in (payload, "```json\n" + payload + "\n```\n- files_read: a.txt\n"):
                row = self.classify(text)
                self.assertEqual(row["format"], "JSON")
                self.assertEqual(row["exclusion"], reason)
                self.assertIsNone(row["document"])

    def test_fence_scanner_ignores_nested_examples_and_supports_tildes(self):
        text = "````text\n```json\n{broken\n```\n````\n" + "~~~json\n" + json.dumps({"receipt_id": RID}) + "\n~~~\n"
        row = self.classify(text)
        self.assertEqual(row["json_blocks"], 1)
        self.assertEqual(row["document"]["receipt_id"], RID)
        unclosed = self.classify("```json\n" + json.dumps({"receipt_id": RID}))
        self.assertEqual(unclosed["exclusion"], "UNTERMINATED_JSON_FENCE")

    def test_markdown_with_ancillary_json_stays_markdown(self):
        text = "- files_read:\n  - a.txt\n" + fenced({"hashes": {"a": "b"}})
        text += "```text\n- observed_inputs: hidden.txt\n```\n- prior_receipt: predecessor\n"
        row = self.classify(text)
        self.assertEqual(row["format"], "MARKDOWN")
        self.assertEqual(row["markdown_field_declarations"]["files_read"], ["BLOCK"])
        self.assertEqual(row["markdown_field_declarations"]["observed_inputs"], [])
        self.assertEqual(row["markdown_field_declarations"]["prior_receipt"], ["INLINE"])

    def test_noncanonical_ids_retained_but_nonreceipt_filenames_excluded(self):
        legacy = "receipts/20260101T000000Z__synthetic__RCP-20260101T000000Z-legacy.md"
        row = self.classify("- observed_inputs: a.txt", legacy)
        self.assertEqual(row["receipt_id"], legacy)
        self.assertEqual(row["format"], "MARKDOWN")
        other = self.classify("- observed_inputs: a.txt", "receipts/nested/notes.md")
        self.assertEqual(other["exclusion"], "NON_RECEIPT_FILENAME")

    def test_declared_mismatch_is_flagged_not_dropped(self):
        row = self.classify(fenced({"receipt_id": "different", "files_read": []}))
        self.assertTrue(row["declared_id_mismatch"])
        self.assertIsNone(row["exclusion"])
        self.assertEqual(row["receipt_id"], RID)

    def test_nonregular_and_invalid_encoding_are_explicit(self):
        self.assertEqual(sr.classify_receipt(b"target", PATH, regular=False)["exclusion"], "NONREGULAR_GIT_BLOB")
        self.assertEqual(sr.classify_receipt(b"\xff", PATH)["exclusion"], "INVALID_UTF8")
        self.assertEqual(self.classify("\ufeff# Receipt")["exclusion"], "UTF8_BOM_UNSUPPORTED")


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        # macOS commonly exposes its temporary directory through /var -> /private/var.
        self.root = Path(self.temporary.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.command("init", "-q")
        self.command("config", "user.name", "Synthetic Test")
        self.command("config", "user.email", "synthetic@example.invalid")
        (self.repo / "receipts/nested").mkdir(parents=True)
        self.raw = ("# Receipt\r\n- files_read:\r\n  - a.txt\r\n  - a.txt\r\n").encode()
        (self.repo / PATH).write_bytes(self.raw)
        (self.repo / "receipts/nested/other.md").write_bytes(b"inert historical attachment\n")
        (self.repo / "receipts/UPPER.MD").write_bytes(b"case-sensitive exclusion\n")
        (self.repo / "a.txt").write_bytes(b"original\n")
        self.command("add", ".")
        self.command("commit", "-qm", "synthetic frozen input")
        self.commit = self.command("rev-parse", "HEAD").decode().strip()

    def command(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], stderr=subprocess.PIPE)

    def test_exact_commit_recursive_selection_and_raw_byte_preservation(self):
        (self.repo / PATH).write_bytes(b"changed working tree\n")
        (self.repo / "receipts/untracked.md").write_bytes(b"untracked\n")
        before = self.command("status", "--porcelain=v1", "-z")
        out = self.root / "snapshot"
        manifest = sr.snapshot(self.repo, self.commit, out)
        self.assertEqual(before, self.command("status", "--porcelain=v1", "-z"))
        self.assertEqual(manifest["commit"], self.commit)
        self.assertEqual(len(manifest["files"]), 2)
        self.assertEqual(manifest["nested_receipt_files"], 1)
        row = next(r for r in manifest["files"] if r["path"] == PATH)
        self.assertEqual((out / row["snapshot_path"]).read_bytes(), self.raw)
        self.assertEqual(row["sha256"], hashlib.sha256(self.raw).hexdigest())
        self.assertEqual(os.stat(out / "manifest.json").st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(out).st_mode & 0o777, 0o700)
        tree = (out / "source.git-tree.z").read_bytes()
        self.assertEqual(manifest["tracked_tree"]["sha256"], hashlib.sha256(tree).hexdigest())

    def test_existing_output_and_nonfull_pin_refused(self):
        out = self.root / "snapshot"
        sr.snapshot(self.repo, self.commit, out)
        old = (out / "manifest.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "already exists"):
            sr.snapshot(self.repo, self.commit, out)
        self.assertEqual((out / "manifest.json").read_bytes(), old)
        with self.assertRaisesRegex(ValueError, "full lowercase"):
            sr.snapshot(self.repo, "HEAD", self.root / "other")

    def test_output_ancestor_symlink_refused(self):
        (self.root / "alias").symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink"):
            sr.snapshot(self.repo, self.commit, self.root / "alias/snapshot")
        self.assertFalse((self.root / "snapshot").exists())

    def test_tracked_symlink_preserved_inert_and_excluded(self):
        link = self.repo / "receipts/nested" / NAME
        link.symlink_to("../../a.txt")
        self.command("add", ".")
        self.command("commit", "-qm", "synthetic symlink")
        commit = self.command("rev-parse", "HEAD").decode().strip()
        out = self.root / "snapshot"
        manifest = sr.snapshot(self.repo, commit, out)
        row = next(r for r in manifest["files"] if r["git_mode"] == "120000")
        destination = out / row["snapshot_path"]
        self.assertFalse(destination.is_symlink())
        self.assertEqual(destination.read_bytes(), b"../../a.txt")
        self.assertEqual(row["exclusion"], "NONREGULAR_GIT_BLOB")


if __name__ == "__main__":
    unittest.main()

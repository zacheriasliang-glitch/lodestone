"""Synthetic repositories/ledgers only; never reads the research receipt corpus."""

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from snapshot_receipts import json_bytes, snapshot
from receipt_parser import GitResolver, parse_receipt
from study_pipeline import (PipelineError, analyze_ledger_h2, build_audit_sheet,
                            build_graph, build_ledger, h1_units, resolve_frozen_p_citation,
                            resolve_p_target, write_private_json)


def run_git(repo, *arguments):
    return subprocess.run(["git", "-C", str(repo), *arguments], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value))


def commit(repo, message):
    run_git(repo, "add", "-A")
    run_git(repo, "-c", "user.name=Synthetic Fixture", "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", message)
    return run_git(repo, "rev-parse", "HEAD")


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        # macOS /var temporary aliases must be resolved before the snapshot's
        # deliberately strict no-symlink path guard examines the fixture.
        cls.base = Path(cls.temporary.name).resolve()
        cls.repo = cls.base / "repo"
        cls.repo.mkdir()
        run_git(cls.repo, "init", "-q")
        cls.ids = {i: f"RCP-2026010{i}T000000Z-{i:012}" for i in range(1, 5)}
        cls.paths = {i: f"receipts/2026010{i}T000000Z__fixture-{i}__{cls.ids[i]}.md" for i in range(1, 5)}
        for name in ("AGENTS.md", "notes.txt"):
            (cls.repo / name).write_text("synthetic first version\n")
        cls.before_target_commit = commit(cls.repo, "synthetic revision before target exists")
        (cls.repo / "target.txt").write_text("synthetic first version\n")
        save_json(cls.repo / cls.paths[2], {"receipt_id": cls.ids[2], "files_read": ["AGENTS.md", "notes.txt"]})
        save_json(cls.repo / cls.paths[3], {"receipt_id": cls.ids[3], "files_read": ["notes.txt"],
                                          "observed_inputs": ["AGENTS.md", "notes.txt"]})
        cls.old_commit = commit(cls.repo, "synthetic historical inputs")
        (cls.repo / "target.txt").write_text("synthetic changed version\n")
        save_json(cls.repo / cls.paths[2], {"receipt_id": cls.ids[2], "files_read": ["notes.txt", "AGENTS.md"]})
        save_json(cls.repo / cls.paths[1], {
            "receipt_id": cls.ids[1],
            "files_read": ["target.txt@" + cls.old_commit, "target.txt", "does-not-exist.txt",
                           cls.paths[2] + "@" + cls.old_commit, cls.paths[3] + "@" + cls.old_commit,
                           "target.txt@" + cls.before_target_commit, "target.txt@" + "0" * 40],
            "prior_receipts": [cls.paths[2] + "@" + cls.old_commit,
                               cls.paths[3] + "@" + cls.old_commit,
                               "RCP-20260105T000000Z-000000000005"],
            "approval_reference": "explicit user decision: keep evidence",
        })
        (cls.repo / cls.paths[4]).write_text(
            "- observed_inputs:\n  - AGENTS.md\n  - explicit user decision: keep evidence\n"
            "- prior_receipt: " + cls.paths[3] + "\n")
        cls.pin = commit(cls.repo, "synthetic frozen receipts")
        cls.snapshot = cls.base / "snapshot"
        snapshot(cls.repo, cls.pin, cls.snapshot)
        cls.ledger = build_ledger(cls.snapshot, expected_commit=cls.pin, repository_id="synthetic-lab")

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_verified_raw_ledger_and_separate_nonstatistical_audit(self):
        output = io.StringIO()
        with redirect_stdout(output), patch("analysis.analyze_h1", side_effect=AssertionError("outcome called")), patch("analysis.analyze_h2", side_effect=AssertionError("outcome called")):
            ledger = build_ledger(self.snapshot, expected_commit=self.pin, repository_id="synthetic-lab")
            sheet = build_audit_sheet(ledger)
        self.assertEqual(output.getvalue(), "")
        self.assertFalse(ledger["outcomes_computed"])
        self.assertFalse(sheet["aggregate_outcomes_included"])
        self.assertEqual({row["format"] for row in ledger["receipts"]}, {"json", "markdown"})
        self.assertEqual({row["unit_id"] for row in ledger["receipts"]}, set(self.paths.values()))

    def test_same_blob_receipt_joins_but_changed_blob_remains_boundary(self):
        for relation in ("B", "P"):
            graph = build_graph(self.ledger, relation=relation)
            source_records = [item for item in graph["occurrences"] if item["source"] == self.paths[1]]
            changed = next(item for item in source_records if item["item"].get("path") == self.paths[2])
            same = next(item for item in source_records if item["item"].get("path") == self.paths[3])
            self.assertNotEqual(changed["target"], self.paths[2])
            self.assertEqual(changed["reason"], "RECEIPT_BLOB_DIFFERS")
            self.assertEqual(graph["nodes"][changed["target"]]["terminal_class"], "MISSING_OR_OUT_OF_CORPUS")
            self.assertEqual(same["target"], self.paths[3])
            self.assertEqual(same["reason"], "SAME_FROZEN_RECEIPT_BLOB")
            self.assertEqual(same["item"]["revision"], self.old_commit)
            self.assertFalse(any(edge["source"] == changed["target"] for edge in graph["edges"]))

    def test_logical_basis_collapses_versions_only_on_nonreceipt_targets(self):
        logical = build_graph(self.ledger, relation="B", projection="logical")
        versioned = build_graph(self.ledger, relation="B", projection="versioned")
        def records(graph):
            return [item for item in graph["occurrences"] if item["source"] == self.paths[1]
                    and item["item"].get("path") == "target.txt" and item["item"]["resolution"] == "RESOLVED"]
        left, right = records(logical), records(versioned)
        self.assertEqual(len(left), 2)
        self.assertEqual(len({item["target"] for item in left}), 1)
        self.assertEqual(len({item["target"] for item in right}), 2)
        merged = next(edge for edge in logical["edges"] if edge["source"] == self.paths[1] and edge["target"] == left[0]["target"])
        self.assertEqual(merged["occurrences"], 4)
        self.assertEqual({item["item"]["revision"] for item in left}, {self.old_commit, self.pin})
        self.assertEqual(sum(version["blob_id"] is not None for version in logical["nodes"][left[0]["target"]]["observed_versions"]), 2)

    def test_logical_citations_merge_uncertainty_without_claiming_verified_basis(self):
        logical = build_graph(self.ledger, relation="B", projection="logical")
        versioned = build_graph(self.ledger, relation="B", projection="versioned")
        rows = [item for item in logical["occurrences"] if item["source"] == self.paths[1]
                and item["item"].get("path") == "target.txt"]
        self.assertEqual(len(rows), 4)
        self.assertEqual(len({item["target"] for item in rows}), 1)
        node = logical["nodes"][rows[0]["target"]]
        self.assertEqual(node["resolution_states"], ["MISSING", "RESOLVED", "UNRESOLVED_REVISION"])
        self.assertEqual(node["resolution"], "MIXED")
        self.assertEqual(node["terminal_class"], "MIXED_RESOLUTION")
        self.assertTrue(node["address_resolution_uncertain"])
        unresolved = next(version for version in node["observed_versions"]
                          if version["resolution"] == "UNRESOLVED_REVISION")
        self.assertEqual(unresolved["revision_input"], "0" * 40)
        self.assertIsNone(unresolved["revision"])
        self.assertTrue(unresolved["revision_provenance"])
        versions = [item for item in versioned["occurrences"] if item["source"] == self.paths[1]
                    and item["item"].get("path") == "target.txt"]
        self.assertEqual(len({item["target"] for item in versions}), 4)

    def test_p_projection_never_collapses_receipt_versions(self):
        logical = build_graph(self.ledger, relation="P", projection="logical")
        versioned = build_graph(self.ledger, relation="P", projection="versioned")
        self.assertEqual(logical["nodes"], versioned["nodes"])
        self.assertEqual(logical["edges"], versioned["edges"])

    def _p_ledger(self, references, context, *, duplicate_id=False):
        ledger = deepcopy(self.ledger)
        if duplicate_id:
            duplicate = deepcopy(next(row for row in ledger["receipts"] if row["path"] == self.paths[3]))
            duplicate["path"] = duplicate["unit_id"] = "receipts/duplicate-id.md"
            ledger["receipts"].append(duplicate)
        aliases = {}
        for row in ledger["receipts"]:
            aliases.setdefault(row["receipt_id"], []).append(row["path"])
        resolver = GitResolver(self.repo, self.pin, aliases)
        source = next(row for row in ledger["receipts"] if row["path"] == self.paths[1])
        source["parsed"] = parse_receipt({"prior_receipts": references,
                                           "repository_state_before": {"head": context}},
                                          "json", self.ids[1], resolver)
        return ledger, source["parsed"]["fields"]["prior_receipts"]["items"]

    def test_frozen_p_cites_new_predecessor_absent_from_before_head(self):
        for context in (self.before_target_commit, "0" * 40):
            for reference in (self.paths[3], self.ids[3]):
                with self.subTest(context_available=context != "0" * 40, canonical=reference == self.ids[3]):
                    ledger, items = self._p_ledger([reference], context)
                    original = deepcopy(ledger)
                    item = items[0]
                    expected = "MISSING" if context == self.before_target_commit else "UNRESOLVED_REVISION"
                    self.assertEqual(item["resolution"], expected)
                    # The audit API must not depend on either graph or outcomes.
                    with patch("study_pipeline.build_graph", side_effect=AssertionError("graph called")), patch("analysis.analyze_h2", side_effect=AssertionError("outcome called")):
                        decision = resolve_p_target(item, ledger, source=self.paths[1], p_target_policy="frozen-citation")
                    self.assertTrue(decision["edge_included"])
                    self.assertEqual(decision["target"], self.paths[3])
                    citation = decision["citation_identity"]["metadata"]
                    self.assertFalse(citation["historical_bytes_claimed"])
                    self.assertEqual(citation["observed_snapshot_commit"], self.pin)
                    self.assertEqual(citation["observed_snapshot_blob_id"], next(row["blob_id"] for row in ledger["receipts"] if row["path"] == self.paths[3]))
                    graph = build_graph(ledger, relation="P", p_target_policy="frozen-citation")
                    occurrence = next(row for row in graph["occurrences"] if row["source"] == self.paths[1])
                    self.assertEqual(occurrence["target"], decision["target"])
                    self.assertEqual(occurrence["citation_identity"], decision["citation_identity"])
                    self.assertEqual(occurrence["item"], item)
                    context_decision = resolve_p_target(item, ledger, source=self.paths[1])
                    self.assertNotEqual(context_decision["target"], self.paths[3])
                    self.assertEqual(ledger, original)

    def test_frozen_p_changed_historical_blob_preserves_original_resolution(self):
        ledger, items = self._p_ledger([self.paths[2]], self.old_commit)
        original = deepcopy(ledger)
        item = items[0]
        old_blob = item["blob_id"]
        context = resolve_p_target(item, ledger, source=self.paths[1])
        self.assertEqual(context["reason"], "RECEIPT_BLOB_DIFFERS")
        frozen = resolve_p_target(item, ledger, source=self.paths[1], p_target_policy="frozen-citation")
        self.assertEqual(frozen["target"], self.paths[2])
        self.assertNotEqual(frozen["citation_identity"]["metadata"]["observed_snapshot_blob_id"], old_blob)
        self.assertEqual(item["revision"], self.old_commit)
        self.assertEqual(item["blob_id"], old_blob)
        graph = build_graph(ledger, relation="P", p_target_policy="frozen-citation")
        self.assertFalse(any(version["blob_id"] == old_blob for version in graph["nodes"][self.paths[2]]["observed_versions"]))
        self.assertEqual(ledger, original)

    def test_frozen_p_never_overrides_explicit_or_conflicting_pins(self):
        references = [self.paths[2] + "@" + self.old_commit,
                      self.paths[2] + "@" + self.old_commit + " (commit " + self.pin + ")",
                      self.paths[2] + " (commit " + self.pin + ")"]
        ledger, items = self._p_ledger(references, self.before_target_commit)
        for item, refusal in zip(items, ("EXPLICIT_ITEM_PIN", "CONFLICTING_ITEM_PINS", "EXPLICIT_ITEM_PIN")):
            with self.subTest(refusal=refusal):
                decision = resolve_p_target(item, ledger, source=self.paths[1], p_target_policy="frozen-citation")
                context = resolve_p_target(item, ledger, source=self.paths[1])
                self.assertEqual(decision["citation_identity"]["reason"], refusal)
                self.assertIsNone(decision["citation_identity"]["target"])
                self.assertEqual({key: value for key, value in decision.items() if key != "citation_identity"},
                                 {key: value for key, value in context.items() if key != "citation_identity"})
        self.assertEqual(items[1]["resolution"], "UNRESOLVED_REVISION")
        self.assertEqual(resolve_p_target(items[0], ledger, source=self.paths[1])["reason"], "RECEIPT_BLOB_DIFFERS")
        self.assertEqual(resolve_p_target(items[2], ledger, source=self.paths[1])["reason"], "SAME_FROZEN_RECEIPT_BLOB")

    def test_frozen_p_duplicate_id_unknown_and_nonpath_references_are_not_rescued(self):
        references = [self.ids[3], "RCP-20260105T000000Z-000000000005", "receipts/absent.md",
                      "human explanation with spaces", "https://example.invalid/receipts/item.md",
                      "/private/synthetic/receipts/item.md"]
        ledger, items = self._p_ledger(references, self.pin, duplicate_id=True)
        self.assertEqual(items[0]["resolution"], "AMBIGUOUS_TARGET")
        self.assertEqual([item["resolution"] for item in items[3:]], ["FREE_TEXT", "EXTERNAL", "PRIVATE_HOST"])
        for item in items:
            with self.subTest(resolution=item["resolution"]):
                exception = resolve_frozen_p_citation(item, ledger)
                self.assertIsNone(exception["target"])
                context = resolve_p_target(item, ledger, source=self.paths[1])
                frozen = resolve_p_target(item, ledger, source=self.paths[1], p_target_policy="frozen-citation")
                self.assertEqual(frozen["target"], context["target"])
                self.assertEqual(frozen["reason"], context["reason"])
        # Even a stale unique normalization cannot override current duplicate IDs.
        unique, unique_items = self._p_ledger([self.ids[3]], self.pin)
        self.assertEqual(unique_items[0]["resolution"], "RESOLVED")
        self.assertEqual(resolve_frozen_p_citation(unique_items[0], ledger)["reason"], "NONUNIQUE_OR_UNKNOWN_CANONICAL_RECEIPT")

    def test_policy_default_is_context_and_h2_propagates_selected_policy(self):
        before = deepcopy(self.ledger)
        for relation in ("B", "P"):
            self.assertEqual(build_graph(self.ledger, relation=relation),
                             build_graph(self.ledger, relation=relation, p_target_policy="context"))
        for function in (build_graph, analyze_ledger_h2):
            with self.assertRaisesRegex(PipelineError, "P_TARGET_POLICY_REQUIRES_P_RELATION"):
                function(self.ledger, relation="B", p_target_policy="frozen-citation")
            with self.assertRaisesRegex(PipelineError, "INVALID_P_TARGET_POLICY"):
                function(self.ledger, relation="P", p_target_policy="unknown")
        result = analyze_ledger_h2(self.ledger, relation="P", p_target_policy="frozen-citation")
        self.assertEqual(result["p_target_policy"], "frozen-citation")
        self.assertEqual(analyze_ledger_h2(self.ledger, relation="P")["p_target_policy"], "context")
        self.assertEqual(self.ledger, before)

    def test_unsupported_p_text_retained_without_guessed_edge(self):
        graph = build_graph(self.ledger, relation="P")
        self.assertEqual(graph["unsupported_reference_count"], 1)
        unsupported = graph["unsupported_references"][0]
        self.assertEqual(unsupported["field"], "approval_reference")
        self.assertIsNone(unsupported["target"])
        self.assertFalse(unsupported["edge_included"])
        # Exact but missing canonical ID stays a distinct unresolved address.
        missing = next(item for item in graph["occurrences"] if item["item"]["raw"] == "RCP-20260105T000000Z-000000000005")
        self.assertTrue(missing["edge_included"])
        self.assertEqual(missing["item"]["resolution"], "MISSING")
        self.assertNotIn(missing["target"], self.paths.values())

    def test_h1_adapter_preserves_selected_singleton_and_no_hidden_fallback(self):
        selected = {unit["receipt_id"]: unit for unit in h1_units(self.ledger)}
        self.assertEqual(len(selected[self.ids[3]]["roles"]), 1)
        self.assertEqual(len(h1_units(self.ledger, format_name="markdown")), 1)
        copy = deepcopy(self.ledger)
        duplicate = deepcopy(copy["receipts"][0])
        duplicate["unit_id"] = "another-source"
        copy["receipts"].append(duplicate)
        with self.assertRaisesRegex(PipelineError, "DUPLICATE_H1_RECEIPT_ID"):
            h1_units(copy)

    def test_injected_parser_metadata_survives_ledger_and_audit(self):
        from receipt_parser import parse_receipt
        calls = []
        def historical_parser(document, format_name, receipt_id, resolver):
            calls.append(receipt_id)
            parsed = parse_receipt(document, format_name, receipt_id, resolver)
            for field in parsed["fields"].values():
                field["declaration_kind"] = "fixture-heading" if format_name == "markdown" else "fixture-json"
                field["matched_label"] = "Fixture label"
            return parsed
        ledger = build_ledger(self.snapshot, expected_commit=self.pin, repository_id="synthetic-lab",
                              parser=historical_parser)
        self.assertEqual(len(calls), 4)
        self.assertEqual(len(h1_units(ledger, selected_declaration_kind="fixture-heading")), 1)
        self.assertEqual(h1_units(ledger, selected_declaration_kind="absent-kind"), [])
        for entry in build_audit_sheet(ledger)["selected_receipts"]:
            for field in entry["receipt"]["parsed"]["fields"].values():
                self.assertEqual(field["matched_label"], "Fixture label")

    def test_h2_uses_relation_only_targets_and_all_parsed_starts(self):
        graph = build_graph(self.ledger, relation="P")
        self.assertEqual(set(graph["start_nodes"]), set(self.paths.values()))
        self.assertFalse(any(node.get("path") == "target.txt" for node in graph["nodes"].values()))
        result = analyze_ledger_h2(self.ledger, relation="P")
        self.assertEqual(result["summary"]["start_count"], 4)
        self.assertEqual(result["summary"]["relation"], "P")
        self.assertEqual(result["summary"]["node_count"], len(graph["nodes"]))

    def _snapshot_copy(self, name):
        location = self.base / name
        shutil.copytree(self.snapshot, location)
        return location

    def test_changed_raw_bytes_and_wrong_pin_refuse(self):
        location = self._snapshot_copy("tampered-raw")
        (location / "files" / self.paths[1]).write_text("changed")
        with self.assertRaisesRegex(PipelineError, "SNAPSHOT_SHA256_OR_SIZE_MISMATCH"):
            build_ledger(location, expected_commit=self.pin, repository_id="synthetic-lab")
        with self.assertRaisesRegex(PipelineError, "SNAPSHOT_PIN_OR_STATUS_MISMATCH"):
            build_ledger(self.snapshot, expected_commit="0" * 40, repository_id="synthetic-lab")

    def test_tampered_embedded_document_is_not_used_instead_of_raw_source(self):
        location = self._snapshot_copy("tampered-document")
        manifest = json.loads((location / "manifest.json").read_text())
        row = next(item for item in manifest["files"] if item["path"] == self.paths[1])
        row["document"]["files_read"] = ["invented.txt"]
        manifest["files_manifest_sha256"] = hashlib.sha256(json_bytes(manifest["files"])).hexdigest()
        save_json(location / "manifest.json", manifest)
        with self.assertRaisesRegex(PipelineError, "RAW_CLASSIFICATION_MISMATCH"):
            build_ledger(location, expected_commit=self.pin, repository_id="synthetic-lab")

    def test_symlink_snapshot_file_refuses_even_when_bytes_match(self):
        location = self._snapshot_copy("symlink-source")
        path = location / "files" / self.paths[1]
        path.unlink()
        path.symlink_to(self.snapshot / "files" / self.paths[1])
        with self.assertRaisesRegex(PipelineError, "SNAPSHOT_FILE_UNAVAILABLE_OR_SYMLINK"):
            build_ledger(location, expected_commit=self.pin, repository_id="synthetic-lab")

    def test_private_writes_are_new_files_and_not_stdout(self):
        destination = self.base / "private-artifact.json"
        output = io.StringIO()
        with redirect_stdout(output): write_private_json(destination, {"private": "synthetic value"})
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError): write_private_json(destination, {})


class AuditSelectionTests(unittest.TestCase):
    def make_ledger(self):
        receipts = []
        for format_name in ("json", "markdown"):
            for index in range(9):
                identifier = f"{format_name}-{index}"
                receipts.append({"receipt_id": identifier, "unit_id": identifier, "path": identifier,
                                 "format": format_name, "dict_shaped_fields": [],
                                 "supported_list_fields": ["files_read"],
                                 "parsed": {"fields": {"files_read": {"shape": "ORDERED", "items": [
                                     {"resolution": "MISSING", "role": "UNKNOWN"},
                                     {"resolution": "MISSING", "role": "UNKNOWN"}]}}}})
        return {"receipts": receipts, "freeze_commit": "a" * 40, "snapshot_manifest_sha256": "b" * 64}

    def test_hash_sample_dict_fields_and_exact_half_free_text(self):
        ledger = self.make_ledger()
        primary = set()
        for format_name in ("json", "markdown"):
            ids = [row["receipt_id"] for row in ledger["receipts"] if row["format"] == format_name]
            primary.update(sorted(ids, key=lambda value: hashlib.sha256(value.encode()).hexdigest())[:5])
        remainder = [row for row in ledger["receipts"] if row["unit_id"] not in primary]
        heavy = next(row for row in remainder if row["format"] == "markdown")
        heavy["parsed"]["fields"]["files_read"]["items"][0]["resolution"] = "FREE_TEXT"
        dictionary = next(row for row in remainder if row["format"] == "json")
        dictionary["dict_shaped_fields"] = ["approval_reference"]
        dictionary["parsed"]["fields"]["approval_reference"] = {"shape": "UNRESOLVED_SHAPE", "items": []}
        sheet = build_audit_sheet(ledger)
        selected = {entry["receipt"]["unit_id"]: entry["selection_reasons"] for entry in sheet["selected_receipts"]}
        self.assertEqual(set(selected), primary | {heavy["unit_id"], dictionary["unit_id"]})
        self.assertEqual(selected[heavy["unit_id"]][0]["free_text_items"], 1)
        self.assertEqual(selected[heavy["unit_id"]][0]["list_occurrences"], 2)
        self.assertEqual(selected[dictionary["unit_id"]][0]["kind"], "dict_shaped_field")
        self.assertFalse(sheet["aggregate_outcomes_included"])

    def test_selection_is_input_order_invariant_and_does_not_mutate(self):
        ledger = self.make_ledger()
        before = deepcopy(ledger)
        reverse = deepcopy(ledger)
        reverse["receipts"].reverse()
        self.assertEqual(build_audit_sheet(ledger), build_audit_sheet(reverse))
        self.assertEqual(ledger, before)


if __name__ == "__main__":
    unittest.main()

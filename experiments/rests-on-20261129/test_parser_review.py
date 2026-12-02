"""Independent synthetic contract checks; no real repository or receipt reads."""

import unittest

from receipt_parser import GitResolver, markdown_fields, normalize, parse_receipt, role


FREEZE = "a" * 40
OLDER = "b" * 40
UNAVAILABLE = "c" * 40
RECEIPT_ID = "RCP-20260101T000000Z-aaaaaaaaaaaa"


class SyntheticResolver(GitResolver):
    def __init__(self, files=(), receipt_ids=None):
        super().__init__("/synthetic/lab", FREEZE, receipt_ids)
        self.files = set(files)

    def revision(self, value):
        return value if value in (FREEZE, OLDER) else None

    def lookup(self, commit, path):
        if (commit, path) in self.files:
            return {"blob_id": "d" * 40, "object_type": "blob"}
        return None


class ParserContractReview(unittest.TestCase):
    def setUp(self):
        self.resolver = SyntheticResolver(
            (revision, path)
            for revision in (FREEZE, OLDER)
            for path in ("AGENTS.md", "README.md", "a.md", "b.md", "c.md")
        )

    def parse(self, document, format_name="json"):
        return parse_receipt(document, format_name, "synthetic-unit", self.resolver)

    def test_indented_fence_preserves_parent_and_following_sibling(self):
        fields = markdown_fields(
            "- files_read:\n"
            "  - a.md\n"
            "    ```text\n"
            "    retained continuation\n"
            "    ```\n"
            "  - b.md\n"
        )
        self.assertEqual([x["value"] for x in fields["files_read"]["items"]],
                         ["a.md", "b.md"])
        self.assertEqual(fields["files_read"]["items"][0]["raw_lines"],
                         ["  - a.md", "    ```text", "    retained continuation", "    ```"])

    def test_unindented_fence_ends_field_without_mining_fenced_fields(self):
        parsed = self.parse(
            "- observed_inputs:\n"
            "  - a.md\n"
            "  - b.md\n"
            "```text\n"
            "- files_read:\n"
            "  - AGENTS.md\n"
            "```\n"
            "  - c.md\n", "markdown")
        self.assertEqual(parsed["selected_field"], "observed_inputs")
        self.assertEqual([x["raw"] for x in parsed["fields"]["observed_inputs"]["items"]],
                         ["a.md", "b.md"])
        self.assertNotIn("files_read", parsed["fields"])

    def test_anchored_host_role_does_not_depend_on_revision_availability(self):
        item = normalize("the user decision to proceed", self.resolver,
                         context_present=True, context_revision=UNAVAILABLE)
        self.assertEqual(item["resolution"], "FREE_TEXT")
        self.assertEqual(role(item), "HOST")

    def test_governance_role_survives_missing_and_unavailable_targets(self):
        missing = normalize("nested/AGENTS.md", self.resolver)
        unavailable = normalize("AGENTS.md", self.resolver, True, UNAVAILABLE)
        self.assertEqual((role(missing), missing["resolution"]), ("GOVERNANCE", "MISSING"))
        self.assertEqual((role(unavailable), unavailable["resolution"]),
                         ("GOVERNANCE", "UNRESOLVED_REVISION"))

    def test_external_and_host_targets_are_not_typed_by_filename_suffix(self):
        for value, expected in (("https://example.invalid/AGENTS.md", "EXTERNAL"),
                                ("/private/example/AGENTS.md", "PRIVATE_HOST")):
            with self.subTest(value=value):
                item = normalize(value, self.resolver)
                self.assertEqual(item["resolution"], expected)
                self.assertEqual(role(item), "UNKNOWN")

    def test_literal_with_parentheses_and_colon_wins_and_keeps_alternative(self):
        resolver = SyntheticResolver((FREEZE, path) for path in
                                     ("memo (draft):12", "memo (draft)"))
        item = normalize("memo (draft):12", resolver)
        self.assertEqual(item["path"], "memo (draft):12")
        self.assertEqual(item["resolution"], "RESOLVED")
        self.assertEqual(item["alternatives"], ["memo (draft)"])
        self.assertEqual(role(item), "SUBSTANCE")

    def test_distinct_stripped_matches_are_ambiguous_when_literal_missing(self):
        resolver = SyntheticResolver((FREEZE, path) for path in ("a.md:12", "a.md"))
        item = normalize("a.md:12 (note)", resolver)
        self.assertEqual(item["resolution"], "AMBIGUOUS_TARGET")
        self.assertEqual(set(item["alternatives"]), {"a.md:12", "a.md"})
        self.assertEqual(role(item), "AMBIGUOUS")

    def test_item_pin_overrides_context_and_missing_pin_does_not_fallback(self):
        item = normalize("AGENTS.md@" + OLDER, self.resolver, True, UNAVAILABLE)
        self.assertEqual((item["revision"], item["revision_provenance"]), (OLDER, "ITEM_PIN"))
        item = normalize("AGENTS.md (commit " + UNAVAILABLE + ")", self.resolver)
        self.assertEqual(item["resolution"], "UNRESOLVED_REVISION")
        self.assertIsNone(item["revision"])

    def test_conflicting_pins_never_resolve_against_either_revision(self):
        item = normalize("AGENTS.md@" + FREEZE + " (commit " + OLDER + ")", self.resolver)
        self.assertEqual(item["resolution"], "UNRESOLVED_REVISION")
        self.assertIsNone(item["revision"])

    def test_annotated_canonical_id_resolves_after_normalization(self):
        resolver = SyntheticResolver([(FREEZE, "receipts/fixture.md")],
                                     {RECEIPT_ID: ["receipts/fixture.md"]})
        parsed = parse_receipt({"prior_receipt": RECEIPT_ID + " (prior)"},
                               "json", "synthetic-unit", resolver)
        item = parsed["fields"]["prior_receipt"]["items"][0]
        self.assertEqual((item["role"], item["resolution"], item["path"]),
                         ("PRECEDENT", "RESOLVED", "receipts/fixture.md"))
        self.assertTrue(item["p_reference_supported"])

    def test_pinned_canonical_id_remains_p_when_revision_unavailable(self):
        resolver = SyntheticResolver(receipt_ids={RECEIPT_ID: ["receipts/fixture.md"]})
        parsed = parse_receipt({"prior_receipt": RECEIPT_ID + "@" + UNAVAILABLE},
                               "json", "synthetic-unit", resolver)
        item = parsed["fields"]["prior_receipt"]["items"][0]
        self.assertEqual((item["role"], item["resolution"]),
                         ("PRECEDENT", "UNRESOLVED_REVISION"))
        self.assertTrue(item["p_reference_supported"])

    def test_duplicate_occurrences_survive_but_duplicate_fields_do_not_merge(self):
        parsed = self.parse("- files_read:\n  - a.md\n  - a.md\n", "markdown")
        self.assertEqual(len(parsed["fields"]["files_read"]["items"]), 2)
        self.assertIsNone(parsed["h1_exclusion"])
        parsed = self.parse(
            "- files_read: a.md\n- files_read: b.md\n"
            "- observed_inputs:\n  - a.md\n  - b.md\n", "markdown")
        self.assertEqual(parsed["fields"]["files_read"]["shape"], "UNRESOLVED_SHAPE")
        self.assertEqual(parsed["selected_field"], "observed_inputs")

    def test_nested_bullets_remain_attached_text_not_extra_targets(self):
        fields = markdown_fields("- files_read:\n  - a.md\n    - AGENTS.md\n\n  - b.md\n")
        self.assertEqual([x["value"] for x in fields["files_read"]["items"]], ["a.md", "b.md"])
        self.assertIn("    - AGENTS.md", fields["files_read"]["items"][0]["raw_lines"])

    def test_unordered_path_keys_are_h2_only_and_values_are_not_mined(self):
        parsed = self.parse({"files_read": {"a.md": "AGENTS.md", "b.md": {"path": "README.md"}},
                             "observed_inputs": ["a.md", "b.md"]})
        self.assertEqual(parsed["fields"]["files_read"]["shape"], "UNORDERED")
        self.assertEqual([x["raw"] for x in parsed["fields"]["files_read"]["items"]],
                         ["a.md", "b.md"])
        self.assertEqual(parsed["selected_field"], "observed_inputs")

    def test_unsupported_dictionary_shape_is_retained_but_not_mined(self):
        parsed = self.parse({"files_read": {"not a path": "AGENTS.md"},
                             "observed_inputs": {"path": "README.md"}})
        for field in ("files_read", "observed_inputs"):
            self.assertEqual(parsed["fields"][field]["shape"], "UNRESOLVED_SHAPE")
            self.assertEqual(parsed["fields"][field]["items"], [])
        self.assertEqual(parsed["h1_exclusion"], "UNRESOLVED_SHAPE")

    def test_list_of_path_records_preserves_order_and_rejects_two_path_keys(self):
        parsed = self.parse({"files_read": [{"path": "a.md", "note": "README.md"}, {"file": "b.md"}]})
        self.assertEqual([x["raw"] for x in parsed["fields"]["files_read"]["items"]], ["a.md", "b.md"])
        parsed = self.parse({"files_read": [{"path": "a.md", "file": "b.md"}]})
        self.assertEqual(parsed["fields"]["files_read"]["shape"], "UNRESOLVED_SHAPE")

    def test_selected_singleton_is_not_replaced_by_other_supported_list(self):
        parsed = self.parse({"files_read": ["a.md"], "observed_inputs": ["AGENTS.md", "README.md"]})
        self.assertEqual(parsed["selected_field"], "files_read")
        self.assertEqual(parsed["h1_exclusion"], "SINGLETON")
        self.assertEqual(parsed["h1_unit"]["roles"], ["SUBSTANCE"])


if __name__ == "__main__":
    unittest.main()

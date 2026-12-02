import unittest
from pathlib import Path
from receipt_parser import GitResolver, normalize, role, parse_receipt, markdown_fields

A, B = "a" * 40, "b" * 40
ID = "RCP-20260101T010101Z-0123456789ab"


class Resolver(GitResolver):
    def __init__(self, trees=None):
        self.repository = Path("/lab")
        self.freeze_commit = A
        self.receipt_ids = {ID: ["receipts/prior.md"]}
        self.trees = trees or {A: {"AGENTS.md", "code.py", "README.md", "receipts/prior.md"}}

    def revision(self, value):
        if isinstance(value, str) and 12 <= len(value) <= 40:
            matches = [v for v in self.trees if v.startswith(value)]
            if len(matches) == 1:
                return matches[0]

    def lookup(self, commit, path):
        return {"blob_id": "object:" + path, "object_type": "blob"} if path in self.trees.get(commit, ()) else None


class ParserTests(unittest.TestCase):
    def test_field_selected_before_singleton_exclusion(self):
        row = parse_receipt({"files_read": ["code.py"], "observed_inputs": ["AGENTS.md", "README.md"]},
                            "json", "one", Resolver())
        self.assertEqual(row["selected_field"], "files_read")
        self.assertEqual(row["h1_exclusion"], "SINGLETON")

    def test_unknown_dict_values_not_mined(self):
        row = parse_receipt({"observed_inputs": {"hidden": "AGENTS.md"}}, "json", "one", Resolver())
        self.assertEqual(row["h1_exclusion"], "UNRESOLVED_SHAPE")
        self.assertEqual(row["fields"]["observed_inputs"]["items"], [])

    def test_dictionary_keys_are_unordered_not_h1(self):
        row = parse_receipt({"files_read": {"AGENTS.md": "annotation", "code.py": 1}}, "json", "one", Resolver())
        self.assertEqual(row["h1_exclusion"], "UNORDERED_ONLY")
        self.assertEqual(len(row["fields"]["files_read"]["items"]), 2)

    def test_literal_parenthesis_colon_wins(self):
        r = Resolver({A: {"docs/a:2 (note)", "docs/a:2", "docs/a"}})
        item = normalize("docs/a:2 (note)", r)
        self.assertEqual(item["path"], "docs/a:2 (note)")
        self.assertEqual(item["resolution"], "RESOLVED")
        self.assertEqual(set(item["alternatives"]), {"docs/a:2", "docs/a"})

    def test_distinct_stripped_targets_ambiguous(self):
        item = normalize("docs/a:2 (note)", Resolver({A: {"docs/a:2", "docs/a"}}))
        self.assertEqual(item["resolution"], "AMBIGUOUS_TARGET")
        self.assertEqual(role(item), "AMBIGUOUS")

    def test_explicit_missing_revision_never_falls_back(self):
        item = normalize("AGENTS.md", Resolver(), True, "c" * 40)
        self.assertEqual(item["resolution"], "UNRESOLVED_REVISION")
        self.assertIsNone(item["blob_id"])
        self.assertEqual(role(item), "GOVERNANCE")

    def test_item_pin_overrides_context(self):
        r = Resolver({A: {"code.py"}, B: {"AGENTS.md"}})
        item = normalize("AGENTS.md@" + B, r, True, A)
        self.assertEqual(item["revision"], B)
        self.assertEqual(item["resolution"], "RESOLVED")
        item = normalize("AGENTS.md@" + B + " (commit " + A + ")", r)
        self.assertEqual(item["resolution"], "UNRESOLVED_REVISION")

    def test_canonical_reference_with_pin_keeps_precedent(self):
        item = normalize(ID + "@" + B, Resolver())
        self.assertEqual(item["resolution"], "UNRESOLVED_REVISION")
        self.assertEqual(role(item), "PRECEDENT")

    def test_annotated_exact_id_resolves_after_normalization(self):
        item = normalize(ID + " (prior)", Resolver())
        self.assertEqual(item["resolution"], "RESOLVED")
        self.assertEqual(item["canonical_receipt_reference"], ID)
        self.assertEqual(role(item), "PRECEDENT")

    def test_host_role_independent_of_unavailable_revision(self):
        item = normalize("the user decision to proceed", Resolver(), True, "c" * 40)
        self.assertEqual(item["resolution"], "FREE_TEXT")
        self.assertEqual(role(item), "HOST")

    def test_revision_uncertainty_is_separate_from_nonpath_text(self):
        for value, resolution in (
                ("ordinary descriptive words", "FREE_TEXT"),
                ("AGENTS.md", "UNRESOLVED_REVISION"),
                ("https://example.test/AGENTS.md", "EXTERNAL"),
                ("/outside/AGENTS.md", "PRIVATE_HOST")):
            with self.subTest(value=value):
                item = normalize(value, Resolver(), True, "c" * 40)
                self.assertEqual(item["resolution"], resolution)
                self.assertEqual(item["revision_input"], "c" * 40)
                self.assertEqual(item["revision_provenance"], "DECLARED_CONTEXT")
                self.assertIsNone(item["blob_id"])

    def test_historical_root_requires_evidenced_alias_and_verified_context(self):
        r = Resolver()
        r.historical_roots = ("/historical/lab",)
        raw = "/historical/lab/AGENTS.md"
        item = normalize(raw, r, True, A)
        self.assertEqual((item["path"], item["resolution"], role(item)),
                         ("AGENTS.md", "RESOLVED", "GOVERNANCE"))
        self.assertEqual(item["raw"], raw)
        self.assertEqual(item["historical_root_alias"], "/historical/lab")
        for present, context in ((False, None), (True, None), (True, "c" * 40)):
            item = normalize(raw, r, present, context)
            self.assertEqual(item["resolution"], "PRIVATE_HOST")
            self.assertIsNone(item["historical_root_alias"])
        self.assertEqual(normalize(raw + "@" + A, r)["resolution"], "PRIVATE_HOST")
        for other in ("/historical/lab-copy/AGENTS.md", "/other/lab/AGENTS.md",
                      "/historical/lab/../external.md"):
            self.assertEqual(normalize(other, r, True, A)["resolution"], "PRIVATE_HOST")

    def test_private_and_external_are_distinct(self):
        self.assertEqual(normalize("/outside/AGENTS.md", Resolver())["resolution"], "PRIVATE_HOST")
        self.assertEqual(normalize("https://example.test/AGENTS.md", Resolver())["resolution"], "EXTERNAL")
        self.assertEqual(normalize("/lab/AGENTS.md", Resolver())["resolution"], "RESOLVED")

    def test_sorted_flag_does_not_drop_occurrences(self):
        row = parse_receipt({"files_read": ["AGENTS.md", "AGENTS.md", "code.py"]}, "json", "one", Resolver())
        self.assertTrue(row["sorted_flag"])
        self.assertEqual(row["h1_unit"]["roles"], ["GOVERNANCE", "GOVERNANCE", "SUBSTANCE"])
        self.assertIsNone(row["h1_exclusion"])

    def test_fence_stops_top_level_block_and_ignores_fake_field(self):
        fence = chr(96) * 3
        text = "- observed_inputs:\n  - code.py\n" + fence + "text\n- files_read: AGENTS.md\n" + fence + "\n- prior_receipt: " + ID
        values = markdown_fields(text)
        self.assertNotIn("files_read", values)
        self.assertEqual(len(values["observed_inputs"]["items"]), 1)
        self.assertEqual(len(values["prior_receipt"]["items"]), 1)

    def test_indented_fence_preserves_field_and_raw_continuation(self):
        fence = chr(96) * 3
        text = "- files_read:\n  - code.py\n    " + fence + "\n    details\n    " + fence + "\n  - AGENTS.md"
        values = markdown_fields(text)["files_read"]["items"]
        self.assertEqual([i["value"] for i in values], ["code.py", "AGENTS.md"])
        self.assertIn("    details", values[0]["raw_lines"])

    def test_nested_bullets_are_not_targets_and_blank_lines_do_not_stop(self):
        values = markdown_fields("- files_read:\n  - code.py\n    - example\n\n  - AGENTS.md\nend\n  - README.md")
        self.assertEqual([i["value"] for i in values["files_read"]["items"]], ["code.py", "AGENTS.md"])

    def test_duplicate_field_retained_as_unresolved(self):
        row = parse_receipt("- files_read: code.py\n- files_read: AGENTS.md", "markdown", "one", Resolver())
        self.assertEqual(row["fields"]["files_read"]["shape"], "UNRESOLVED_SHAPE")

    def test_v2_headings_and_opaque_first_field_no_opportunistic_fallback(self):
        row = parse_receipt("## Files Read\nRead some files, including others.\n"
                            "## observed_inputs\n- AGENTS.md\n- code.py\n",
                            "markdown", "one", Resolver())
        self.assertEqual(row["selected_field"], "files_read")
        self.assertEqual(row["h1_exclusion"], "UNSUPPORTED_TEXT")
        self.assertIsNone(row["fields"]["files_read"]["items"][0]["rank"])
        self.assertIsNone(row["h1_unit"])

    def test_v2_context_head_is_applied_before_resolution(self):
        row = parse_receipt("## files_read\n- AGENTS.md\n- code.py\n"
                            "## repository_state_before\nHEAD: " + "c" * 40,
                            "markdown", "one", Resolver())
        self.assertEqual(row["fields"]["files_read"]["items"][0]["resolution"], "UNRESOLVED_REVISION")

    def test_unknown_canonical_id_with_missing_revision_reports_revision(self):
        item = normalize("RCP-20260101T010101Z-fedcba987654@" + B, Resolver())
        self.assertEqual(item["resolution"], "UNRESOLVED_REVISION")


if __name__ == "__main__":
    unittest.main()

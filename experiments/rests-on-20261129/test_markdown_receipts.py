"""Synthetic checks for the candidate coverage amendment; no corpus access."""

import unittest

from markdown_receipts import (BOUNDARY_KEYS, CONTEXT_HEADING_ALIASES, CONTEXT_TAB_WIDTH,
                              HEADING_ALIASES, context_revision, markdown_fields_v2)


class MarkdownReceiptAmendmentTests(unittest.TestCase):
    def field(self, text, name="files_read"):
        return markdown_fields_v2(text)[name]

    def values(self, text, name="files_read"):
        return [item["value"] for item in self.field(text, name)["items"]]

    def test_exact_heading_levels_one_through_six(self):
        for depth in range(1, 7):
            with self.subTest(depth=depth):
                text = "#" * depth + " files_read\n- a.md\n- b.md\n"
                field = self.field(text)
                self.assertEqual(self.values(text), ["a.md", "b.md"])
                self.assertEqual(field["shape"], "ORDERED")
                self.assertEqual(field["declarations"][0]["declaration_kind"], "EXACT_KEY_HEADING")

    def test_finite_heading_aliases_and_exact_matched_label(self):
        self.assertEqual(HEADING_ALIASES, {
            "Files Read": "files_read", "Observed Inputs": "observed_inputs",
            "Inputs": "observed_inputs", "FILES_READ": "files_read", "OBSERVED_INPUTS": "observed_inputs",
        })
        for label, name in HEADING_ALIASES.items():
            with self.subTest(label=label):
                field = self.field("## " + label + "\n- a.md\n", name)
                self.assertEqual(field["declarations"][0]["matched_label"], label)
                self.assertEqual(field["declarations"][0]["declaration_kind"], "ALIAS_HEADING")
        for label in ("Files read", "files read", "1. Files Read", "Input", "PRIOR_RECEIPTS", "Files Read ###"):
            with self.subTest(unsupported=label):
                self.assertEqual(markdown_fields_v2("## " + label + "\n- a.md\n"), {})

    def test_one_backtick_pair_in_headings_and_key_declarations(self):
        field = self.field("## `files_read`\n- a.md\n")
        self.assertEqual(field["declarations"][0]["matched_label"], "`files_read`")
        self.assertEqual(self.values("`files_read`: a.md\n"), ["a.md"])
        self.assertEqual(self.values("- `files_read`: a.md\n"), ["a.md"])
        self.assertEqual(self.values("* `files_read`: a.md\n"), ["a.md"])
        self.assertEqual(markdown_fields_v2("## ``files_read``\n- a.md\n"), {})
        self.assertEqual(markdown_fields_v2("**files_read**: a.md\n"), {})

    def test_bare_and_dash_star_blocks_preserve_explicit_order(self):
        for declaration, prefix in (("files_read:", ""), ("files_read:", "  "),
                                    ("- files_read:", "  "), ("* files_read:", "  ")):
            with self.subTest(declaration=declaration, prefix=prefix):
                text = declaration + "\n" + prefix + "- b.md\n" + prefix + "- a.md\n"
                self.assertEqual(self.values(text), ["b.md", "a.md"])

    def test_indented_bare_list_ends_at_unknown_dedented_sibling(self):
        text = ("observed_inputs:\n  - a.md\n  - b.md\n\n"
                "other_metadata:\n  - c.md\n")
        field = self.field(text, "observed_inputs")
        self.assertEqual(field["shape"], "ORDERED")
        self.assertEqual(self.values(text, "observed_inputs"), ["a.md", "b.md"])
        self.assertEqual(field["declarations"][0]["body_indent"], 2)
        self.assertNotIn("other_metadata:", field["body_lines"])

    def test_indented_bare_list_same_level_prose_stays_opaque(self):
        text = "observed_inputs:\n  - a.md\n  unrelated prose\n  - b.md\n"
        field = self.field(text, "observed_inputs")
        self.assertEqual(field["shape"], "OPAQUE_TEXT")
        self.assertEqual(len(field["items"]), 1)
        self.assertIn("  unrelated prose", field["items"][0]["raw_lines"])

    def test_bare_dedent_amendment_does_not_change_heading_or_top_level_lists(self):
        for declaration, bullet_indent in (("## observed_inputs", "  "),
                                            ("observed_inputs:", "")):
            with self.subTest(declaration=declaration, bullet_indent=bullet_indent):
                text = (declaration + "\n" + bullet_indent + "- a.md\n"
                        "other_metadata:\n" + bullet_indent + "- b.md\n")
                field = self.field(text, "observed_inputs")
                self.assertEqual(field["shape"], "OPAQUE_TEXT")
                self.assertIn("other_metadata:", field["body_lines"])

    def test_indented_bare_list_keeps_deeper_continuation_before_dedent(self):
        text = ("observed_inputs:\n  - a.md\n    continuation\n  - b.md\n"
                "unrelated text\n  - c.md\n")
        self.assertEqual(self.values(text, "observed_inputs"), ["a.md", "b.md"])
        self.assertIn("    continuation", self.field(text, "observed_inputs")["items"][0]["raw_lines"])

    def test_inline_nonarray_value_is_one_ordered_item(self):
        text = "- files_read: `a.md`, `b.md` and prose\n  more detail\n- observed_inputs: c.md\n"
        field = self.field(text)
        self.assertEqual(field["shape"], "ORDERED")
        self.assertEqual(field["serialization"], "INLINE_SINGLETON")
        self.assertEqual(self.values(text), ["`a.md`, `b.md` and prose"])
        self.assertIn("  more detail", field["items"][0]["raw_lines"])

    def test_inline_value_does_not_mine_indented_bullets(self):
        self.assertEqual(self.values("files_read: a.md\n  - b.md\n  - c.md\n"), ["a.md"])

    def test_plain_prose_is_one_opaque_unranked_item(self):
        text = "## files_read\nRead `a.md`, `b.md`.\nThen read c.md.\n"
        field = self.field(text)
        self.assertEqual(field["shape"], "OPAQUE_TEXT")
        self.assertEqual(len(field["items"]), 1)
        self.assertEqual(field["items"][0]["value"], "Read `a.md`, `b.md`.\nThen read c.md.")
        self.assertTrue(field["items"][0]["opaque"])
        self.assertNotIn("rank", field["items"][0])

    def test_standalone_backtick_and_comma_text_are_not_split(self):
        for body in ("`a.md`", "`a.md`, `b.md`", "a.md, b.md", "1. a.md\n2. b.md"):
            with self.subTest(body=body):
                field = self.field("## files_read\n" + body + "\n")
                self.assertEqual(field["shape"], "OPAQUE_TEXT")
                self.assertEqual(len(field["items"]), 1)
                self.assertEqual(field["items"][0]["value"], body)

    def test_body_level_prose_mixed_with_list_is_opaque(self):
        for body in ("Background sentence.\n- a.md\n- b.md", "- a.md\nUnrelated sentence.\n- b.md"):
            with self.subTest(body=body):
                field = self.field("## files_read\n" + body + "\n")
                self.assertEqual(field["shape"], "OPAQUE_TEXT")
                self.assertEqual(len(field["items"]), 1)
                self.assertEqual(field["items"][0]["value"], body)

    def test_indented_continuation_does_not_destroy_list_order(self):
        text = "## files_read\n- a.md\n  prose continuation\n  - nested.md\n\n- b.md\n"
        field = self.field(text)
        self.assertEqual(field["shape"], "ORDERED")
        self.assertEqual(self.values(text), ["a.md", "b.md"])
        self.assertEqual(field["items"][0]["raw_lines"],
                         ["- a.md", "  prose continuation", "  - nested.md", ""])

    def test_dash_star_plus_item_markers_preserve_duplicates(self):
        text = "## files_read\n- a.md\n* a.md\n+ b.md\n"
        self.assertEqual(self.values(text), ["a.md", "a.md", "b.md"])

    def test_whole_json_string_array_is_ordered_and_preserves_duplicates(self):
        for text in ('## files_read\n["a.md", "a.md", "b.md"]\n',
                     'files_read: ["a.md", "a.md", "b.md"]\n',
                     '- files_read:\n  [\n    "a.md",\n    "a.md",\n    "b.md"\n  ]\n'):
            with self.subTest(text=text):
                field = self.field(text)
                self.assertEqual(field["shape"], "ORDERED")
                self.assertEqual(field["serialization"], "JSON_STRING_ARRAY")
                self.assertEqual(self.values(text), ["a.md", "a.md", "b.md"])

    def test_json_must_be_whole_strict_string_array(self):
        for body in ('["a.md", 3]', '["a.md", NaN]', '["a.md",]',
                     '["a.md"] trailing', '{"path": "a.md"}', '[{"path": "a.md"}]'):
            with self.subTest(body=body):
                field = self.field("## files_read\n" + body + "\n")
                self.assertEqual(field["shape"], "OPAQUE_TEXT")
                self.assertEqual(len(field["items"]), 1)

    def test_fenced_arrays_do_not_supply_items(self):
        text = '## files_read\n```json\n["a.md", "b.md"]\n```\n'
        field = self.field(text)
        self.assertEqual(field["items"], [])
        self.assertTrue(any(record["fenced"] for record in field["declarations"][0]["body"]))

    def test_array_fragments_cannot_be_joined_across_fence(self):
        text = '## files_read\n[\n```example\n"a.md"\n```\n]\n'
        self.assertEqual(self.field(text)["shape"], "OPAQUE_TEXT")

    def test_fenced_examples_never_create_fields_or_swallow_next_field(self):
        text = ("## files_read\n- a.md\n```example\n"
                "## observed_inputs\n- fake.md\n```\n- b.md\n"
                "## observed_inputs\n- c.md\n")
        fields = markdown_fields_v2(text)
        self.assertEqual([x["value"] for x in fields["files_read"]["items"]], ["a.md", "b.md"])
        self.assertEqual([x["value"] for x in fields["observed_inputs"]["items"]], ["c.md"])
        self.assertFalse(fields["observed_inputs"]["duplicate"])

    def test_indented_fenced_continuation_preserves_sibling(self):
        text = "- files_read:\n  - a.md\n    ```text\n    detail\n    ```\n  - b.md\n"
        field = self.field(text)
        self.assertEqual(self.values(text), ["a.md", "b.md"])
        self.assertIn("    detail", field["items"][0]["raw_lines"])

    def test_mismatched_fence_marker_does_not_close_example(self):
        text = "````example\n```\n## files_read\n- fake.md\n````\n## observed_inputs\n- real.md\n"
        fields = markdown_fields_v2(text)
        self.assertNotIn("files_read", fields)
        self.assertEqual([x["value"] for x in fields["observed_inputs"]["items"]], ["real.md"])

    def test_next_heading_of_any_level_ends_body(self):
        text = "## files_read\n- a.md\n###### unrelated\n- hidden.md\n## observed_inputs\n- b.md\n"
        self.assertEqual(self.values(text), ["a.md"])

    def test_finite_sibling_field_boundaries_do_not_swallow_other_fields(self):
        for key in ("files_modified", "repository_state_before", "mode", "warnings",
                    "receipt_id", "timestamp", "operation_name"):
            with self.subTest(key=key):
                text = "## files_read\n- a.md\n- " + key + ": other\n  - hidden.md\n"
                self.assertEqual(self.values(text), ["a.md"])
        self.assertIn("repository_state_before", BOUNDARY_KEYS)

    def test_arbitrary_colon_label_is_an_item_not_a_field_boundary(self):
        text = "## observed_inputs\n- label: value\n- a.md:12\n- b.md\n"
        self.assertEqual(self.values(text, "observed_inputs"), ["label: value", "a.md:12", "b.md"])

    def test_alias_and_exact_duplicate_declarations_are_unresolved(self):
        text = "## Files Read\n- a.md\nfiles_read: b.md\n"
        field = self.field(text)
        self.assertTrue(field["duplicate"])
        self.assertEqual(field["shape"], "UNRESOLVED_SHAPE")
        self.assertEqual(field["items"], [])
        self.assertEqual(len(field["declarations"]), 2)
        self.assertEqual([d["matched_label"] for d in field["declarations"]], ["Files Read", "files_read"])
        self.assertEqual([d["items"][0]["value"] for d in field["declarations"]], ["a.md", "b.md"])

    def test_exact_p_keys_use_same_declaration_detection(self):
        text = ("## prior_receipts\n- receipts/a.md\n- receipts/b.md\n"
                "prior_receipt: receipts/c.md\n"
                "* join_predecessors:\n  - receipts/d.md\n  - receipts/e.md\n"
                "## `approval_reference`\n- receipts/f.md\n")
        fields = markdown_fields_v2(text)
        self.assertEqual(set(fields), {"prior_receipts", "prior_receipt", "join_predecessors", "approval_reference"})
        self.assertTrue(all(field["shape"] == "ORDERED" for field in fields.values()))

    def test_scalar_p_with_multiple_items_is_unresolved_not_silently_truncated(self):
        field = self.field("## prior_receipt\n- receipts/a.md\n- receipts/b.md\n", "prior_receipt")
        self.assertEqual(field["shape"], "UNRESOLVED_SHAPE")
        self.assertEqual(field["items"], [])
        self.assertEqual(len(field["declarations"][0]["items"]), 2)

    def test_empty_fields_remain_declared_and_distinct_from_prose(self):
        fields = markdown_fields_v2("## files_read\n\n## observed_inputs\n[]\n")
        self.assertEqual(set(fields), {"files_read", "observed_inputs"})
        self.assertTrue(all(field["shape"] == "ORDERED" and field["items"] == [] for field in fields.values()))

    def test_plain_declared_first_field_remains_present_for_consumer_precedence(self):
        fields = markdown_fields_v2("## files_read\nUnstructured explanation.\n## observed_inputs\n- a.md\n- b.md\n")
        self.assertEqual(fields["files_read"]["shape"], "OPAQUE_TEXT")
        self.assertEqual(fields["observed_inputs"]["shape"], "ORDERED")
        # Selection is deliberately the consumer's job; this extractor must
        # never erase the declared prose field to manufacture fallback eligibility.
        self.assertEqual(fields["files_read"]["declarations"][0]["line"], 1)


class MarkdownContextRevisionTests(unittest.TestCase):
    HEAD = "a" * 40

    def context(self, body):
        return context_revision(markdown_fields_v2("## repository_state_before\n" + body + "\n"))

    def test_absent_section_is_the_only_absent_context(self):
        self.assertEqual(context_revision(markdown_fields_v2("## files_read\n- a.md\n")),
                         (False, None, "ABSENT_CONTEXT"))
        self.assertEqual(self.context(""), (True, None, "UNSUPPORTED_CONTEXT_SHAPE"))

    def test_context_only_heading_aliases_preserve_unsupported_presence(self):
        self.assertEqual(CONTEXT_HEADING_ALIASES, {
            "Repository State Before": "repository_state_before",
            "REPOSITORY_STATE_BEFORE": "repository_state_before",
        })
        for label in CONTEXT_HEADING_ALIASES:
            with self.subTest(label=label):
                fields = markdown_fields_v2("## " + label + "\nThe HEAD was " + self.HEAD + ".\n")
                self.assertEqual(context_revision(fields), (True, None, "UNSUPPORTED_CONTEXT_SHAPE"))
                declaration = fields["repository_state_before"]["declarations"][0]
                self.assertEqual(declaration["matched_label"], label)
                self.assertEqual(declaration["declaration_kind"], "CONTEXT_ALIAS_HEADING")
                self.assertNotIn(label, HEADING_ALIASES)

    def test_nested_metadata_head_does_not_supply_context_revision(self):
        for declaration in ("## repository_state_before", "repository_state_before:", "- repository_state_before:"):
            with self.subTest(declaration=declaration):
                fields = markdown_fields_v2(declaration + "\n  unrelated_metadata:\n    head: " + self.HEAD + "\n")
                self.assertEqual(context_revision(fields), (True, None, "UNSUPPORTED_CONTEXT_SHAPE"))

    def test_direct_head_is_selected_and_nested_head_is_not_a_duplicate(self):
        body = "  HEAD: " + self.HEAD + "\n  unrelated_metadata:\n    head: " + "b" * 40
        self.assertEqual(self.context(body), (True, self.HEAD, "EXACT_HEAD_KEY"))

    def test_context_indentation_uses_fixed_tab_expansion(self):
        self.assertEqual(CONTEXT_TAB_WIDTH, 8)
        self.assertEqual(self.context("\tunrelated_metadata:\n\t\thead: " + self.HEAD),
                         (True, None, "UNSUPPORTED_CONTEXT_SHAPE"))
        body = "\tbranch: example\n        HEAD: " + self.HEAD
        self.assertEqual(self.context(body), (True, self.HEAD, "EXACT_HEAD_KEY"))

    def test_exact_head_key_variants_preserve_scalar_without_resolution(self):
        for prefix in ("head: ", "HEAD: ", "- head: ", "* HEAD: ", "- `head`: ", "`HEAD`: "):
            with self.subTest(prefix=prefix):
                self.assertEqual(self.context(prefix + "`" + self.HEAD + "`"),
                                 (True, self.HEAD, "EXACT_HEAD_KEY"))
        self.assertEqual(self.context("HEAD: unavailable"), (True, "unavailable", "EXACT_HEAD_KEY"))

    def test_other_metadata_is_not_mined_for_hashes(self):
        body = "branch: example\nHEAD: " + self.HEAD + "\nother_revision: " + "b" * 40
        self.assertEqual(self.context(body), (True, self.HEAD, "EXACT_HEAD_KEY"))
        self.assertEqual(self.context("The HEAD was " + self.HEAD + "."),
                         (True, None, "UNSUPPORTED_CONTEXT_SHAPE"))

    def test_duplicate_or_empty_head_declarations_are_unsupported(self):
        for body in ("head: " + self.HEAD + "\nHEAD: " + self.HEAD, "head:",
                     "HEAD: " + self.HEAD + " additional prose", "head: ``" + self.HEAD + "``"):
            with self.subTest(body=body):
                self.assertEqual(self.context(body), (True, None, "UNSUPPORTED_CONTEXT_SHAPE"))

    def test_whole_plain_json_object_with_exact_head(self):
        self.assertEqual(self.context('{"branch": "example", "head": "' + self.HEAD + '"}'),
                         (True, self.HEAD, "WHOLE_JSON_OBJECT"))
        inline = 'repository_state_before: {"head": "' + self.HEAD + '"}\n'
        self.assertEqual(context_revision(markdown_fields_v2(inline)),
                         (True, self.HEAD, "WHOLE_JSON_OBJECT"))

    def test_single_labelled_json_fence_preserves_raw_evidence(self):
        for marker in ("```", "~~~"):
            with self.subTest(marker=marker):
                body = marker + 'json\n{"head": "' + self.HEAD + '"}\n' + marker
                fields = markdown_fields_v2("## repository_state_before\n" + body + "\n## files_read\n- a.md\n")
                self.assertEqual(context_revision(fields), (True, self.HEAD, "WHOLE_JSON_FENCE"))
                self.assertEqual(fields["repository_state_before"]["body_lines"], body.splitlines())
                self.assertEqual(fields["repository_state_before"]["declarations"][0]["matched_label"],
                                 "repository_state_before")

    def test_fenced_head_line_is_not_an_outside_declaration(self):
        self.assertEqual(self.context("```text\nHEAD: " + self.HEAD + "\n```"),
                         (True, None, "UNSUPPORTED_CONTEXT_SHAPE"))

    def test_json_must_be_whole_not_nested_or_fuzzy_or_duplicate(self):
        bad_bodies = [
            '{"HEAD": "' + self.HEAD + '"}',
            '{"state": {"head": "' + self.HEAD + '"}}',
            '{"head": "' + self.HEAD + '", "head": "' + self.HEAD + '"}',
            '{"head": 1}', '{"head": null}', '{"head": ["' + self.HEAD + '"]}',
            '{"head": "' + self.HEAD + '"} trailing prose',
            '```\n{"head": "' + self.HEAD + '"}\n```',
            '```json\n{"head": "' + self.HEAD + '"}\n```\ntrailing prose',
            '```json\n{"head": "' + self.HEAD + '"}\n```\n```json\n{}\n```',
        ]
        for body in bad_bodies:
            with self.subTest(body=body):
                self.assertEqual(self.context(body), (True, None, "UNSUPPORTED_CONTEXT_SHAPE"))

    def test_duplicate_context_sections_cannot_choose_one(self):
        text = ("## repository_state_before\nHEAD: " + self.HEAD +
                "\nrepository_state_before: {\"head\": \"" + self.HEAD + "\"}\n")
        fields = markdown_fields_v2(text)
        self.assertTrue(fields["repository_state_before"]["duplicate"])
        self.assertEqual(context_revision(fields), (True, None, "UNSUPPORTED_CONTEXT_SHAPE"))


if __name__ == "__main__":
    unittest.main()

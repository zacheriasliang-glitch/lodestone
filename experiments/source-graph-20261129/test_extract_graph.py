"""Synthetic extraction checks; these do not analyze the real study corpus."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import extract_graph as eg


class ExtractionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def corpus(self, text, *, source="README.md", documents=None, other_paths=()):
        documents = dict(documents or {})
        documents[source] = text
        files = []
        for path, content in sorted(documents.items()):
            raw = content.encode()
            target = self.root / "sources" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            files.append({"path": path, "storage_path": "sources/" + path,
                          "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                          "blob_id": hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()})
        paths = sorted(documents)
        return {"schema": "lodestone-markdown-snapshot/v1",
                "repository_url": eg.PUBLIC_REPOSITORY,
                "commit": eg.FROZEN_COMMIT, "tree": "synthetic-tree", "requested_ref": eg.FROZEN_COMMIT,
                "tracked_paths": sorted(set(paths) | set(other_paths)),
                "files": files, "secondary_paths": paths,
                "primary_paths": [p for p in paths if eg._primary(p)]}

    def extract(self, manifest, arm="primary_prose"):
        return eg.extract_arm(self.root, manifest, arm)

    def targets(self, manifest, arm="primary_prose", source="README.md"):
        return self.extract(manifest, arm)["outgoing"]["md:" + source]

    def test_nested_parentheses_and_escaped_destination(self):
        manifest = self.corpus(r"[Nested](docs/a(b).md) [Escaped](docs/a\(b\).md)",
                               documents={"docs/a(b).md": "Destination"})
        self.assertEqual(self.targets(manifest), ["md:docs/a(b).md"] * 2)

    def test_reference_relocation_preserves_occurrence_order(self):
        destinations = {"docs/a.md": "A", "docs/b.md": "B"}
        first = self.corpus("[B][beta] then [A][alpha].\n\n[alpha]: docs/a.md\n[beta]: docs/b.md\n",
                            documents=destinations)
        order = self.targets(first)
        second = self.corpus("[beta]: docs/b.md\n\n[alpha]: docs/a.md\n\n[B][beta] then [A][alpha].\n",
                             documents=destinations)
        self.assertEqual(order, ["md:docs/b.md", "md:docs/a.md"])
        self.assertEqual(self.targets(second), order)
        included = [r for r in self.extract(second)["links"] if r["included"]]
        self.assertEqual([r["line_start"] for r in included], [5, 5])

    def test_inline_and_reference_syntax_equivalence(self):
        a = self.corpus("[First](docs/a.md) and [Second](docs/b.md).",
                        documents={"docs/a.md": "A", "docs/b.md": "B"})
        expected = self.targets(a)
        b = self.corpus("[First][a] and [Second][b].\n\n[b]: docs/b.md\n[a]: docs/a.md\n",
                        documents={"docs/a.md": "A", "docs/b.md": "B"})
        self.assertEqual(self.targets(b), expected)

    def test_blockquotes_tight_lists_and_paragraph_only(self):
        manifest = self.corpus(
            "> [Quoted](docs/a.md)\n\n- [Tight](docs/b.md)\n- second\n\n"
            "1. [Ordered](docs/c.md)\n\n   > [Nested](docs/d.md)\n\n[Plain](docs/e.md)\n",
            documents={"docs/" + c + ".md": c for c in "abcde"})
        self.assertEqual(self.targets(manifest), ["md:docs/" + c + ".md" for c in "abcde"])
        self.assertEqual(self.targets(manifest, "primary_paragraph_only"),
                         ["md:docs/a.md", "md:docs/e.md"])
        row = next(r for r in self.extract(manifest)["links"] if r["label"] == "Tight")
        self.assertEqual(row["context"], ["bullet_list", "list_item", "paragraph"])

    def test_headings_tables_code_and_images_excluded(self):
        manifest = self.corpus(
            "# [Heading](docs/a.md)\n\n| [Table](docs/a.md) | X |\n| --- | --- |\n| Y | Z |\n\n"
            "```md\n[Code](docs/a.md)\n```\n\n    [Indented](docs/a.md)\n\n"
            "`[Inline](docs/a.md)` ![Image](docs/a.md) [![Badge](img.png)](docs/a.md)\n\n"
            "[Visible ![Badge](img.png)](docs/a.md)\n",
            documents={"docs/a.md": "A"}, other_paths=["img.png"])
        result = self.extract(manifest)
        self.assertEqual(result["outgoing"]["md:README.md"], ["md:docs/a.md"])
        reasons = {r["reason"] for r in result["exclusions"]}
        self.assertTrue({"heading", "table", "fenced_code", "indented_code", "inline_code",
                         "image", "image_only_anchor"} <= reasons)

    def test_same_document_fragments_and_local_queries_removed(self):
        manifest = self.corpus("[A](#section) [B](README.md?view=raw#s) [C](docs/a.md#x) [D](docs/a.md?raw=1#y)",
                               documents={"docs/a.md": "A"})
        result = self.extract(manifest)
        self.assertEqual(result["outgoing"]["md:README.md"], ["md:docs/a.md"] * 2)
        self.assertEqual(result["coverage"]["totals"]["excluded_links_self_link"], 2)

    def test_self_only_document_is_distinguished_from_no_links(self):
        manifest = self.corpus("[Self](#section)", documents={"docs/empty.md": "No links"})
        result = self.extract(manifest)
        self.assertEqual(result["coverage"]["totals"]["self_only_documents"], 1)
        self.assertEqual(result["coverage"]["totals"]["documents_without_outgoing"], 2)

    def test_percent_decode_once_and_plus_not_space(self):
        manifest = self.corpus("[Space](docs/a%20b.md) [Percent](docs/a%2520b.md) [Plus](docs/a+b.md)",
                               documents={"docs/a b.md": "space", "docs/a%20b.md": "percent", "docs/a+b.md": "plus"})
        self.assertEqual(self.targets(manifest), ["md:docs/a b.md", "md:docs/a%20b.md", "md:docs/a+b.md"])

    def test_relative_normalization_root_paths_and_case_sensitive_git(self):
        manifest = self.corpus("[A](../a.md) [B](/docs/a.md) [Missing](/Docs/a.md) [Escape](../../../escape.md)",
                               source="docs/sub/start.md", documents={"docs/a.md": "A"})
        self.assertEqual(self.targets(manifest, source="docs/sub/start.md"),
                         ["md:docs/a.md", "md:docs/a.md", "unresolved:Docs/a.md", "unresolved:../escape.md"])

    def test_directory_resolution_requires_exact_readme(self):
        manifest = self.corpus("[A](docs/guide/) [B](docs/guide) [C](docs/other/) [D](missing/)",
                               documents={"docs/guide/README.md": "A", "docs/other/notes.md": "B"})
        self.assertEqual(self.targets(manifest),
                         ["md:docs/guide/README.md", "md:docs/guide/README.md", "boundary:docs/other/", "unresolved:missing/"])

    def test_exits_are_not_skipped_and_external_query_is_identity(self):
        manifest = self.corpus("[Remote](https://example.test/a?x=1#top) [Missing](missing.md) "
                               "[Asset](image.png) [Internal](docs/a.md) [Remote2](https://example.test/a?x=2#bottom)",
                               documents={"docs/a.md": "A"}, other_paths=["image.png"])
        self.assertEqual(self.targets(manifest), ["external:https://example.test/a?x=1", "unresolved:missing.md",
                                                 "boundary:image.png", "md:docs/a.md", "external:https://example.test/a?x=2"])

    def test_same_repo_main_commit_tree_root_and_foreign_ref(self):
        repo = eg.PUBLIC_REPOSITORY
        manifest = self.corpus(
            f"[Main]({repo}/blob/main/docs/a.md#x) [Commit]({repo}/blob/{eg.FROZEN_COMMIT}/docs/a.md) "
            f"[Dir]({repo}/tree/main/docs/guide) [Root]({repo}) [Foreign]({repo}/blob/old/docs/a.md?raw=1#x) "
            f"[Release]({repo}/releases/tag/v1)",
            source="docs/start.md", documents={"README.md": "root", "docs/a.md": "A", "docs/guide/README.md": "Guide"})
        self.assertEqual(self.targets(manifest, source="docs/start.md"), [
            "md:docs/a.md", "md:docs/a.md", "md:docs/guide/README.md", "md:README.md",
            f"boundary:{repo}/blob/old/docs/a.md?raw=1", f"external:{repo}/releases/tag/v1"])

    def test_html_href_and_frontmatter_counted_without_edges(self):
        manifest = self.corpus(
            "---\ntitle: '[Metadata](docs/a.md)'\n---\n\n"
            '<a href="docs/a.md">HTML</a> [Visible](docs/a.md)\n\n'
            '<div>\n<a href="docs/a.md">Block HTML</a>\n[Also raw HTML](docs/a.md)\n</div>\n',
            documents={"docs/a.md": "A"})
        result = self.extract(manifest)
        self.assertEqual(result["outgoing"]["md:README.md"], ["md:docs/a.md"])
        totals = result["coverage"]["totals"]
        self.assertEqual(totals["unsupported_frontmatter_blocks"], 1)
        self.assertEqual(totals["unsupported_frontmatter_lines"], 3)
        self.assertEqual(totals["unsupported_html_href_attributes"], 2)
        self.assertEqual(next(r for r in result["links"] if r["included"])["line_start"], 5)

    def test_commonmark_autolink_allowed_bare_url_not_linkified(self):
        manifest = self.corpus("Bare https://example.test/a and <https://example.test/b>.")
        self.assertEqual(self.targets(manifest), ["external:https://example.test/b"])

    def test_paragraph_wrapping_preserves_order_and_records_block_span(self):
        manifest = self.corpus("Before [A](docs/a.md)\nand [B](docs/b.md) after.\n",
                               documents={"docs/a.md": "A", "docs/b.md": "B"})
        result = self.extract(manifest)
        rows = [r for r in result["links"] if r["included"]]
        self.assertEqual([(r["line_start"], r["line_end"]) for r in rows], [(1, 2), (1, 2)])
        self.assertEqual([r["target"] for r in rows], ["md:docs/a.md", "md:docs/b.md"])
        self.assertEqual(rows[0]["source_block"], "Before [A](docs/a.md)\nand [B](docs/b.md) after.\n")

    def test_secondary_turns_existing_boundary_into_node_keeps_primary_starts(self):
        manifest = self.corpus("[Skill](skills/example/SKILL.md) [Guide](docs/a.md)",
                               documents={"skills/example/SKILL.md": "[Home](../../README.md)", "docs/a.md": "A"})
        self.assertEqual(self.targets(manifest), ["boundary:skills/example/SKILL.md", "md:docs/a.md"])
        result = self.extract(manifest, "secondary_prose")
        self.assertEqual(result["outgoing"]["md:README.md"], ["md:skills/example/SKILL.md", "md:docs/a.md"])
        self.assertEqual(result["primary_starts"], ["md:README.md", "md:docs/a.md"])

    def test_duplicate_targets_retained_for_downstream_policy(self):
        manifest = self.corpus("[First](docs/a.md#x) [Second](docs/b.md) [Again](docs/a.md#y)",
                               documents={"docs/a.md": "A", "docs/b.md": "B"})
        self.assertEqual(self.targets(manifest), ["md:docs/a.md", "md:docs/b.md", "md:docs/a.md"])

    def test_mutated_frozen_source_refused(self):
        manifest = self.corpus("Original")
        (self.root / "sources/README.md").write_text("Changed")
        with self.assertRaisesRegex(ValueError, "Frozen source bytes changed"):
            self.extract(manifest)


class GitSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("remote", "add", "origin", eg.PUBLIC_REPOSITORY + ".git")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], stderr=subprocess.STDOUT).decode().strip()

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "synthetic fixture")
        return self.git("rev-parse", "HEAD")

    def test_membership_and_immutable_blob_not_dirty_working_tree(self):
        contents = {"README.md": "Frozen", "docs/a.md": "A", "tools/x/README.md": "Tool",
                    "tools/x/examples/README.md": "Example", "desktop/THIRD_PARTY.md": "Licenses",
                    "desktop/runtime/README.md": "Duplicate", "docs/vendor/a.md": "Vendor",
                    "node_modules/package/README.md": "Dependency", "asset.txt": "Asset"}
        for path, content in contents.items():
            file = self.repo / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content)
        commit = self.commit()
        (self.repo / "README.md").write_text("Uncommitted replacement")
        manifest = eg.snapshot(self.repo, commit, self.root / "snapshot")
        self.assertEqual(manifest["primary_paths"], ["README.md", "docs/a.md", "tools/x/README.md"])
        self.assertEqual(manifest["secondary_paths"], ["README.md", "desktop/THIRD_PARTY.md", "docs/a.md",
                                                     "tools/x/README.md", "tools/x/examples/README.md"])
        self.assertEqual((self.root / "snapshot/sources/README.md").read_text(), "Frozen")
        self.assertEqual(manifest["tracked_paths"], sorted(contents))
        row = next(r for r in manifest["files"] if r["path"] == "README.md")
        self.assertEqual(row["blob_id"], self.git("rev-parse", commit + ":README.md"))
        self.assertEqual(json.loads((self.root / "snapshot/manifest.json").read_text()), manifest)
        with self.assertRaises(FileExistsError):
            eg.snapshot(self.repo, commit, self.root / "snapshot")

    def test_private_origin_refused_before_output(self):
        (self.repo / "README.md").write_text("Synthetic")
        commit = self.commit()
        self.git("remote", "set-url", "origin", "https://github.com/zacheriasliang-glitch/lodestone-lab.git")
        with self.assertRaisesRegex(ValueError, "explicit public"):
            eg.snapshot(self.repo, commit, self.root / "snapshot")
        self.assertFalse((self.root / "snapshot").exists())


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Freeze public Git Markdown and extract ordered, source-auditable links.

This module does not calculate graph outcomes. ``snapshot`` reads immutable Git
objects without fetching; ``extract_arm`` reads only the resulting frozen files.
Exits remain in outgoing order. Duplicate targets are deliberately retained.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from html.parser import HTMLParser
import importlib.metadata
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
from urllib.parse import unquote, urlsplit, urlunsplit

from markdown_it import MarkdownIt


PUBLIC_REPOSITORY = "https://github.com/zacheriasliang-glitch/lodestone"
FROZEN_COMMIT = "0e1871f5c9fe80b79efc8ab03eb6af4033b799aa"
PARSER_VERSION = "3.0.0"
ARMS = ("primary_prose", "primary_paragraph_only", "secondary_prose")
VENDOR_DIRECTORIES = {"third_party", "third-party", "vendor", "vendors", "node_modules"}


def _git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def _safe_path(value):
    if not isinstance(value, str):
        raise ValueError("Noncanonical snapshot path: " + repr(value))
    path = PurePosixPath(value)
    if (not value or path.is_absolute()
            or ".." in path.parts or str(path) != value or "\\" in value):
        raise ValueError("Noncanonical snapshot path: " + repr(value))
    return value


def _public_origin(value):
    value = value.strip().removesuffix(".git").rstrip("/")
    return value in {
        PUBLIC_REPOSITORY,
        "git@github.com:zacheriasliang-glitch/lodestone",
        "ssh://git@github.com/zacheriasliang-glitch/lodestone",
    }


def _excluded_directory(path):
    parts = PurePosixPath(path).parts
    if path.startswith("desktop/runtime/"):
        return "packaged_desktop_runtime"
    if any(part in VENDOR_DIRECTORIES for part in parts[:-1]):
        return "vendor_directory"
    return None


def _primary(path):
    return (path in {"README.md", "desktop/README.md", "orchestrator/README.md"}
            or path.startswith("docs/") and path.endswith(".md")
            or re.fullmatch(r"tools/[^/]+/README\.md", path) is not None)


def snapshot(repo, ref, out):
    """Copy all canonical Markdown blobs from the public repository to new out.

    Membership is determined solely by tracked paths, before parsing any links.
    Manifest publication is last; a partial failed directory has no valid manifest.
    Existing output directories are refused. This function never checks out files.
    """
    origin = _git(repo, "remote", "get-url", "origin").decode().strip()
    if not _public_origin(origin):
        raise ValueError("Snapshot requires the explicit public lodestone origin")
    commit = _git(repo, "rev-parse", "--verify", str(ref) + "^{commit}").decode().strip()
    tree = _git(repo, "rev-parse", commit + "^{tree}").decode().strip()
    entries = []
    for raw in _git(repo, "ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
        if not raw:
            continue
        metadata, name = raw.split(b"\t", 1)
        mode, kind, identity = metadata.decode("ascii").split()
        path = _safe_path(name.decode("utf-8"))
        entries.append({"path": path, "mode": mode, "kind": kind, "blob_id": identity})
    entries.sort(key=lambda row: row["path"])
    secondary, exclusions = [], []
    for row in entries:
        path = row["path"]
        if not path.endswith(".md"):
            continue
        reason = _excluded_directory(path)
        if reason:
            exclusions.append({"path": path, "reason": reason})
        elif row["kind"] != "blob" or row["mode"] not in {"100644", "100755"}:
            raise ValueError("Selected Markdown is not a regular Git blob: " + path)
        else:
            secondary.append(path)
    primary = [path for path in secondary if _primary(path)]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    by_path = {row["path"]: row for row in entries}
    files = []
    for path in secondary:
        row = by_path[path]
        # git show of the blob ID cannot read a dirty working-tree replacement.
        raw = _git(repo, "show", row["blob_id"])
        raw.decode("utf-8", errors="strict")
        stored = "sources/" + path
        destination = out / stored
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as stream:
            stream.write(raw)
        files.append({"path": path, "storage_path": stored, "blob_id": row["blob_id"],
                      "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
    manifest = {
        "schema": "lodestone-markdown-snapshot/v1",
        "repository_url": PUBLIC_REPOSITORY,
        "requested_ref": str(ref), "commit": commit, "tree": tree,
        "tracked_paths": [row["path"] for row in entries], "tracked_entries": entries,
        "primary_paths": primary, "secondary_paths": secondary, "files": files,
        "exclusions": exclusions,
        "membership_rules": {
            "primary": ["README.md", "docs/**/*.md", "desktop/README.md",
                        "tools/*/README.md", "orchestrator/README.md"],
            "secondary": "All tracked case-sensitive .md paths outside excluded directories",
            "excluded_subtree": "desktop/runtime/",
            "excluded_directory_names": sorted(VENDOR_DIRECTORIES),
        },
    }
    with (out / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    return manifest


def _remote_identity(href):
    """Strip only fragments from external identities; preserve their queries."""
    parts = urlsplit(href)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))


def normalize_target(href, source_path, manifest, corpus_paths):
    """Return (node identity, kind, normalized path/URL) without filesystem reads."""
    try:
        parts = urlsplit(href)
    except ValueError:
        return "unresolved:" + href, "unresolved", href
    tracked = set(manifest["tracked_paths"])
    local = not parts.scheme and not parts.netloc
    target_path = parts.path
    force_directory = False
    if not local:
        remote = _remote_identity(href)
        repository = urlsplit(manifest["repository_url"])
        segments = parts.path.strip("/").split("/")
        repo_segments = repository.path.strip("/").split("/")
        same_repo = (parts.hostname is not None and parts.hostname.lower() == "github.com"
                     and len(segments) >= 2
                     and [s.lower() for s in segments[:2]] == [s.lower() for s in repo_segments])
        if same_repo and len(segments) == 2:
            local, target_path, force_directory = True, "/", True
        elif same_repo and len(segments) >= 3 and segments[2] in {"blob", "tree"}:
            allowed = {"main", manifest["commit"]}
            if len(segments) < 4 or segments[3] not in allowed:
                return "boundary:" + remote, "boundary", remote
            local = True
            target_path = "/" + "/".join(segments[4:])
            force_directory = segments[2] == "tree"
        else:
            return "external:" + remote, "external", remote
    # Decode exactly once. '+' is a literal filename character, not a space.
    target_path = unquote(target_path, encoding="utf-8", errors="strict")
    if not target_path:
        path = source_path
    elif target_path.startswith("/"):
        path = posixpath.normpath(target_path.lstrip("/"))
    else:
        path = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), target_path))
    force_directory = force_directory or target_path.endswith("/")
    if path == ".":
        path, force_directory = "", True
    if path == ".." or path.startswith("../"):
        return "unresolved:" + path, "unresolved", path
    is_directory = not path or any(item.startswith(path + "/") for item in tracked)
    if force_directory or path not in tracked and is_directory:
        readme = posixpath.join(path, "README.md")
        if readme in tracked:
            path = readme
        else:
            kind = "boundary" if is_directory else "unresolved"
            return kind + ":" + path + "/", kind, path + "/"
    if path not in tracked:
        return "unresolved:" + path, "unresolved", path
    if path not in corpus_paths:
        return "boundary:" + path, "boundary", path
    return "md:" + path, "internal", path


class _HrefCounter(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.count = 0

    def handle_starttag(self, tag, attrs):
        self.count += sum(name.lower() == "href" for name, _ in attrs)

    handle_startendtag = handle_starttag


def _html_hrefs(value):
    parser = _HrefCounter()
    parser.feed(value)
    return parser.count


def _frontmatter(text):
    """Mask a closed leading YAML/TOML block, preserving original line numbers."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].lstrip("\ufeff").strip() not in {"---", "+++"}:
        return text, None
    delimiter = lines[0].lstrip("\ufeff").strip()
    closers = {delimiter, "..."} if delimiter == "---" else {delimiter}
    for index in range(1, len(lines)):
        if lines[index].strip() in closers:
            masked = "".join("\n" if line.endswith("\n") else "" for line in lines[:index + 1])
            return masked + "".join(lines[index + 1:]), (1, index + 1)
    return text, None


def _span(token):
    return {"line_start": token.map[0] + 1, "line_end": token.map[1]} if token.map else {
        "line_start": None, "line_end": None}


def _read_snapshot(snapshot_dir, manifest):
    if manifest.get("schema") != "lodestone-markdown-snapshot/v1":
        raise ValueError("Unsupported snapshot manifest")
    if manifest.get("repository_url") != PUBLIC_REPOSITORY:
        raise ValueError("Expected a public corpus snapshot")
    expected = manifest["secondary_paths"]
    files = manifest["files"]
    if len(expected) != len(set(expected)) or sorted(row["path"] for row in files) != sorted(expected):
        raise ValueError("Snapshot file list does not match secondary membership")
    root = Path(snapshot_dir).resolve()
    result = {}
    for row in files:
        path = _safe_path(row["path"])
        stored = _safe_path(row["storage_path"])
        target = root / stored
        if target.is_symlink() or root not in target.resolve().parents:
            raise ValueError("Snapshot source escapes its root: " + stored)
        raw = target.read_bytes()
        if len(raw) != row["bytes"] or hashlib.sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("Frozen source bytes changed: " + path)
        result[path] = raw.decode("utf-8", errors="strict")
    return result


def extract_arm(snapshot_dir, manifest, arm):
    """Extract ordered link occurrences and exclusions, without graph analysis."""
    if arm not in ARMS:
        raise ValueError("Unknown extraction arm: " + arm)
    if importlib.metadata.version("markdown-it-py") != PARSER_VERSION:
        raise ValueError("Extraction requires markdown-it-py " + PARSER_VERSION)
    all_text = _read_snapshot(snapshot_dir, manifest)
    paths = manifest["secondary_paths"] if arm == "secondary_prose" else manifest["primary_paths"]
    if not set(paths) <= all_text.keys():
        raise ValueError("Selected arm contains an unfrozen document")
    paths = sorted(paths)
    corpus = set(paths)
    parser = MarkdownIt("commonmark", {"linkify": False, "html": True}).enable("table")
    nodes = ["md:" + path for path in paths]
    outgoing = {node: [] for node in nodes}
    links, exclusions, documents = [], [], {}
    total = Counter()
    for path in paths:
        source = "md:" + path
        text = all_text[path]
        original_lines = text.splitlines(keepends=True)
        counts = Counter(source_bytes=len(text.encode("utf-8")))
        parsed_text, frontmatter = _frontmatter(text)
        if frontmatter:
            counts["unsupported_frontmatter_blocks"] += 1
            counts["unsupported_frontmatter_lines"] += frontmatter[1]
            exclusions.append({"source": source, "reason": "unsupported_frontmatter",
                               "line_start": frontmatter[0], "line_end": frontmatter[1]})
        stack = []
        ordinal = 0
        for token in parser.parse(parsed_text):
            if token.nesting == -1:
                if not stack or stack[-1] != token.type.removesuffix("_close"):
                    raise ValueError("Unexpected Markdown block nesting")
                stack.pop()
                continue
            if token.nesting == 1:
                stack.append(token.type.removesuffix("_open"))
            if token.type in {"html_block", "fence", "code_block"}:
                reason = {"html_block": "unsupported_html", "fence": "fenced_code",
                          "code_block": "indented_code"}[token.type]
                counts[reason + "_blocks"] += 1
                row = {"source": source, "reason": reason, **_span(token)}
                if token.type == "html_block":
                    row["href_attributes"] = _html_hrefs(token.content)
                    counts["unsupported_html_href_attributes"] += row["href_attributes"]
                exclusions.append(row)
            if token.type != "inline":
                continue
            counts["inline_blocks"] += 1
            context = list(stack)
            in_list = any(item in {"bullet_list", "ordered_list", "list_item"} for item in stack)
            reason = ("heading" if "heading" in stack else "table" if "table" in stack
                      else "nonparagraph" if "paragraph" not in stack
                      else "list_paragraph" if arm == "primary_paragraph_only" and in_list else None)
            if "paragraph" in stack:
                counts["paragraph_blocks"] += 1
                if reason is None:
                    counts["eligible_paragraph_blocks"] += 1
            children = token.children or []
            for index, child in enumerate(children):
                if child.type in {"html_inline", "code_inline", "image"}:
                    child_reason = {"html_inline": "unsupported_html_inline",
                                    "code_inline": "inline_code", "image": "image"}[child.type]
                    counts[child_reason + "_tokens"] += 1
                    row = {"source": source, "reason": child_reason, "context": context, **_span(token)}
                    if child.type == "html_inline":
                        row["href_attributes"] = _html_hrefs(child.content)
                        counts["unsupported_html_href_attributes"] += row["href_attributes"]
                    exclusions.append(row)
                if child.type != "link_open":
                    continue
                ordinal += 1
                counts["parsed_link_occurrences"] += 1
                end = index + 1
                while end < len(children) and children[end].type != "link_close":
                    end += 1
                if end == len(children):
                    raise ValueError("Unclosed parsed Markdown link")
                label_children = children[index + 1:end]
                label = "".join(c.content for c in label_children if c.type in {"text", "code_inline"})
                only_image = (any(c.type == "image" for c in label_children) and not label.strip())
                href = child.attrGet("href") or ""
                try:
                    target, kind, normalized = normalize_target(href, path, manifest, corpus)
                except UnicodeDecodeError:
                    target, kind, normalized = "unresolved:" + href, "unresolved", href
                excluded_reason = reason or ("image_only_anchor" if only_image else None)
                if excluded_reason is None and target == source:
                    excluded_reason = "self_link"
                included = excluded_reason is None
                row = {"source": source, "target": target, "href": href, "label": label,
                       "status": kind, "normalized_target": normalized,
                       "included": included, "reason": excluded_reason, "ordinal": ordinal,
                       "context": context, "syntax": "autolink" if child.markup == "autolink" else "explicit",
                       "source_block": "".join(original_lines[token.map[0]:token.map[1]]) if token.map else None,
                       **_span(token)}
                links.append(row)
                if included:
                    outgoing[source].append(target)
                    counts["included_link_occurrences"] += 1
                    counts["included_" + kind] += 1
                else:
                    counts["excluded_links_" + excluded_reason] += 1
                    exclusions.append({"source": source, "reason": excluded_reason,
                                       "href": href, "target": target, "ordinal": ordinal,
                                       "context": context, **_span(token)})
        counts["documents_with_outgoing"] = int(bool(outgoing[source]))
        counts["documents_without_outgoing"] = int(not outgoing[source])
        counts["self_only_documents"] = int(not outgoing[source] and counts["excluded_links_self_link"] > 0)
        documents[source] = dict(sorted(counts.items()))
        total.update(counts)
    return {"schema": "lodestone-markdown-extraction/v1", "arm": arm,
            "snapshot_commit": manifest["commit"], "snapshot_tree": manifest["tree"],
            "parser": {"name": "markdown-it-py", "version": PARSER_VERSION,
                       "preset": "commonmark", "enabled_rules": ["table"], "linkify": False},
            "nodes": nodes, "outgoing": outgoing, "links": links, "exclusions": exclusions,
            "primary_starts": ["md:" + path for path in sorted(manifest["primary_paths"])],
            "coverage": {"documents": len(paths), "totals": dict(sorted(total.items())),
                         "by_document": documents}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("snapshot")
    freeze.add_argument("--repo", required=True)
    freeze.add_argument("--ref", default=FROZEN_COMMIT)
    freeze.add_argument("--out", required=True)
    extract = commands.add_parser("extract")
    extract.add_argument("--snapshot", required=True)
    extract.add_argument("--arm", choices=ARMS, required=True)
    extract.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if args.command == "snapshot":
        result = snapshot(args.repo, args.ref, args.out)
        print(json.dumps({"commit": result["commit"], "primary": len(result["primary_paths"]),
                          "secondary": len(result["secondary_paths"])}))
    else:
        directory = Path(args.snapshot)
        manifest = json.loads((directory / "manifest.json").read_text())
        result = extract_arm(directory, manifest, args.arm)
        with Path(args.out).open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
        print(json.dumps(result["coverage"]["totals"], sort_keys=True))


if __name__ == "__main__":
    main()

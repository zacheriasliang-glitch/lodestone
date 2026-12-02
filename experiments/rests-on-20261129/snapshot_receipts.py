#!/usr/bin/env python3
"""Freeze private receipt bytes from immutable Git objects, without checkout writes.

This module does not resolve targets, assign roles, or calculate research outcomes.
The output directory must be new. Failed snapshots remain visibly incomplete.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

SCHEMA = "lodestone-receipt-snapshot/v1"
MAX_RECEIPT_BYTES = 8 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_RECEIPTS = 10000
PRODUCER_PATHS = (
    "AGENTS.md", "README.md", "UNIVERSAL_RECEIPT_POLICY_v1.0.0.md",
    "protocol/LABORATORY_RECEIPT_STANDARD_v1.0.0.md",
    "docs/receipt-publication.md", "tools/machinery/append_receipt.py",
    "src/lodestone_machinery/yggdrasil.py",
)
LIFECYCLE_FILENAME = re.compile(r"^(?P<stamp>\d{8}T\d{6}Z)__(?P<slug>.+?)__(?P<rid>RCP-[0-9A-Za-z-]+)\.md$")
CANONICAL_ID = re.compile(r"^RCP-\d{8}T\d{6}Z-[0-9a-f]{12}$")
RECEIPT_KEYS = ("receipt_id", "operation_name", "receipt_directory_path_set_before_creation",
                "receipt_directory_path_sets_before_creation")
FIELDS = ("files_read", "observed_inputs", "prior_receipts", "prior_receipt",
          "join_predecessors", "approval_reference")
CLASSIFIER_CONTRACT = {
    "version": "receipt-format/v1",
    "location_scope": "all tracked .md files recursively under receipts/; case sensitive",
    "primary_population": "producer-recognized lifecycle filenames; permissive IDs retained",
    "filename_regex": LIFECYCLE_FILENAME.pattern,
    "canonical_id_regex": CANONICAL_ID.pattern,
    "unit_id": "relative repository path",
    "receipt_id": "canonical filename RCP identifier if valid, otherwise relative repository path",
    "receipt_shaped": {"type": "dict", "has_any_key": list(RECEIPT_KEYS)},
    "format_precedence": ["whole-document strict JSON", "declared fenced JSON", "Markdown"],
    "json_selection": "unique filename-ID match, else unique receipt-shaped object; no first-block heuristic",
    "json_fences": "CommonMark-style backtick/tilde fences, >=3 markers, <=3 leading spaces; exact lowercase json info string",
    "encoding": "strict UTF-8; BOM explicitly excluded, not silently normalized",
    "invalid_json": "duplicate keys, nonfinite values, any malformed/unterminated json-labelled fence exclude; never Markdown fallback",
    "ancillary_json": "valid fenced JSON without a receipt-shaped object does not alone change Markdown format",
    "declared_id_mismatch": "flag and retain; no silent identifier replacement",
    "nonregular_git_blob": "preserve inert bytes; exclude from analytical population",
    "source_definitions": {
        "filename": "src/lodestone_machinery/yggdrasil.py:52-53,307-312",
        "receipt_shape": "src/lodestone_machinery/yggdrasil.py:210-235",
        "strict_json": "tools/machinery/append_receipt.py:_unique_object,_validate",
    },
}


def strict_json(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("DUPLICATE_JSON_KEY")
            result[key] = value
        return result
    def nonfinite(value):
        raise ValueError("NONFINITE_JSON")
    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            nonfinite(value)
        return number
    return json.loads(text, object_pairs_hook=unique, parse_constant=nonfinite,
                      parse_float=finite_float)


def fenced_blocks(text):
    """Return fence metadata/payloads and outside lines, without interpreting fields."""
    blocks, outside = [], []
    opened = None
    body = []
    for number, line in enumerate(text.splitlines(), 1):
        if opened is not None:
            char, width, info, first = opened
            if re.fullmatch(r" {0,3}" + re.escape(char) + "{" + str(width) + r",}\s*", line):
                blocks.append({"info": info, "line_start": first, "line_end": number,
                               "closed": True, "text": "\n".join(body)})
                opened, body = None, []
            else:
                body.append(line)
            continue
        match = re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", line)
        if match and not (match[1][0] == "`" and "`" in match[2]):
            opened = (match[1][0], len(match[1]), match[2].strip(), number)
        else:
            outside.append((number, line))
    if opened is not None:
        blocks.append({"info": opened[2], "line_start": opened[3], "line_end": None,
                       "closed": False, "text": "\n".join(body)})
    return blocks, outside


def value_shape(value):
    if value is None:
        return "NULL"
    if type(value) is list:
        if not value:
            return "EMPTY_LIST"
        if all(type(x) is str for x in value):
            return "LIST_STRING"
        if all(type(x) is dict for x in value):
            return "LIST_DICT"
        return "LIST_OTHER"
    return {dict: "DICT", str: "STRING", bool: "BOOLEAN", int: "NUMBER", float: "NUMBER"}.get(type(value), "OTHER")


def shape_inventory(manifest):
    """Only format/exclusion and container-shape counts; no target values/order."""
    rows = manifest["files"]
    eligible = [row for row in rows if row["exclusion"] is None]
    return {
        "schema": "lodestone-receipt-format-inventory/v1", "privacy": "PRIVATE_LOCAL_ONLY",
        "commit": manifest["commit"], "files_manifest_sha256": manifest["files_manifest_sha256"],
        "classifier_contract_sha256": manifest["classifier_contract_sha256"],
        "snapshot_files": len(rows), "nested_files": manifest["nested_receipt_files"],
        "format_counts_including_exclusions": dict(sorted(Counter(r["format"] for r in rows).items())),
        "exclusion_counts": dict(sorted(Counter(r["exclusion"] for r in rows if r["exclusion"]).items())),
        "eligible_format_counts": dict(sorted(Counter(r["format"] for r in eligible).items())),
        "json_field_shapes": {
            field: dict(sorted(Counter(r["field_shapes"][field] for r in eligible if r["format"] == "JSON").items()))
            for field in FIELDS},
        "markdown_field_declarations": {
            field: dict(sorted(Counter(
                "+".join(r["markdown_field_declarations"][field]) or "ABSENT"
                for r in eligible if r["format"] == "MARKDOWN").items()))
            for field in FIELDS},
        "semantic_analysis_performed": False,
    }


def classify_receipt(raw, path, *, regular=True):
    """Classify format/shape only; never inspect a target's role or rank."""
    match = LIFECYCLE_FILENAME.fullmatch(PurePosixPath(path).name)
    filename_id = match["rid"] if match else None
    canonical = bool(filename_id and CANONICAL_ID.fullmatch(filename_id))
    result = {"unit_id": path, "receipt_id": filename_id if canonical else path,
              "filename_receipt_id": filename_id, "canonical_filename_id": canonical,
              "format": "EXCLUDED", "exclusion": None, "document": None,
              "declared_id_mismatch": False}
    if not regular:
        return {**result, "exclusion": "NONREGULAR_GIT_BLOB"}
    if match is None:
        return {**result, "exclusion": "NON_RECEIPT_FILENAME"}
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return {**result, "exclusion": "INVALID_UTF8"}
    # A BOM is not silently stripped from a purported machine-readable document.
    if text.startswith("\ufeff"):
        return {**result, "exclusion": "UTF8_BOM_UNSUPPORTED"}
    whole = None
    try:
        whole = strict_json(text)
        whole_valid = True
    except ValueError as exc:
        whole_valid = False
        whole_error = str(exc)
    selected_document = None
    if whole_valid:
        result.update(format="JSON", json_source="WHOLE_DOCUMENT", json_blocks=0)
        if type(whole) is not dict or not any(k in whole for k in RECEIPT_KEYS):
            return {**result, "exclusion": "NOT_RECEIPT_JSON_OBJECT"}
        selected_document = whole
    elif whole_error in ("DUPLICATE_JSON_KEY", "NONFINITE_JSON") or text.lstrip().startswith(("{", "[")):
        reason = whole_error if whole_error in ("DUPLICATE_JSON_KEY", "NONFINITE_JSON") else "MALFORMED_JSON"
        return {**result, "format": "JSON", "exclusion": reason, "json_source": "WHOLE_DOCUMENT"}
    else:
        blocks, outside = fenced_blocks(text)
        declared = [b for b in blocks if b["info"] == "json"]
        candidates = []
        errors = []
        for block in declared:
            if not block["closed"]:
                errors.append("UNTERMINATED_JSON_FENCE")
                continue
            try:
                document = strict_json(block["text"])
            except ValueError as exc:
                reason = str(exc) if str(exc) in ("DUPLICATE_JSON_KEY", "NONFINITE_JSON") else "MALFORMED_JSON"
                errors.append(reason)
                continue
            if type(document) is dict and any(k in document for k in RECEIPT_KEYS):
                candidates.append((block, document))
        result.update(json_blocks=len(declared), json_receipt_candidates=len(candidates))
        if errors:
            return {**result, "format": "JSON", "exclusion": errors[0], "json_errors": errors}
        exact = [pair for pair in candidates if pair[1].get("receipt_id") == filename_id]
        preferred = exact if exact else candidates
        if len(preferred) > 1:
            return {**result, "format": "JSON", "exclusion": "AMBIGUOUS_RECEIPT_JSON"}
        if preferred:
            block, selected_document = preferred[0]
            result.update(format="JSON", json_source="FENCED", json_line_start=block["line_start"],
                          json_line_end=block["line_end"], json_selection="FILENAME_ID" if exact else "UNIQUE_RECEIPT_SHAPE")
        else:
            declarations = {key: [] for key in FIELDS}
            for _, line in outside:
                found = re.fullmatch(r"- (" + "|".join(FIELDS) + r"):\s*(.*)", line)
                if found:
                    declarations[found[1]].append("INLINE" if found[2] else "BLOCK")
            return {**result, "format": "MARKDOWN", "markdown_field_declarations": declarations}
    result.update(document=selected_document,
                  declared_id_mismatch=("receipt_id" in selected_document and selected_document["receipt_id"] != filename_id),
                  field_shapes={key: value_shape(selected_document[key]) if key in selected_document else "ABSENT" for key in FIELDS},
                  repository_state_before_shape=value_shape(selected_document.get("repository_state_before")))
    return result


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def git(repo, *args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    return subprocess.check_output(["git", "-C", str(repo), *args],
                                   stderr=subprocess.PIPE, env=env)


def safe_path(path):
    path = Path(path).absolute()
    for ancestor in (path, *path.parents):
        if ancestor.is_symlink():
            raise ValueError("Snapshot destination has a symlink component")
    return path


def write_private(path, raw):
    path = safe_path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("xb") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False,
                       allow_nan=False) + "\n").encode("utf-8")


def tree_entries(raw):
    """Parse Git's NUL-delimited tree, keeping case and literal path bytes."""
    entries = []
    for line in raw.split(b"\0"):
        if not line:
            continue
        metadata, name = line.split(b"\t", 1)
        mode, kind, oid = metadata.decode("ascii").split()
        path = name.decode("utf-8", errors="strict")
        parts = PurePosixPath(path).parts
        if path.startswith("/") or ".." in parts or "." in parts or not parts:
            raise ValueError("Unsafe tracked Git path")
        entries.append({"path": path, "git_mode": mode, "object_type": kind,
                        "blob_oid": oid})
    if len({e["path"] for e in entries}) != len(entries):
        raise ValueError("Duplicate Git tree path")
    return entries


def selected(path, scope):
    p = PurePosixPath(path)
    return (p.suffix == ".md" and p.parts[0] == "receipts"
            and (scope == "recursive" or len(p.parts) == 2))


def blob_bytes(repo, entry, object_format, *, bound=MAX_RECEIPT_BYTES):
    if entry["object_type"] != "blob":
        raise ValueError("Selected path is not a Git blob")
    size = int(git(repo, "cat-file", "-s", entry["blob_oid"]).decode("ascii"))
    if size > bound:
        raise ValueError("Git blob exceeds the predeclared byte bound")
    raw = git(repo, "cat-file", "blob", entry["blob_oid"])
    object_hash = hashlib.new(object_format, b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
    if len(raw) != size or object_hash != entry["blob_oid"]:
        raise ValueError("Git blob identity/size check failed")
    return raw


def snapshot(repo, ref, out, *, scope="recursive"):
    """Return a complete manifest; no raw receipt bytes are printed or interpreted."""
    if scope not in ("top_level", "recursive"):
        raise ValueError("Unknown corpus location rule")
    repo = Path(repo).resolve(strict=True)
    root = Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    if root != repo:
        raise ValueError("Repository argument must be its working-tree root")
    if not re.fullmatch(r"[0-9a-f]{40}", ref):
        raise ValueError("Freeze requires an explicit full lowercase 40-hex commit")
    commit = git(repo, "rev-parse", "--verify", ref + "^{commit}").decode().strip()
    if commit != ref:
        raise ValueError("Requested object is not the exact commit")
    object_format = git(repo, "rev-parse", "--show-object-format").decode().strip()
    tree_oid = git(repo, "rev-parse", commit + "^{tree}").decode().strip()
    raw_tree = git(repo, "ls-tree", "-rz", "--full-tree", commit)
    entries = tree_entries(raw_tree)
    chosen = [e for e in entries if selected(e["path"], scope)]
    if not chosen or len(chosen) > MAX_RECEIPTS:
        raise ValueError("Receipt count outside the predeclared snapshot bounds")
    out = safe_path(out)
    if out.exists():
        raise ValueError("Snapshot directory already exists; preserve it")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        write_private(out / "source.git-tree.z", raw_tree)
        write_private(out / "source.commit.raw", git(repo, "cat-file", "commit", commit))
        files = []
        total = 0
        for entry in chosen:
            raw = blob_bytes(repo, entry, object_format)
            total += len(raw)
            if total > MAX_TOTAL_BYTES:
                raise ValueError("Total receipt bytes exceed the predeclared bound")
            # Symlink blobs are preserved as inert regular bytes, never followed.
            relative = "files/" + entry["path"]
            write_private(out / relative, raw)
            regular = entry["git_mode"] in ("100644", "100755")
            classification = classify_receipt(raw, entry["path"], regular=regular)
            files.append({**entry, "blob_id": entry["blob_oid"], "snapshot_path": relative,
                          "bytes": len(raw), "sha256": sha256(raw), "regular_file": regular,
                          "primary_eligible": classification["exclusion"] is None, **classification})
        sources = []
        lookup = {e["path"]: e for e in entries}
        for path in PRODUCER_PATHS:
            entry = lookup.get(path)
            if entry is None:
                continue  # Synthetic repositories need not contain the producer.
            raw = blob_bytes(repo, entry, object_format)
            relative = "producer/" + path
            write_private(out / relative, raw)
            sources.append({**entry, "snapshot_path": relative, "bytes": len(raw), "sha256": sha256(raw)})
        manifest = {
            "schema": SCHEMA, "status": "COMPLETE", "privacy": "PRIVATE_LOCAL_ONLY",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "repository_root": str(repo), "requested_ref": ref, "commit": commit,
            "tree_oid": tree_oid, "object_format": object_format,
            "observed_checkout_head": git(repo, "rev-parse", "HEAD").decode().strip(),
            "observed_checkout_branch": git(repo, "branch", "--show-current").decode().strip(),
            "selection": {"scope": scope, "prefix": "receipts/", "extension": ".md",
                          "case_sensitive": True, "source": "tracked blobs at exact commit",
                          "no_filename_or_content_quality_filter": True},
            "bounds": {"max_receipt_bytes": MAX_RECEIPT_BYTES, "max_total_bytes": MAX_TOTAL_BYTES,
                       "max_receipts": MAX_RECEIPTS},
            "tracked_tree": {"path": "source.git-tree.z", "sha256": sha256(raw_tree),
                             "entries": len(entries), "format": "git ls-tree -rz --full-tree"},
            "files": files, "producer_sources": sources, "total_receipt_bytes": total,
            "nested_receipt_files": sum(len(PurePosixPath(f["path"]).parts) > 2 for f in files),
            "classifier_contract": CLASSIFIER_CONTRACT,
            "classifier_contract_sha256": sha256(json_bytes(CLASSIFIER_CONTRACT)),
            "files_manifest_sha256": sha256(json_bytes(files)),
            "snapshot_code_sha256": sha256(Path(__file__).read_bytes()),
            "python_version": sys.version,
            "analysis_performed": "format and field-shape classification only; no targets, roles, ordering or outcomes computed",
        }
        write_private(out / "format-field-inventory.json", json_bytes(shape_inventory(manifest)))
        write_private(out / "manifest.json", json_bytes(manifest))  # completion marker written last
        return manifest
    except BaseException as exc:
        failure = {"schema": SCHEMA, "status": "INCOMPLETE", "requested_ref": ref,
                   "error_type": type(exc).__name__, "error": str(exc),
                   "partial_bytes_retained": True}
        write_private(out / "SNAPSHOT-FAILED.json", json_bytes(failure))
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--scope", choices=("top_level", "recursive"), default="recursive")
    args = parser.parse_args(argv)
    manifest = snapshot(args.repo, args.ref, args.out, scope=args.scope)
    print(json.dumps({"status": manifest["status"], "commit": manifest["commit"],
                      "manifest": str(Path(args.out).absolute() / "manifest.json"),
                      "receipt_files": len(manifest["files"]),
                      "files_manifest_sha256": manifest["files_manifest_sha256"]}))


if __name__ == "__main__":
    main()

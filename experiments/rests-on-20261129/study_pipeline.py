"""Private receipt pipeline with explicit extraction, audit and analysis stages.

Nothing runs on import and nothing prints targets. build_ledger resolves source
items but computes no H1/H2 aggregate outcome. build_audit_sheet selects evidence
without aggregate role/rank statistics. Graph construction and analyze_ledger_h2
are separate, explicit post-seal operations. No fuzzy identity matching occurs.
"""

from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat

from receipt_parser import (B_FIELDS, P_FIELDS, GitResolver, RCP, clean,
                            parse_receipt, split_pin)
from snapshot_receipts import (CLASSIFIER_CONTRACT, MAX_RECEIPT_BYTES, MAX_RECEIPTS,
                               MAX_TOTAL_BYTES, classify_receipt, json_bytes,
                               safe_path, strict_json, write_private)


class PipelineError(ValueError):
    """Bounded validation failure; messages are codes, not private target text."""


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _identity(kind, *parts):
    payload = json.dumps([kind, *parts], ensure_ascii=False, separators=(",", ":"),
                         sort_keys=True, allow_nan=False).encode("utf-8")
    return kind + ":" + _hash(payload)


def _relative_path(value):
    if not isinstance(value, str) or not value or "\\" in value:
        raise PipelineError("UNSAFE_SNAPSHOT_PATH")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in value.split("/")):
        raise PipelineError("UNSAFE_SNAPSHOT_PATH")
    return path


def _read_regular(path, limit):
    try:
        path = safe_path(path)
        status = path.lstat()
    except (OSError, ValueError) as exc:
        raise PipelineError("SNAPSHOT_FILE_UNAVAILABLE_OR_SYMLINK") from exc
    if not stat.S_ISREG(status.st_mode) or status.st_size > limit:
        raise PipelineError("SNAPSHOT_FILE_TYPE_OR_SIZE")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise PipelineError("SNAPSHOT_FILE_SIZE")
    return raw


def build_ledger(snapshot_root, *, expected_commit, repository_id, repository=None, resolver=None,
                 parser=parse_receipt):
    """Verify a frozen snapshot and return a private, item-level extraction ledger.

    The explicit full commit must match the manifest and resolver. Every frozen
    receipt file is checked by size, SHA256, Git blob hash, pinned path lookup and
    reclassification from raw bytes. The embedded JSON document is never trusted
    instead of its source. Only eligible classified receipts are parsed.

    repository_id is a caller-fixed logical repository identifier. The physical
    repository defaults to the private manifest's repository_root. A supplied
    resolver supports synthetic fixtures; it must implement GitResolver's API.
    Its exact receipt aliases are set from the verified filename classifications.
    parser may be an explicitly retained historical parser for descriptive
    sensitivity. Every returned field metadata key (including declaration_kind
    and matched_label) is preserved unchanged in the ledger and audit sheet.
    No graph or statistical analysis is performed and no files are written.
    """
    if not isinstance(expected_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", expected_commit):
        raise PipelineError("EXACT_COMMIT_REQUIRED")
    if not isinstance(repository_id, str) or not repository_id:
        raise PipelineError("REPOSITORY_ID_REQUIRED")
    if not callable(parser):
        raise PipelineError("PARSER_CALLABLE_REQUIRED")
    root = Path(snapshot_root).absolute()
    manifest_raw = _read_regular(root / "manifest.json", MAX_TOTAL_BYTES)
    try:
        manifest = strict_json(manifest_raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise PipelineError("INVALID_SNAPSHOT_MANIFEST") from exc
    if (not isinstance(manifest, dict) or manifest.get("status") != "COMPLETE"
            or manifest.get("commit") != expected_commit
            or manifest.get("requested_ref") != expected_commit):
        raise PipelineError("SNAPSHOT_PIN_OR_STATUS_MISMATCH")
    files = manifest.get("files")
    if not isinstance(files, list) or len(files) > MAX_RECEIPTS:
        raise PipelineError("INVALID_SNAPSHOT_FILE_LIST")
    if manifest.get("files_manifest_sha256") != _hash(json_bytes(files)):
        raise PipelineError("FILE_MANIFEST_DIGEST_MISMATCH")
    if manifest.get("classifier_contract_sha256") != _hash(json_bytes(CLASSIFIER_CONTRACT)):
        raise PipelineError("CLASSIFIER_CONTRACT_MISMATCH")
    if manifest.get("object_format") not in ("sha1", "sha256"):
        raise PipelineError("UNSUPPORTED_GIT_OBJECT_FORMAT")
    if resolver is None:
        resolver = GitResolver(repository or manifest["repository_root"], expected_commit)
    if resolver.freeze_commit != expected_commit or resolver.revision(expected_commit) != expected_commit:
        raise PipelineError("RESOLVER_PIN_MISMATCH")
    verified = []
    paths, units = set(), set()
    total_bytes = 0
    for row in files:
        if not isinstance(row, dict):
            raise PipelineError("INVALID_SNAPSHOT_FILE_ROW")
        path = str(_relative_path(row.get("path")))
        relative = str(_relative_path(row.get("snapshot_path")))
        if relative != "files/" + path or path in paths or row.get("unit_id") in units:
            raise PipelineError("DUPLICATE_OR_MISMATCHED_SOURCE_PATH")
        if row.get("unit_id") != path:
            raise PipelineError("UNIT_ID_MUST_MATCH_FROZEN_PATH")
        paths.add(path)
        units.add(row["unit_id"])
        raw = _read_regular(root / relative, MAX_RECEIPT_BYTES)
        total_bytes += len(raw)
        if total_bytes > MAX_TOTAL_BYTES:
            raise PipelineError("SNAPSHOT_TOTAL_SIZE")
        if len(raw) != row.get("bytes") or _hash(raw) != row.get("sha256"):
            raise PipelineError("SNAPSHOT_SHA256_OR_SIZE_MISMATCH")
        blob = hashlib.new(manifest["object_format"], b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
        if blob != row.get("blob_id"):
            raise PipelineError("SNAPSHOT_BLOB_MISMATCH")
        found = resolver.lookup(expected_commit, path)
        if not found or found.get("blob_id") != blob or found.get("object_type") != "blob":
            raise PipelineError("PINNED_GIT_PATH_BLOB_MISMATCH")
        regular = row.get("git_mode") in ("100644", "100755")
        if row.get("regular_file") is not regular:
            raise PipelineError("REGULAR_FILE_FLAG_MISMATCH")
        classified = classify_receipt(raw, path, regular=regular)
        if any(row.get(key) != value for key, value in classified.items()):
            raise PipelineError("RAW_CLASSIFICATION_MISMATCH")
        if row.get("primary_eligible") is not (classified["exclusion"] is None):
            raise PipelineError("ELIGIBILITY_FLAG_MISMATCH")
        verified.append((row, classified, raw))
    if total_bytes != manifest.get("total_receipt_bytes"):
        raise PipelineError("SNAPSHOT_TOTAL_BYTES_MISMATCH")
    aliases = defaultdict(list)
    for row, classified, _ in verified:
        identifier = classified.get("filename_receipt_id")
        if classified["exclusion"] is None and identifier and RCP.fullmatch(identifier):
            aliases[identifier].append(row["path"])
    aliases = {key: sorted(values) for key, values in sorted(aliases.items())}
    if resolver.receipt_ids and resolver.receipt_ids != aliases:
        raise PipelineError("RESOLVER_ALIAS_CONTRACT_MISMATCH")
    resolver.receipt_ids = aliases
    receipts, excluded = [], []
    for row, classified, raw in sorted(verified, key=lambda entry: entry[0]["path"]):
        source = {key: row[key] for key in ("path", "unit_id", "receipt_id", "blob_id", "sha256", "snapshot_path")}
        if classified["exclusion"] is not None:
            excluded.append({**source, "format": classified["format"], "exclusion": classified["exclusion"]})
            continue
        format_name = classified["format"].lower()
        text = raw.decode("utf-8")
        document = classified["document"] if format_name == "json" else text
        parsed = parser(document, format_name, row["receipt_id"], resolver)
        dict_fields = ([name for name in (*B_FIELDS, *P_FIELDS) if isinstance(document.get(name), dict)]
                       if format_name == "json" else [])
        list_fields = [name for name, field in parsed["fields"].items()
                       if field["shape"] == "ORDERED"
                       and (format_name == "markdown" or isinstance(document.get(name), list))]
        receipts.append({**source, "format": format_name, "raw_text": text,
                         "dict_shaped_fields": dict_fields, "supported_list_fields": list_fields,
                         "parsed": parsed})
    return {"schema": "lodestone-rests-on-ledger/v1", "privacy": "PRIVATE_LOCAL_ONLY",
            "repository_id": repository_id, "freeze_commit": expected_commit,
            "snapshot_manifest_sha256": _hash(manifest_raw),
            "files_manifest_sha256": manifest["files_manifest_sha256"],
            "receipts": receipts, "excluded_files": excluded,
            "outcomes_computed": False,
            "stage": "item extraction only; no aggregate role/order statistics or graph outcomes"}


def build_audit_sheet(ledger):
    """Select fixed hash samples plus declared shape/free-text coverage cases.

    FREE_TEXT-heavy means >= 50% of a nonempty supported list's occurrences have
    resolution FREE_TEXT. UNKNOWN role or MISSING path alone does not trigger it.
    JSON scalar P strings are not lists; Markdown ORDERED fields are item lists.
    Dict fields trigger selection even when unsupported and containing no items.
    """
    receipts = ledger["receipts"]
    reasons = defaultdict(list)
    for format_name in ("markdown", "json"):
        candidates = sorted((row for row in receipts if row["format"] == format_name),
                            key=lambda row: (_hash(row["receipt_id"].encode("utf-8")),
                                             row["receipt_id"], row["unit_id"]))
        for row in candidates[:5]:
            reasons[row["unit_id"]].append({"kind": "five_smallest_receipt_id_hashes", "format": format_name})
    for row in receipts:
        for name in sorted(row["dict_shaped_fields"]):
            reasons[row["unit_id"]].append({"kind": "dict_shaped_field", "field": name})
        for name in sorted(row["supported_list_fields"]):
            items = row["parsed"]["fields"][name]["items"]
            free = sum(item["resolution"] == "FREE_TEXT" for item in items)
            if items and 2 * free >= len(items):
                reasons[row["unit_id"]].append({"kind": "free_text_heavy_supported_list", "field": name,
                                                "free_text_items": free, "list_occurrences": len(items)})
    selected = [{"selection_reasons": reasons[row["unit_id"]], "receipt": deepcopy(row)}
                for row in sorted(receipts, key=lambda entry: entry["unit_id"]) if reasons[row["unit_id"]]]
    return {"schema": "lodestone-rests-on-audit-sheet/v1", "privacy": "PRIVATE_LOCAL_ONLY",
            "snapshot_manifest_sha256": ledger["snapshot_manifest_sha256"],
            "freeze_commit": ledger["freeze_commit"], "selected_receipts": selected,
            "blinding": "Per-item raw text, rank, role and resolution visible; no aggregate H1/H2 outcomes.",
            "aggregate_outcomes_included": False}


def h1_units(ledger, *, format_name=None, selected_declaration_kind=None):
    """Return selected lists, including selected singletons; infer no fallback.

    Receipts with no parser-selected H1 list remain in ledger with their original
    exclusion. Duplicate H1 receipt IDs refuse rather than silently changing the
    declared hash seed identity or counting one ID twice.
    selected_declaration_kind optionally filters the exact parser metadata value
    on the chosen B field; it never changes field precedence or creates a list.
    """
    if format_name not in (None, "markdown", "json"):
        raise PipelineError("INVALID_FORMAT_FILTER")
    result = []
    seen = set()
    for row in sorted(ledger["receipts"], key=lambda entry: entry["unit_id"]):
        if format_name is not None and row["format"] != format_name:
            continue
        if selected_declaration_kind is not None:
            chosen = row["parsed"].get("selected_field")
            field = row["parsed"]["fields"].get(chosen, {})
            if field.get("declaration_kind") != selected_declaration_kind:
                continue
        unit = row["parsed"]["h1_unit"]
        if unit is None:
            continue
        if unit["receipt_id"] in seen:
            raise PipelineError("DUPLICATE_H1_RECEIPT_ID")
        seen.add(unit["receipt_id"])
        result.append(deepcopy(unit))
    return result


def _target_node(item, source, field, occurrence, ledger, frozen, projection, relation):
    repository = ledger["repository_id"]
    resolution = item["resolution"]
    path, revision, blob = item.get("path"), item.get("revision"), item.get("blob_id")
    common = {"role": item["role"], "resolution": resolution, "path": path,
              "role_states": [item["role"]], "resolution_states": [resolution],
              "repository_id": repository, "observed_versions": [{
                  "revision": revision, "blob_id": blob, "resolution": resolution,
                  "revision_input": deepcopy(item.get("revision_input")),
                  "revision_provenance": item.get("revision_provenance")}]}
    is_receipt = bool(path and path.startswith("receipts/"))
    if (relation == "B" and projection == "logical" and path and item.get("path_like")
            and not is_receipt and resolution in ("RESOLVED", "MISSING", "UNRESOLVED_REVISION")):
        terminal = ("OBSERVED_ROOT" if resolution == "RESOLVED" else
                    "MISSING_OR_OUT_OF_CORPUS" if resolution == "MISSING" else resolution)
        return _identity("repository-path", repository, path), {
            **common, "kind": "logical_repository_path", "terminal_class": terminal,
            "address_resolution_uncertain": resolution != "RESOLVED",
            "interpretation": "Requested-document citation identity; resolution is not proof of evidential support."
        }, "LOGICAL_NONRECEIPT_CITATION"
    if resolution == "RESOLVED":
        candidate = frozen.get(path)
        if candidate is not None and blob is not None and blob == candidate["blob_id"]:
            return candidate["unit_id"], common, "SAME_FROZEN_RECEIPT_BLOB"
        if is_receipt:
            node = _identity("receipt-boundary", repository, revision, path)
            reason = "RECEIPT_BLOB_DIFFERS" if candidate is not None else "RECEIPT_NOT_IN_PARSED_FROZEN_POPULATION"
            return node, {**common, "kind": "versioned_receipt_boundary",
                          "terminal_class": "MISSING_OR_OUT_OF_CORPUS", "boundary_reason": reason,
                          "revision": revision, "blob_id": blob}, reason
        # A supported P reference must identify a receipt, not an arbitrary file.
        if relation == "P":
            raise PipelineError("SUPPORTED_P_REFERENCE_NOT_A_RECEIPT")
        node = _identity("repository-artifact", repository, revision, path)
        return node, {**common, "kind": "versioned_repository_artifact",
                      "terminal_class": "OBSERVED_ROOT"}, "NONRECEIPT_BASIS_TARGET"
    if resolution in ("FREE_TEXT", "AMBIGUOUS_TARGET", "UNRESOLVED_REVISION"):
        # No definite shared target address exists: retain an occurrence-specific
        # unresolved endpoint rather than inventing a shared conceptual hub.
        key = (repository, source, field, occurrence, resolution)
        terminal_class = resolution
    else:
        key = (repository, resolution, revision, path or item["selected_string"])
        terminal_class = "MISSING_OR_OUT_OF_CORPUS"
    return _identity("unresolved-target", *key), {
        **common, "kind": "unresolved_or_external_target", "terminal_class": terminal_class,
        "selected_string": item["selected_string"], "revision_input": deepcopy(item.get("revision_input")),
        "alternatives": deepcopy(item.get("alternatives", []))}, resolution


def _frozen_indexes(ledger):
    receipts = sorted(ledger["receipts"], key=lambda entry: entry["unit_id"])
    frozen = {row["path"]: row for row in receipts}
    if len(frozen) != len(receipts) or len({row["unit_id"] for row in receipts}) != len(receipts):
        raise PipelineError("DUPLICATE_FROZEN_RECEIPT_SOURCE")
    aliases = defaultdict(list)
    for row in receipts:
        if RCP.fullmatch(row["receipt_id"]):
            aliases[row["receipt_id"]].append(row)
    return receipts, frozen, aliases


def _frozen_p_citation(item, ledger, frozen, aliases):
    """Return a citation-identity decision, never reinterpret context bytes."""
    _, pin, conflicting = split_pin(clean(item["raw"]))
    if conflicting:
        return {"target": None, "reason": "CONFLICTING_ITEM_PINS", "metadata": None}
    if pin is not None:
        return {"target": None, "reason": "EXPLICIT_ITEM_PIN", "metadata": None}
    if (item["resolution"] not in ("RESOLVED", "MISSING", "UNRESOLVED_REVISION")
            or not item.get("path_like")):
        return {"target": None, "reason": "INELIGIBLE_CITATION_RESOLUTION", "metadata": None}
    canonical = item.get("canonical_receipt_reference")
    if canonical:
        candidates = aliases.get(canonical, []) if RCP.fullmatch(canonical) else []
        if len(candidates) != 1:
            return {"target": None, "reason": "NONUNIQUE_OR_UNKNOWN_CANONICAL_RECEIPT", "metadata": None}
        candidate = candidates[0]
        if item.get("path") != candidate["path"]:
            return {"target": None, "reason": "CITATION_PATH_ID_MISMATCH", "metadata": None}
        basis = "UNIQUE_CANONICAL_RECEIPT_ID"
    else:
        path = item.get("path")
        candidate = frozen.get(path) if path and path.startswith("receipts/") else None
        if candidate is None:
            return {"target": None, "reason": "PATH_NOT_IN_FROZEN_RECEIPTS", "metadata": None}
        basis = "EXACT_NORMALIZED_RECEIPT_PATH"
    return {"target": candidate["unit_id"], "reason": "UNPINNED_FROZEN_RECEIPT_CITATION",
            "metadata": {"p_target_policy": "frozen-citation", "identity_basis": basis,
                         "path": candidate["path"], "unit_id": candidate["unit_id"],
                         "repository_id": ledger["repository_id"],
                         "observed_snapshot_commit": ledger["freeze_commit"],
                         "observed_snapshot_blob_id": candidate["blob_id"],
                         "provenance": "FROZEN_CITATION_BODY_OBSERVED_NOW",
                         "historical_bytes_claimed": False}}


def resolve_frozen_p_citation(item, ledger):
    """Inspect one parsed P citation without constructing or analyzing a graph.

    A null target means that the frozen-citation exception does not apply; use
    the original context/version rules. Raw explicit/conflicting pins always
    take priority. The item and its original resolution metadata are unchanged.
    """
    _, frozen, aliases = _frozen_indexes(ledger)
    return _frozen_p_citation(item, ledger, frozen, aliases)


def _p_target(item, source, field, occurrence, ledger, frozen, aliases, policy):
    citation = (_frozen_p_citation(item, ledger, frozen, aliases)
                if policy == "frozen-citation" else None)
    if citation is not None and citation["target"] is not None:
        observed = citation["metadata"]
        metadata = {"role": item["role"], "resolution": "RESOLVED", "path": observed["path"],
                    "role_states": [item["role"]], "resolution_states": ["RESOLVED"],
                    "repository_id": ledger["repository_id"], "observed_versions": [{
                        "revision": observed["observed_snapshot_commit"],
                        "blob_id": observed["observed_snapshot_blob_id"], "resolution": "RESOLVED",
                        "revision_input": ledger["freeze_commit"],
                        "revision_provenance": observed["provenance"]}]}
        return {"target": citation["target"], "reason": citation["reason"], "metadata": metadata,
                "edge_included": True, "citation_identity": citation}
    if not item["p_reference_supported"]:
        return {"target": None, "reason": "UNSUPPORTED_P_REFERENCE", "metadata": None,
                "edge_included": False, "citation_identity": citation}
    target, metadata, reason = _target_node(item, source, field, occurrence, ledger,
                                          frozen, "versioned", "P")
    return {"target": target, "reason": reason, "metadata": metadata,
            "edge_included": True, "citation_identity": citation}


def resolve_p_target(item, ledger, *, source, field=None, occurrence=None, p_target_policy="context"):
    """Return one effective P target/reason/metadata for a pre-outcome audit.

    source is the frozen unit_id, not a possibly duplicated receipt ID. Defaults
    for field and occurrence come from the parsed item. No graph or aggregate is
    built, and the original item's context resolution is never modified.
    """
    if p_target_policy not in ("context", "frozen-citation"):
        raise PipelineError("INVALID_P_TARGET_POLICY")
    _, frozen, aliases = _frozen_indexes(ledger)
    return _p_target(item, source, field if field is not None else item["field"],
                     occurrence if occurrence is not None else item["occurrence"], ledger,
                     frozen, aliases, p_target_policy)


def build_graph(ledger, *, relation, projection="logical", p_target_policy="context"):
    """Construct private typed topology after the extraction/audit stage.

    All parsed receipt sources are starts. Only this relation's referenced targets
    are added. B logical targets collapse recognized nonreceipt citations by
    repo/path, including MISSING/UNRESOLVED_REVISION citations. Their resolution
    state set remains explicit, and mixed/uncertain identity is not proof of basis.
    B versioned targets retain repo/commit/path. The default context P policy
    joins frozen outgoing edges only through exact path plus equal Git blob ID.
    frozen-citation P additionally joins unpinned exact normalized receipt paths
    or unique canonical IDs to their frozen bodies, labelled observed now, with
    the original context resolution preserved on each occurrence. Explicit or
    conflicting item pins retain context/version handling. Unsupported P text
    creates no topology edge. B accepts only the default context policy.

    Outside the logical nonreceipt exception, FREE_TEXT, AMBIGUOUS_TARGET and
    UNRESOLVED_REVISION are occurrence-specific unresolved endpoints;
    addressable missing/external targets retain identity.
    This explicit identity policy belongs to the pre-run graph contract.
    """
    if relation not in ("B", "P") or projection not in ("logical", "versioned"):
        raise PipelineError("INVALID_GRAPH_RELATION_OR_PROJECTION")
    if p_target_policy not in ("context", "frozen-citation"):
        raise PipelineError("INVALID_P_TARGET_POLICY")
    if relation == "B" and p_target_policy != "context":
        raise PipelineError("P_TARGET_POLICY_REQUIRES_P_RELATION")
    receipts, frozen, aliases = _frozen_indexes(ledger)
    nodes = {row["unit_id"]: {"kind": "frozen_receipt", "terminal_class": "OBSERVED_ROOT",
                              "role": "PRECEDENT", "path": row["path"], "blob_id": row["blob_id"],
                              "role_states": ["PRECEDENT"], "resolution_states": ["RESOLVED"],
                              "resolution": "RESOLVED",
                              "revision": ledger["freeze_commit"], "receipt_id": row["receipt_id"],
                              "observed_versions": [{"revision": ledger["freeze_commit"], "blob_id": row["blob_id"],
                                                     "resolution": "RESOLVED",
                                                     "revision_input": ledger["freeze_commit"],
                                                     "revision_provenance": "FROZEN_SOURCE"}]}
             for row in receipts}
    pairs = Counter()
    occurrences, unsupported, unsupported_fields = [], [], []
    fields = B_FIELDS if relation == "B" else P_FIELDS
    for row in receipts:
        source = row["unit_id"]
        for name in fields:
            field = row["parsed"]["fields"].get(name)
            if field is None:
                continue
            if field["shape"] not in ("ORDERED", "UNORDERED"):
                unsupported_fields.append({"source": source, "field": name, "shape": field["shape"],
                                           "raw_value": deepcopy(field["raw_value"])})
                continue
            for item in field["items"]:
                record = {"source": source, "relation": relation, "field": name,
                          "occurrence": item["occurrence"], "rank": item["rank"], "item": deepcopy(item)}
                if relation == "P":
                    decision = _p_target(item, source, name, item["occurrence"], ledger,
                                         frozen, aliases, p_target_policy)
                    if decision["citation_identity"] is not None:
                        record["citation_identity"] = decision["citation_identity"]
                    if not decision["edge_included"]:
                        record.update(target=None, edge_included=False, reason=decision["reason"])
                        occurrences.append(record)
                        unsupported.append(deepcopy(record))
                        continue
                    target, metadata, reason = (decision[key] for key in ("target", "metadata", "reason"))
                else:
                    target, metadata, reason = _target_node(item, source, name, item["occurrence"], ledger,
                                                            frozen, projection, relation)
                if target not in nodes:
                    nodes[target] = metadata
                else:
                    current = nodes[target]
                    versions = {json.dumps(value, sort_keys=True): value for value in current["observed_versions"] + metadata["observed_versions"]}
                    current["observed_versions"] = [versions[key] for key in sorted(versions)]
                    current["resolution_states"] = sorted(set(current["resolution_states"] + metadata["resolution_states"]))
                    current["resolution"] = current["resolution_states"][0] if len(current["resolution_states"]) == 1 else "MIXED"
                    current["role_states"] = sorted(set(current["role_states"] + metadata["role_states"]))
                    if current["kind"] != "frozen_receipt":
                        current["role"] = current["role_states"][0] if len(current["role_states"]) == 1 else "AMBIGUOUS"
                    if current["kind"] == "logical_repository_path":
                        current["address_resolution_uncertain"] = current["resolution_states"] != ["RESOLVED"]
                        if len(current["resolution_states"]) > 1:
                            current["terminal_class"] = "MIXED_RESOLUTION"
                pairs[(source, target)] += 1
                record.update(target=target, edge_included=True, reason=reason)
                occurrences.append(record)
    return {"schema": "lodestone-rests-on-graph/v1", "privacy": "PRIVATE_LOCAL_ONLY",
            "relation": relation, "projection": projection, "repository_id": ledger["repository_id"],
            "p_target_policy": p_target_policy if relation == "P" else None,
            "freeze_commit": ledger["freeze_commit"], "start_nodes": [row["unit_id"] for row in receipts],
            "nodes": {node: nodes[node] for node in sorted(nodes)},
            "edges": [{"relation": relation, "source": source, "target": target, "occurrences": count}
                      for (source, target), count in sorted(pairs.items())],
            "occurrences": occurrences, "unsupported_references": unsupported,
            "unsupported_reference_count": len(unsupported), "unsupported_fields": unsupported_fields,
            "unsupported_field_count": len(unsupported_fields),
            "identity_note": ("Unpinned exact P citations join unique frozen receipt bodies observed now; original context resolution is retained, and historical bytes are not asserted. Explicit/conflicting pins keep context/version handling."
                              if p_target_policy == "frozen-citation" else
                              "Receipt outgoing edges join only exact frozen path+blob bytes. Unknown textual identities are not guessed."),
            "observed_root_note": "No represented onward edge is not proof that no unsupported or uncaptured dependency exists."}


def analyze_ledger_h2(ledger, *, relation, projection="logical", p_target_policy="context"):
    """Explicit post-seal outcome operation; never called by ledger/audit builders."""
    from analysis import analyze_h2
    graph = build_graph(ledger, relation=relation, projection=projection, p_target_policy=p_target_policy)
    result = analyze_h2(graph["nodes"], graph["edges"], start_nodes=graph["start_nodes"])
    return {"schema": "lodestone-rests-on-pipeline-h2/v1", "privacy": "PRIVATE_LOCAL_ONLY",
            "relation": relation, "projection": projection, "graph_sha256": _hash(json_bytes(graph)),
            "p_target_policy": graph["p_target_policy"],
            "summary": result["relations"][relation],
            "unsupported_reference_count": graph["unsupported_reference_count"],
            "unsupported_field_count": graph["unsupported_field_count"]}


def write_private_json(path, value):
    """Write a new private artifact exclusively; refuse overwrites and symlinks."""
    write_private(Path(path), json_bytes(value))

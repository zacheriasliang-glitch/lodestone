"""Frozen-contract receipt fields, literal paths and revision-aware resolution.

No outcomes are computed here. All raw evidence belongs in the private ledger.
"""
import hashlib
import json
import posixpath
import re
import subprocess
from pathlib import Path, PurePosixPath

RCP = re.compile(r"^RCP-\d{8}T\d{6}Z-[0-9a-f]{12}$")
B_FIELDS = ("files_read", "observed_inputs")
P_FIELDS = ("prior_receipts", "prior_receipt", "join_predecessors", "approval_reference")
FIELDS = B_FIELDS + P_FIELDS
GOVERNANCE = (
    r"^(.+/)?AGENTS\.md$", r"^protocol/[^/]+\.md$",
    r"^LABORATORY_CONSTITUTION\.md$", r"^LABORATORY_SCOPE\.md$",
    r"^LABORATORY_SCOPE_ADOPTION_\d+\.md$", r"^INTERACTION_PROTOCOL\.md$",
    r"^GOVERNANCE_RECEIPT\.md$", r"^GOVERNANCE_PROPOSAL_\d+_AMENDMENT_\d+\.md$",
    r"^UNIVERSAL_RECEIPT_POLICY_v[0-9.]+\.md$", r"^docs/records\.md$",
)
ORIENTATION = (r"^(.+/)?README\.md$", r"^(.+/)?CURRENT_STATE\.md$",
               r"^node\.md$", r"^LEGACY_EXPERIMENT_EVIDENCE_INDEX\.md$",
               r"^(.+/)?CHECKPOINT[^/]*\.md$")
HOST_TEXT = re.compile(
    r"^(explicit |the )?(user|host|mooncat)('s)?\b.{0,80}"
    r"\b(decision|prompt|ruling|instruction|approval|request|directive)\b", re.I)


def clean(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == chr(96):
        value = value[1:-1].strip()
    return value


def split_pin(value):
    pins = []
    while True:
        match = re.fullmatch(r"(.*) \(commit ([0-9a-fA-F]{40})\)", value)
        if not match:
            match = re.fullmatch(r"(.*)@([0-9a-fA-F]{40})", value)
        if not match:
            break
        value = match[1]
        pins.append(match[2].lower())
    return value, pins[0] if len(set(pins)) == 1 else None, len(set(pins)) > 1


def candidate_strings(value):
    """Literal, trailing annotation, line locator, annotation then locator."""
    result = [value]
    annotation = re.fullmatch(r"(?P<p>\S(?:.*\S)?) \((?P<note>[^()]*)\)", value)
    line = re.fullmatch(r"(.+?):(\d+)(-\d+)?", value)
    if annotation:
        result.append(annotation["p"])
    if line:
        result.append(line[1])
    if annotation:
        line = re.fullmatch(r"(.+?):(\d+)(-\d+)?", annotation["p"])
        if line:
            result.append(line[1])
    return list(dict.fromkeys(result))


class GitResolver:
    def __init__(self, repository, freeze_commit, receipt_ids=None, historical_roots=()):
        self.repository = Path(repository).resolve()
        self.freeze_commit = freeze_commit
        self.receipt_ids = receipt_ids or {}
        if any(not isinstance(root, str) or not root.startswith("/") or
               posixpath.normpath(root) != root or root == "/" for root in historical_roots):
            raise ValueError("Historical roots must be exact absolute directory paths")
        self.historical_roots = tuple(sorted(set(historical_roots), key=lambda root: (-len(root), root)))
        self._revisions = {}
        self._trees = {}

    def git(self, *args):
        return subprocess.run(
            ["git", "--no-replace-objects", "-C", str(self.repository), *args],
            capture_output=True, check=False)

    def revision(self, value):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{12,40}", value):
            return None
        if value not in self._revisions:
            result = self.git("rev-parse", "--verify", value + "^{commit}")
            found = result.stdout.decode().strip()
            self._revisions[value] = found if result.returncode == 0 and re.fullmatch(
                r"[0-9a-f]{40}", found) else None
        return self._revisions[value]

    def lookup(self, commit, path):
        if commit not in self._trees:
            result = self.git("ls-tree", "-r", "-t", "-z", commit)
            if result.returncode:
                raise ValueError("Cannot read declared Git tree")
            tree = {}
            for line in result.stdout.split(b"\0"):
                if not line:
                    continue
                meta, name = line.split(b"\t", 1)
                mode, kind, oid = meta.decode("ascii").split()
                tree[name.decode("utf-8")] = {"blob_id": oid, "object_type": kind}
            self._trees[commit] = tree
        return self._trees[commit].get(path)

    def path(self, value):
        if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", value):
            return None, "EXTERNAL"
        if re.match(r"^[A-Za-z]:[/\\]", value) or value.startswith("~/"):
            return None, "PRIVATE_HOST"
        if value.startswith("/"):
            normalized = posixpath.normpath(value)
            root = str(self.repository)
            if not normalized.startswith(root + "/"):
                return None, "PRIVATE_HOST"
            value = normalized[len(root) + 1:]
        normalized = posixpath.normpath(value)
        if normalized in ("", ".", "..") or normalized.startswith("../"):
            return None, "FREE_TEXT"
        return normalized, None

    def historical_alias(self, value, context_present, context_revision):
        """Apply only caller-evidenced roots and a verified receipt context head.

        An item pin alone cannot establish the receipt's historical repository
        identity. Absent, malformed and unavailable context all retain PRIVATE_HOST.
        The original raw value and the applied root remain in the private ledger.
        """
        if not value.startswith("/") or not context_present or not self.revision(context_revision):
            return value, None
        normalized = posixpath.normpath(value)
        for root in getattr(self, "historical_roots", ()):
            if normalized.startswith(root + "/"):
                return normalized[len(root) + 1:], root
        return value, None


def normalize(raw, resolver, context_present=False, context_revision=None):
    value, item_pin, conflicting = split_pin(clean(raw))
    explicit = item_pin is not None or context_present or conflicting
    revision_value = item_pin if item_pin is not None else context_revision
    revision = None if conflicting else resolver.revision(
        revision_value if explicit else resolver.freeze_commit)
    provenance = "ITEM_PIN" if item_pin else (
        "DECLARED_CONTEXT" if explicit else "SNAPSHOT_RESOLUTION")
    result = {"raw": raw, "selected_string": value, "revision_input": revision_value,
              "revision": revision, "revision_provenance": provenance,
              "alternatives": [], "path": None, "blob_id": None,
              "canonical_receipt_reference": value if RCP.fullmatch(value) else None}
    # Apply the exact alias rule to every documented normalization candidate.
    strings = candidate_strings(value)
    candidates = []
    for string in strings:
        canonical = string if RCP.fullmatch(string) else None
        aliases = resolver.receipt_ids.get(string, []) if canonical else []
        if canonical and len(aliases) != 1:
            path, failure = None, "AMBIGUOUS_TARGET" if aliases else "MISSING"
        else:
            address, root_alias = resolver.historical_alias(
                aliases[0] if canonical else string, context_present, context_revision)
            path, failure = resolver.path(address)
        if canonical and len(aliases) != 1:
            root_alias = None
        found = resolver.lookup(revision, path) if revision and path and not failure else None
        candidates.append({"string": string, "path": path, "failure": failure, "found": found,
                           "canonical": canonical, "aliases": aliases, "root_alias": root_alias})
    literal = candidates[0]
    matches = [c for c in candidates if c["found"]]
    if literal["found"]:
        chosen = literal
        result["alternatives"] = [c["path"] for c in matches if c["path"] != chosen["path"]]
    elif len({c["path"] for c in matches}) > 1 or any(c["failure"] == "AMBIGUOUS_TARGET" for c in candidates):
        return dict(result, resolution="AMBIGUOUS_TARGET", path_like=True,
                    alternatives=[c["path"] for c in matches] + [
                        p for c in candidates if c["failure"] == "AMBIGUOUS_TARGET" for p in c["aliases"]])
    elif matches:
        chosen = matches[0]
    else:
        # Without an existing target, preserve the literal unless a documented
        # stripping form produces the only path-like representation.
        chosen = next((c for c in candidates if c["string"] and
                       not any(ch.isspace() for ch in c["string"])), literal)
    path_like = bool(chosen["found"]) or bool(chosen["string"]) and not any(
        ch.isspace() for ch in chosen["string"])
    resolution = chosen["failure"] if chosen["failure"] in (
        "EXTERNAL", "PRIVATE_HOST", "FREE_TEXT") else (
        "FREE_TEXT" if not path_like else
        "UNRESOLVED_REVISION" if not revision else chosen["failure"] or
        ("RESOLVED" if chosen["found"] else "MISSING" if path_like else "FREE_TEXT"))
    result.update(selected_string=chosen["string"], path=chosen["path"],
                  path_like=path_like, resolution=resolution,
                  lexical_kind="FREE_TEXT" if not path_like else chosen["failure"] or "PATH",
                  historical_root_alias=chosen["root_alias"],
                  canonical_receipt_reference=chosen["canonical"],
                  blob_id=chosen["found"]["blob_id"] if chosen["found"] else None,
                  object_type=chosen["found"]["object_type"] if chosen["found"] else None)
    return result


def role(item):
    if item["resolution"] == "AMBIGUOUS_TARGET":
        return "AMBIGUOUS"
    path = item.get("path") or ""
    if item.get("canonical_receipt_reference") or (
            item.get("path_like") and re.fullmatch(r"receipts/.+", path)):
        return "PRECEDENT"
    if item.get("path_like") and any(re.fullmatch(p, path) for p in GOVERNANCE):
        return "GOVERNANCE"
    if item.get("path_like") and re.fullmatch(r"HOST_(DISPOSITION|REVIEW)__[^/]+\.md", path):
        return "HOST"
    if item.get("lexical_kind") == "FREE_TEXT" and HOST_TEXT.search(clean(item["raw"])):
        return "HOST"
    if item.get("path_like") and any(re.fullmatch(p, path) for p in ORIENTATION):
        return "ORIENTATION"
    if item["resolution"] == "RESOLVED":
        return "SUBSTANCE"
    return "UNKNOWN"


def markdown_fields(text):
    fields = {}
    fence = None
    active = None
    for line_number, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        marker = re.match(r"^(" + chr(96) + r"{3,}|~{3,})(.*)$", stripped)
        if fence:
            if active and fields[active]["items"]:
                fields[active]["items"][-1]["raw_lines"].append(line)
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= fence[1] and not marker[2].strip():
                fence = None
            continue
        if marker:
            fence = (marker[1][0], len(marker[1]))
            if len(line) - len(stripped) < 2:
                active = None
            elif active and fields[active]["items"]:
                fields[active]["items"][-1]["raw_lines"].append(line)
            continue
        match = re.fullmatch(r"- (" + "|".join(FIELDS) + r"):\s*(.*)", line)
        if match:
            name, inline = match.groups()
            if name in fields:
                fields[name]["duplicate"] = True
            else:
                fields[name] = {"items": [], "duplicate": False}
            active = name
            if inline:
                fields[name]["items"].append({"value": inline, "raw_lines": [line],
                                               "line": line_number})
            continue
        if not line.strip():
            continue
        if active and line.startswith("  - "):
            fields[active]["items"].append({"value": line[4:], "raw_lines": [line],
                                            "line": line_number})
        elif active and line.startswith("  "):
            if fields[active]["items"]:
                fields[active]["items"][-1]["raw_lines"].append(line)
        else:
            active = None
    return fields


def field_values(name, value, format_name):
    if format_name == "markdown":
        if value.get("duplicate") or name in ("prior_receipt", "approval_reference") and len(value["items"]) > 1:
            return "UNRESOLVED_SHAPE", []
        return value.get("shape", "ORDERED"), value["items"]
    if name == "files_read":
        if isinstance(value, dict):
            return "DICT_CANDIDATE", [{"value": k, "raw_value": v} for k, v in value.items()]
        if isinstance(value, list) and all(isinstance(v, dict) and len(set(v) & {"path", "file"}) == 1
                and isinstance(v.get("path", v.get("file")), str) for v in value) and value:
            return "ORDERED", [{"value": v.get("path", v.get("file")), "raw_value": v} for v in value]
    if name in ("prior_receipt", "approval_reference"):
        return ("ORDERED", [{"value": value}]) if isinstance(value, str) else ("UNRESOLVED_SHAPE", [])
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return "ORDERED", [{"value": v} for v in value]
    return "UNRESOLVED_SHAPE", []


def parse_receipt(document, format_name, receipt_id, resolver, markdown_grammar="v2"):
    if format_name not in ("json", "markdown"):
        raise ValueError("Unsupported frozen format")
    if format_name == "json":
        values = document
        context = values.get("repository_state_before", {})
        present = isinstance(context, dict) and "head" in context
        context_revision = context.get("head") if present else None
        context_reason = "JSON_HEAD" if present else "NO_DECLARED_HEAD"
    elif markdown_grammar == "v2":
        from markdown_receipts import markdown_fields_v2, context_revision as read_context
        values = markdown_fields_v2(document)
        present, context_revision, context_reason = read_context(values)
    elif markdown_grammar == "v1":
        values = markdown_fields(document)
        present, context_revision, context_reason = False, None, "V1_NO_MARKDOWN_CONTEXT"
    else:
        raise ValueError("Unknown Markdown grammar version")
    result = {"receipt_id": receipt_id, "format": format_name, "fields": {},
              "selected_field": None, "h1_exclusion": None, "sorted_flag": False,
              "revision_context": {"present": present, "value": context_revision,
                                   "reason": context_reason},
              "markdown_grammar": markdown_grammar if format_name == "markdown" else None}
    for name in FIELDS:
        if name not in values:
            continue
        shape, entries = field_values(name, values[name], format_name)
        items = []
        for index, entry in enumerate(entries):
            item = normalize(entry["value"], resolver, present, context_revision)
            item.update(field=name, occurrence=index, rank=index + 1,
                        relation="B" if name in B_FIELDS else "P", source=entry)
            item["role"] = role(item)
            item["p_reference_supported"] = item["relation"] != "P" or bool(
                item.get("canonical_receipt_reference") or (
                    item["resolution"] == "RESOLVED" and (item["path"] or "").startswith("receipts/")))
            items.append(item)
        if shape == "DICT_CANDIDATE":
            shape = "UNORDERED" if all(i["path_like"] for i in items) else "UNRESOLVED_SHAPE"
            if shape == "UNRESOLVED_SHAPE":
                items = []  # Unknown dictionaries are counted, never mined.
        if shape != "ORDERED":
            for item in items:
                item["rank"] = None
        result["fields"][name] = {"shape": shape, "raw_value": values[name], "items": items}
        if format_name == "markdown" and values[name].get("declarations"):
            declarations = values[name]["declarations"]
            result["fields"][name].update(
                declaration_kind=declarations[0]["syntax"] if len(declarations) == 1 else "MULTIPLE",
                matched_label=declarations[0]["matched_label"] if len(declarations) == 1 else None,
                declarations=declarations)
    for name in B_FIELDS:
        f = result["fields"].get(name)
        if f and f["shape"] in ("ORDERED", "OPAQUE_TEXT") and f["items"]:
            result["selected_field"] = name
            break
    if result["selected_field"] is None:
        shapes = [f["shape"] for n, f in result["fields"].items() if n in B_FIELDS]
        result["h1_exclusion"] = ("UNRESOLVED_SHAPE" if "UNRESOLVED_SHAPE" in shapes else
                                  "UNORDERED_ONLY" if "UNORDERED" in shapes else "NO_LIST")
        result["h1_unit"] = None
    elif result["fields"][result["selected_field"]]["shape"] == "OPAQUE_TEXT":
        result.update(h1_exclusion="UNSUPPORTED_TEXT", h1_unit=None)
    else:
        items = result["fields"][result["selected_field"]]["items"]
        strings = [i["selected_string"] if i["resolution"] not in ("AMBIGUOUS_TARGET", "UNRESOLVED_REVISION")
                   else clean(i["raw"]) for i in items]
        result["sorted_flag"] = len(items) >= 3 and strings == sorted(strings)
        if len(items) < 2:
            result["h1_exclusion"] = "SINGLETON"
        result["h1_unit"] = {"receipt_id": receipt_id, "format": format_name,
                             "roles": [i["role"] for i in items], "sorted_flag": result["sorted_flag"]}
    return result

"""Candidate v2 Markdown field grammar, pending amendment review.

This module only extracts explicit declarations and serialized items. It does
not read repositories, resolve paths, classify roles, or select H1 units. The
isolated context_revision helper extracts only exact declared context syntax;
it never resolves revisions or searches prose for hashes. The v1 parser is
deliberately untouched.

Headings must start at column zero, have 1--6 hashes and an exact supported
label, optionally wrapped in one backtick pair. Only B headings have aliases:
Files Read, Observed Inputs, Inputs, FILES_READ, OBSERVED_INPUTS. Bare/dash/star
key-colon declarations accept exact lower-case B/P keys, optionally backticked.

Heading/bare blocks end at the next ATX heading or a known receipt-key
declaration. The finite boundary-key list includes the other producer keys
documented in coverage-structure-note.json and append_receipt.REQUIRED at
the fixed study revision; arbitrary `- label: value` items
are not mistaken for sibling fields. Dash/star declarations retain the v1
two-space body boundary. A non-inline bare declaration whose first visible
body line is a two-space bullet also ends when a later nonblank outside-fence
line dedents below two spaces. Heading and top-level bare lists keep their
declared section boundaries. Fenced content never supplies fields or targets.

Explicit unordered-list markers (-, *, +) at body indentation zero or two
form an ORDERED occurrence list. Greater indentation is raw continuation,
never extra items. Unrelated body-level prose makes the body OPAQUE_TEXT,
preserved as one unranked item. A whole strict JSON list[str] is ORDERED.
Inline non-array values retain the original singleton ORDERED contract.
Duplicate declarations are UNRESOLVED_SHAPE, with all declarations retained.
"""

import json
import re


B_FIELDS = ("files_read", "observed_inputs")
P_FIELDS = ("prior_receipts", "prior_receipt", "join_predecessors", "approval_reference")
FIELDS = B_FIELDS + P_FIELDS
CONTEXT_FIELD = "repository_state_before"
EXTRACTED_FIELDS = FIELDS + (CONTEXT_FIELD,)
HEADING_ALIASES = {
    "Files Read": "files_read",
    "Observed Inputs": "observed_inputs",
    "Inputs": "observed_inputs",
    "FILES_READ": "files_read",
    "OBSERVED_INPUTS": "observed_inputs",
}
# Context presence aliases are deliberately separate from the B/P role/list
# grammar. These headings must not silently disappear into snapshot fallback.
CONTEXT_HEADING_ALIASES = {
    "Repository State Before": CONTEXT_FIELD,
    "REPOSITORY_STATE_BEFORE": CONTEXT_FIELD,
}
CONTEXT_TAB_WIDTH = 8
BOUNDARY_KEYS = frozenset(FIELDS) | frozenset({
    "completion_status", "deterministic_snapshot_hash", "files_created",
    "files_deleted", "files_modified", "hashes_after", "hashes_before",
    "initiating_prompt", "mode", "objective", "repository_state_after",
    "repository_state_before", "rollback_procedure", "tests_executed",
    "unresolved_questions", "verification_results", "warnings",
    "receipt_id", "timestamp", "operation_name",
})

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")
_ANY_HEADING = re.compile(r"^#{1,6}(?:[ \t]+.*)?$")
_DECLARATION = re.compile(
    r"^(?:(?P<bullet>[-*]) )?(?P<key>`[A-Za-z][A-Za-z0-9_]*`|[A-Za-z][A-Za-z0-9_]*):[ \t]*(?P<inline>.*)$"
)
_BULLET = re.compile(r"^(?P<indent> *)(?P<marker>[-*+]) (?P<value>.*)$")
_FENCE = re.compile(r"^(`{3,}|~{3,})(.*)$")


def _unquote(label):
    if len(label) >= 2 and label.startswith("`") and label.endswith("`"):
        return label[1:-1]
    return label


def _heading_field(line):
    match = _HEADING.fullmatch(line)
    if not match:
        return None
    label = _unquote(match[2].strip())
    field = label if label in EXTRACTED_FIELDS else HEADING_ALIASES.get(label)
    kind = "EXACT_KEY_HEADING" if label in EXTRACTED_FIELDS else "ALIAS_HEADING"
    if label in CONTEXT_HEADING_ALIASES:
        field, kind = CONTEXT_HEADING_ALIASES[label], "CONTEXT_ALIAS_HEADING"
    return (field, match[2].strip(), kind) if field else None


def _declaration(line):
    match = _DECLARATION.fullmatch(line)
    if not match:
        return None
    key = _unquote(match["key"])
    if key not in BOUNDARY_KEYS:
        return None
    return key, "BULLET_KEY" if match["bullet"] else "BARE_KEY", match["inline"], match["key"]


def _reject_json_constant(value):
    raise ValueError("non-standard JSON constant")


def _json_string_array(text):
    try:
        # json.loads otherwise accepts non-standard NaN/Infinity values.
        value = json.loads(text, parse_constant=_reject_json_constant)
    except (ValueError, TypeError):
        return None
    return value if isinstance(value, list) and all(isinstance(x, str) for x in value) else None


def _item(value, raw_lines, line, *, opaque=False):
    return {"value": value, "raw_lines": raw_lines, "line": line, "opaque": opaque}


def _body_value(records):
    return "\n".join(record["text"] for record in records if not record["fenced"]).strip()


def _interpret(declaration):
    body = declaration["body"]
    visible = [r for r in body if not r["fenced"] and r["text"].strip()]
    raw_lines = [r["text"] for r in body]
    inline = declaration["inline"]
    combined = "\n".join(([inline] if inline else []) +
                         [r["text"] for r in body if not r["fenced"]]).strip()
    # Ignoring a fenced example must not splice two noncontiguous fragments
    # into a JSON array that never existed as a complete serialized value.
    start = declaration["line"] if inline else (visible[0]["line"] if visible else declaration["line"])
    stop = visible[-1]["line"] if visible else start
    interrupted = any(record["fenced"] and start < record["line"] < stop for record in body)
    array = None if interrupted else _json_string_array(combined)
    if array is not None:
        source_lines = ([declaration["raw_declaration"]] if inline else []) + raw_lines
        line = declaration["line"] if inline else (visible[0]["line"] if visible else declaration["line"])
        return "ORDERED", "JSON_STRING_ARRAY", [_item(value, source_lines, line) for value in array]
    if inline:
        # A single inline item does not acquire extra occurrence ranks from its
        # continuation. The complete continuation remains available to review.
        return "ORDERED", "INLINE_SINGLETON", [_item(
            inline, [declaration["raw_declaration"]] + raw_lines, declaration["line"])]
    if not visible:
        return "ORDERED", "EMPTY", []

    first = _BULLET.fullmatch(visible[0]["text"])
    base = len(first["indent"]) if first else None
    allowed_indent = (2,) if declaration["syntax"] == "BULLET_KEY" else (0, 2)
    if base in allowed_indent:
        items = []
        valid = True
        for record in body:
            line = record["text"]
            if record["fenced"]:
                if items and len(line) - len(line.lstrip(" ")) > base:
                    items[-1]["raw_lines"].append(line)
                continue
            if not line.strip():
                if items:
                    items[-1]["raw_lines"].append(line)
                continue
            match = _BULLET.fullmatch(line)
            indent = len(line) - len(line.lstrip(" "))
            if match and len(match["indent"]) == base:
                items.append(_item(match["value"], [line], record["line"]))
            elif items and indent > base:
                items[-1]["raw_lines"].append(line)
            else:
                valid = False
                break
        if valid:
            return "ORDERED", "BULLET_SEQUENCE", items

    # No extraction of backticks, comma-separated mentions, numbered prose, or
    # fragments from a mixed body. Retain one opaque outside-fence body value.
    return "OPAQUE_TEXT", "OPAQUE_BODY", [_item(
        _body_value(body), raw_lines, visible[0]["line"], opaque=True)]


def markdown_fields_v2(text):
    """Return field records compatible with v1's keys plus an explicit shape.

    Consumers must honor shape: only ORDERED items have ranks; OPAQUE_TEXT is
    unsupported text, not an absent field or an H1 list. A duplicate field has
    no selected items but preserves each declaration, its body, and its local
    interpretation under `declarations`.
    """
    if not isinstance(text, str):
        raise TypeError("Markdown receipt must be text")
    fields = {}
    active = None
    fence = None

    def finish():
        nonlocal active
        if active is None:
            return
        shape, serialization, items = _interpret(active)
        if active["field"] in ("prior_receipt", "approval_reference") and shape == "ORDERED" and len(items) > 1:
            shape, serialization = "UNRESOLVED_SHAPE", "SCALAR_MULTIPLE_ITEMS"
        active.update(shape=shape, serialization=serialization, items=items,
                      body_lines=[record["text"] for record in active["body"]])
        field = fields.setdefault(active["field"], {
            "items": [], "duplicate": False, "shape": "ORDERED",
            "serialization": "EMPTY", "declarations": [], "body_lines": [],
        })
        field["declarations"].append(active)
        field["body_lines"].extend(active["body_lines"])
        field["duplicate"] = len(field["declarations"]) > 1
        if field["duplicate"]:
            field.update(shape="UNRESOLVED_SHAPE", serialization="DUPLICATE_DECLARATION", items=[])
        else:
            field.update(shape=shape, serialization=serialization,
                         items=[] if shape == "UNRESOLVED_SHAPE" else items)
        active = None

    for line_number, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip(" ")
        marker = _FENCE.fullmatch(stripped)
        indent = len(line) - len(stripped)
        if fence:
            if active is not None:
                active["body"].append({"line": line_number, "text": line, "fenced": True})
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= fence[1] and not marker[2].strip():
                fence = None
            continue
        if marker:
            if active is not None and (active["syntax"] == "BULLET_KEY" or
                                       active.get("body_indent") == 2) and indent < 2:
                finish()
            if active is not None:
                active["body"].append({"line": line_number, "text": line, "fenced": True})
            fence = (marker[1][0], len(marker[1]))
            continue
        if _ANY_HEADING.fullmatch(line):
            finish()
            heading = _heading_field(line)
            if heading:
                field, label, kind = heading
                active = {"field": field, "syntax": "HEADING", "declaration_kind": kind,
                          "matched_label": label, "line": line_number,
                          "raw_declaration": line, "inline": "", "body": []}
            continue
        declaration = _declaration(line)
        if declaration:
            finish()
            field, syntax, inline, label = declaration
            if field in EXTRACTED_FIELDS:
                active = {"field": field, "syntax": syntax, "declaration_kind": syntax + "_COLON",
                          "matched_label": label, "line": line_number,
                          "raw_declaration": line, "inline": inline, "body": []}
            continue
        if active is not None:
            if (line.strip() and active["syntax"] == "BARE_KEY" and not active["inline"]
                    and not any(record["text"].strip() and not record["fenced"] for record in active["body"])):
                first_bullet = _BULLET.fullmatch(line)
                if first_bullet and len(first_bullet["indent"]) == 2:
                    active["body_indent"] = 2
            if line.strip() and (active["syntax"] == "BULLET_KEY" or
                                 active.get("body_indent") == 2) and indent < 2:
                finish()
            else:
                active["body"].append({"line": line_number, "text": line, "fenced": False})
    finish()
    return fields


_HEAD_KEY = re.compile(r"^[ \t]*(?:[-*][ \t]+)?(?P<key>head|HEAD|`head`|`HEAD`)[ \t]*:[ \t]*(?P<value>.*?)[ \t]*$")


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _whole_context_object(text):
    try:
        value = json.loads(text, object_pairs_hook=_unique_json_object,
                           parse_constant=_reject_json_constant)
    except (ValueError, TypeError):
        return None
    if not isinstance(value, dict) or "head" not in value:
        return None
    head = value["head"]
    return head if isinstance(head, str) and head and not any(ch.isspace() for ch in head) else None


def context_revision(fields):
    """Return (present, value, reason) without resolving or guessing a commit.

    Only an absent section returns False. An explicit but empty, duplicate,
    malformed, or unsupported section returns True/None so callers cannot
    silently substitute the frozen snapshot. Accepted forms are one exact
    outside-fence head/HEAD scalar line; a whole plain strict JSON object; or
    a sole labelled `json` fenced strict object. JSON uses exact lower-case
    `head` and rejects duplicate keys. A field may contain unrelated metadata
    alongside its one exact head line, but hashes in that metadata are ignored.
    An outside head line must have the minimum indentation of all nonblank
    outside-fence context lines; tabs expand to fixed eight-column stops.
    Nested metadata therefore cannot provide a context head.
    """
    if CONTEXT_FIELD not in fields:
        return False, None, "ABSENT_CONTEXT"
    field = fields[CONTEXT_FIELD]
    declarations = field.get("declarations", [])
    unsupported = (True, None, "UNSUPPORTED_CONTEXT_SHAPE")
    if field.get("duplicate") or len(declarations) != 1:
        return unsupported
    declaration = declarations[0]
    inline = declaration["inline"]
    records = declaration["body"]
    visible = ([inline] if inline else []) + [r["text"] for r in records if not r["fenced"]]
    expanded = [line.expandtabs(CONTEXT_TAB_WIDTH) for line in visible if line.strip()]
    minimum_indent = min((len(line) - len(line.lstrip(" ")) for line in expanded), default=0)
    matches = [match for line in expanded
               if len(line) - len(line.lstrip(" ")) == minimum_indent
               and (match := _HEAD_KEY.fullmatch(line))]
    if matches:
        if len(matches) != 1:
            return unsupported
        value = _unquote(matches[0]["value"].strip())
        if not value or "`" in value or any(ch.isspace() for ch in value):
            return unsupported
        return True, value, "EXACT_HEAD_KEY"

    raw_lines = ([inline] if inline else []) + declaration["body_lines"]
    while raw_lines and not raw_lines[0].strip():
        raw_lines = raw_lines[1:]
    while raw_lines and not raw_lines[-1].strip():
        raw_lines = raw_lines[:-1]
    if not raw_lines:
        return unsupported
    opening = _FENCE.fullmatch(raw_lines[0].lstrip(" "))
    if opening:
        if opening[2].strip() != "json" or len(raw_lines) < 3:
            return unsupported
        closing = _FENCE.fullmatch(raw_lines[-1].lstrip(" "))
        if not closing or closing[1][0] != opening[1][0] or len(closing[1]) < len(opening[1]) or closing[2].strip():
            return unsupported
        value = _whole_context_object("\n".join(raw_lines[1:-1]))
        return (True, value, "WHOLE_JSON_FENCE") if value is not None else unsupported
    # Whole plain JSON must not be assembled by discarding intervening fences.
    value = _whole_context_object("\n".join(raw_lines))
    return (True, value, "WHOLE_JSON_OBJECT") if value is not None else unsupported

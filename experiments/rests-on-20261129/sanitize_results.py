"""Explicit public result allowlists; no corpus access, file writes or statistics.

Private inputs may contain extra fields: sanitizers drop them. Values used in a
public field must satisfy its declared type/enum. public_json_bytes additionally
rejects every unexpected public key. No free-form input text, source identity,
endpoint hash, SCC ID, revision or path is copied into the public schemas.
"""

from collections import Counter
from collections.abc import Mapping
import json
import math


class ExportError(ValueError):
    """Generic diagnostic codes never echo private keys or values."""


ROLES = ("GOVERNANCE", "ORIENTATION", "PRECEDENT", "HOST", "SUBSTANCE", "UNKNOWN", "AMBIGUOUS")
RESOLUTIONS = ("RESOLVED", "MISSING", "EXTERNAL", "PRIVATE_HOST", "FREE_TEXT",
               "AMBIGUOUS_TARGET", "UNRESOLVED_REVISION")
TERMINALS = ("TERMINAL_CYCLIC", "OBSERVED_ROOT", "MISSING_OR_OUT_OF_CORPUS",
             "FREE_TEXT", "AMBIGUOUS_TARGET", "UNRESOLVED_REVISION", "MIXED_RESOLUTION")
FORMATS = ("markdown", "json")
RANKS = ("rank1", "rank2", "rank3", "last")
CELLS = ("all_lists_unknown_zero", "all_lists_unknown_one",
         "exclude_sorted_unknown_zero", "exclude_sorted_unknown_one")


def enum(*values):
    return ("enum", values)


def nullable(spec):
    return ("nullable", spec)


def listing(spec):
    return ("list", spec)


def mapping(keys, spec):
    return ("map", keys, spec)


def _copy(value, spec, *, strict=False):
    """Validate and rebuild from trusted schema, never from input key iteration."""
    if isinstance(spec, dict):
        if not isinstance(value, Mapping) or not set(spec) <= set(value):
            raise ExportError("MISSING_OR_INVALID_OBJECT")
        if strict and set(value) != set(spec):
            raise ExportError("UNEXPECTED_PUBLIC_FIELD")
        return {key: _copy(value[key], child, strict=strict) for key, child in spec.items()}
    if isinstance(spec, tuple):
        kind = spec[0]
        if kind == "nullable":
            return None if value is None else _copy(value, spec[1], strict=strict)
        if kind == "enum":
            if not isinstance(value, str) or value not in spec[1]:
                raise ExportError("INVALID_PUBLIC_ENUM")
            return value
        if kind == "list":
            if not isinstance(value, list):
                raise ExportError("INVALID_PUBLIC_LIST")
            return [_copy(item, spec[1], strict=strict) for item in value]
        if kind == "map":
            if not isinstance(value, Mapping) or any(key not in spec[1] for key in value):
                raise ExportError("UNEXPECTED_ENUM_KEY")
            return {key: _copy(value[key], spec[2], strict=strict)
                    for key in spec[1] if key in value}
    if spec == "bool":
        valid = isinstance(value, bool)
    elif spec == "count":
        valid = isinstance(value, int) and not isinstance(value, bool) and value >= 0
    elif spec in ("number", "share"):
        valid = isinstance(value, (int, float)) and not isinstance(value, bool)
        valid = valid and math.isfinite(value) and (spec != "share" or 0 <= value <= 1)
    else:
        raise ExportError("INTERNAL_SCHEMA_ERROR")
    if not valid:
        raise ExportError("INVALID_PUBLIC_SCALAR")
    return value


H1_RANK = {
    "denominator": "count", "status": enum("EVALUATED", "NOT_EVALUABLE"),
    "observed_count": nullable("count"), "observed_share": nullable("share"),
    "analytic_expected_share": nullable("share"),
    "analytic_expectation_fraction": nullable({"numerator": "count", "denominator": "count"}),
    "effect_S_minus_E": nullable("number"), "permutation_mean": nullable("share"),
    "permutation_mean_minus_E": nullable("number"), "upper_tail_count": nullable("count"),
    "upper_tail_score": nullable("share"), "null_success_counts": listing("count"),
}
H1_CELL = {
    "status": enum("EVALUATED", "NOT_EVALUABLE"), "unknown_value": "count",
    "exclude_sorted": "bool", "eligible_receipt_count": "count", "sorted_excluded_count": "count",
    "ranks": {key: H1_RANK for key in RANKS},
    "criterion": {"applicable": "bool", "rank": enum("rank1"), "threshold": "share",
                  "status": enum("MET", "NOT_MET", "NOT_APPLICABLE", "NOT_EVALUABLE"),
                  "met": nullable("bool")},
}
H1_FORMAT = {
    "inference_scope": enum("confirmatory_format_subset", "descriptive_only", "exploratory"),
    "input_receipt_count": "count", "eligible_receipt_count": "count",
    "empty_list_count": "count", "singleton_count": "count", "sorted_flag_count": "count",
    "analyses": {key: H1_CELL for key in CELLS},
}
H1_PUBLIC = {
    "schema": enum("lodestone-rests-on-public-h1/v1"), "replicates": "count",
    "protocol_replicates": "count", "criterion_enabled": "bool",
    "replicate_range": {"start": "count", "stop_exclusive": "count"},
    "formats_pooled": "bool", "formats": {key: H1_FORMAT for key in FORMATS},
}

TOP5 = {"type_in_degree_total": "count", "top5_in_degree_total": "count",
        "top5_share_within_type": nullable("share"), "top5_share_all_edges": nullable("share")}
DEPTH = listing({"distance": "count", "start_count": "count"})
REACH = listing({"reachable_from_start_count": "count", "terminal_count": "count"})
NODE_COUNTS = {
    "node_count": "count", "role_counts": mapping(ROLES, "count"),
    "resolution_state_node_counts": mapping(RESOLUTIONS, "count"),
    "role_state_node_counts": mapping(ROLES, "count"),
    "mixed_resolution_node_count": "count", "mixed_role_state_node_count": "count",
    "nodes_missing_resolution_states": "count", "nodes_missing_role_states": "count",
}
H2_RELATION = {
    "relation": enum("B", "P"), "node_count": "count", "start_count": "count",
    "unique_edge_count": "count", "edge_occurrence_count": "count",
    "repeated_occurrence_count": "count", "scc_count": "count",
    "terminal_component_counts_by_class": mapping(TERMINALS, "count"),
    "terminal_reachability_count_distribution_by_class": mapping(TERMINALS, REACH),
    "depth_distributions": {"shortest": DEPTH, "longest": DEPTH},
    "sorted_in_degree": listing("count"), "top5_by_role": mapping(ROLES, TOP5),
    "node_metadata_counts": nullable(NODE_COUNTS),
}
H2_PUBLIC = {
    "schema": enum("lodestone-rests-on-public-h2/v1"), "descriptive_only": "bool",
    "projection": nullable(enum("logical", "versioned")),
    "p_target_policy": nullable(enum("context", "frozen-citation")),
    "unsupported_reference_count": nullable("count"), "unsupported_field_count": nullable("count"),
    "relations": mapping(("B", "P"), H2_RELATION),
}


def _object(value):
    if not isinstance(value, Mapping):
        raise ExportError("MISSING_OR_INVALID_OBJECT")
    return value


def _get(value, key):
    value = _object(value)
    if key not in value:
        raise ExportError("MISSING_REQUIRED_FIELD")
    return value[key]


def _h1_consistency(result):
    n = result["replicates"]
    if n < 1 or result["replicate_range"] != {"start": 0, "stop_exclusive": n} or result["formats_pooled"]:
        raise ExportError("INVALID_H1_REPLICATE_CONTRACT")
    for data in result["formats"].values():
        for cell in data["analyses"].values():
            if cell["unknown_value"] not in (0, 1):
                raise ExportError("INVALID_H1_CODING")
            for rank in cell["ranks"].values():
                d = rank["denominator"]
                counts = rank["null_success_counts"]
                if rank["status"] == "NOT_EVALUABLE":
                    if d or counts or any(rank[key] is not None for key in H1_RANK
                                         if key not in ("denominator", "status", "null_success_counts")):
                        raise ExportError("INCONSISTENT_H1_EMPTY_RESULT")
                elif (d < 1 or len(counts) != n or any(value > d for value in counts)
                      or rank["observed_count"] is None or rank["observed_count"] > d
                      or rank["upper_tail_count"] is None or rank["upper_tail_count"] > n
                      or rank["analytic_expectation_fraction"] is None
                      or rank["analytic_expectation_fraction"]["denominator"] < 1):
                    raise ExportError("INCONSISTENT_H1_AGGREGATE")


def sanitize_h1(result):
    """Export aggregate H1 fields; drop IDs and all free-form descriptions."""
    if _get(result, "schema") != "lodestone-rests-on-h1/v1":
        raise ExportError("UNSUPPORTED_PRIVATE_SCHEMA")
    copied = dict(result)
    copied["schema"] = "lodestone-rests-on-public-h1/v1"
    public = _copy(copied, H1_PUBLIC)
    _h1_consistency(public)
    return public


def _distribution(values, value_name, count_name):
    counts = Counter(_copy(value, "count") for value in values)
    return [{value_name: value, count_name: counts[value]} for value in sorted(counts)]


def _node_counts(graph, summary):
    nodes = _object(_get(graph, "nodes"))
    if set(nodes) != set(_get(summary, "in_degree")):
        raise ExportError("GRAPH_NODE_UNIVERSE_MISMATCH")
    roles, states, role_states = Counter(), Counter(), Counter()
    mixed, mixed_roles, absent, absent_roles = 0, 0, 0, 0
    for data in nodes.values():
        role = _copy(_get(data, "role"), enum(*ROLES))
        roles[role] += 1
        for key, allowed, counts in (("resolution_states", RESOLUTIONS, states),
                                     ("role_states", ROLES, role_states)):
            raw = _object(data).get(key)
            if raw is None:
                if key == "resolution_states": absent += 1
                else: absent_roles += 1
                continue
            values = set(_copy(raw, listing(enum(*allowed))))
            if not values:
                raise ExportError("EMPTY_NODE_STATE_SET")
            counts.update(values)  # Per-node membership; categories may overlap.
            if key == "resolution_states": mixed += len(values) > 1
            else: mixed_roles += len(values) > 1
    return {"node_count": len(nodes), "role_counts": dict(roles),
            "resolution_state_node_counts": dict(states), "role_state_node_counts": dict(role_states),
            "mixed_resolution_node_count": mixed, "mixed_role_state_node_count": mixed_roles,
            "nodes_missing_resolution_states": absent, "nodes_missing_role_states": absent_roles}


def _sanitize_relation(summary, graph=None):
    scalar_keys = ("relation", "node_count", "start_count", "unique_edge_count", "edge_occurrence_count",
                   "repeated_occurrence_count", "scc_count", "terminal_component_counts_by_class", "top5_by_role")
    output = {key: _copy(_get(summary, key), H2_RELATION[key]) for key in scalar_keys}
    degrees = _object(_get(summary, "in_degree"))
    output["sorted_in_degree"] = sorted(_copy(value, "count") for value in degrees.values())
    starts = _object(_get(summary, "per_start"))
    output["depth_distributions"] = {
        name: _distribution((_get(value, private) for value in starts.values()), "distance", "start_count")
        for name, private in (("shortest", "shortest_terminal_distance"), ("longest", "longest_terminal_distance"))}
    terminals = _get(summary, "terminal_components")
    if not isinstance(terminals, list):
        raise ExportError("INVALID_TERMINAL_LIST")
    reach = {}
    for terminal in terminals:
        kind = _copy(_get(terminal, "terminal_class"), enum(*TERMINALS))
        reach.setdefault(kind, []).append(_copy(_get(terminal, "reachable_from_start_count"), "count"))
    output["terminal_reachability_count_distribution_by_class"] = {
        kind: _distribution(values, "reachable_from_start_count", "terminal_count") for kind, values in reach.items()}
    output["node_metadata_counts"] = _node_counts(graph, summary) if graph is not None else None
    if (len(degrees) != output["node_count"] or len(starts) != output["start_count"]
            or sum(output["sorted_in_degree"]) != output["unique_edge_count"]
            or output["edge_occurrence_count"] - output["unique_edge_count"] != output["repeated_occurrence_count"]
            or dict(Counter(_get(terminal, "terminal_class") for terminal in terminals)) != output["terminal_component_counts_by_class"]
            or any(value > output["start_count"] for values in reach.values() for value in values)):
        raise ExportError("INCONSISTENT_H2_AGGREGATE")
    for value in starts.values():
        if _get(value, "shortest_terminal_distance") > _get(value, "longest_terminal_distance"):
            raise ExportError("INCONSISTENT_H2_DEPTH")
    return _copy(output, H2_RELATION, strict=True)


def sanitize_h2(result, *, graph=None):
    """Export analyzer output, pipeline wrapper, or one relation summary.

    Optional graph is the exact single-relation graph used for the summary; it
    adds aggregate role/state counts. It is forbidden with a multi-relation
    result to avoid silently attributing one graph's metadata to another.
    Private extras are dropped; enum labels and aggregate types are validated.
    No graph traversal, statistical test or alternative population is introduced.
    """
    result = _object(result)
    schema = result.get("schema")
    projection, unsupported, unsupported_fields, p_target_policy = None, None, None, None
    if schema == "lodestone-rests-on-h2/v1":
        if graph is not None:
            raise ExportError("GRAPH_REQUIRES_SINGLE_RELATION")
        raw_relations = _object(_get(result, "relations"))
        if set(raw_relations) != {"B", "P"}:
            raise ExportError("INVALID_RELATION_SET")
    elif schema == "lodestone-rests-on-pipeline-h2/v1":
        relation = _copy(_get(result, "relation"), enum("B", "P"))
        raw_relations = {relation: _get(result, "summary")}
        projection = _copy(_get(result, "projection"), enum("logical", "versioned"))
        unsupported = _copy(_get(result, "unsupported_reference_count"), "count")
        unsupported_fields = _copy(_get(result, "unsupported_field_count"), "count")
        p_target_policy = _copy(result.get("p_target_policy"), nullable(enum("context", "frozen-citation")))
        if p_target_policy is not None and relation != "P":
            raise ExportError("P_POLICY_REQUIRES_P_RELATION")
    elif schema is None:
        raw_relations = {_copy(_get(result, "relation"), enum("B", "P")): result}
    else:
        raise ExportError("UNSUPPORTED_PRIVATE_SCHEMA")
    if graph is not None:
        relation = next(iter(raw_relations))
        if _get(graph, "relation") != relation:
            raise ExportError("GRAPH_RELATION_MISMATCH")
        graph_projection = _copy(_get(graph, "projection"), enum("logical", "versioned"))
        if projection is not None and projection != graph_projection:
            raise ExportError("GRAPH_PROJECTION_MISMATCH")
        projection = graph_projection
    relations = {}
    for relation, summary in raw_relations.items():
        if _get(summary, "relation") != relation:
            raise ExportError("RELATION_SUMMARY_MISMATCH")
        relations[relation] = _sanitize_relation(summary, graph)
    public = {"schema": "lodestone-rests-on-public-h2/v1", "descriptive_only": True,
              "projection": projection, "p_target_policy": p_target_policy,
              "unsupported_reference_count": unsupported,
              "unsupported_field_count": unsupported_fields, "relations": relations}
    return _copy(public, H2_PUBLIC, strict=True)


def public_json_bytes(result):
    """Serialize only an exact public schema; reject unknown fields at any depth.

    This is the release boundary. Calling json.dumps directly on private output
    or appending arbitrary metadata after this function is outside the contract.
    """
    schema = _get(result, "schema")
    if schema == "lodestone-rests-on-public-h1/v1":
        public = _copy(result, H1_PUBLIC, strict=True)
        _h1_consistency(public)
    elif schema == "lodestone-rests-on-public-h2/v1":
        public = _copy(result, H2_PUBLIC, strict=True)
    else:
        raise ExportError("UNSUPPORTED_PUBLIC_SCHEMA")
    return (json.dumps(public, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")

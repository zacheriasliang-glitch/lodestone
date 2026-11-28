"""Deterministic graph measurements for a frozen, explicitly bounded corpus.

Targets must be node IDs or tagged exits: external:<raw>, unresolved:<raw>, or
boundary:<raw>. No network or filesystem access occurs here. Missing outgoing
entries mean no eligible targets. Targets are deduplicated in first-occurrence
order before selection: ``last`` means last of that deduplicated sequence.

``random`` sorts the unique candidates and selects SHA256(JSON([seed, node]))
modulo their count. It chooses once per node, not on each walk step. This is a
reproducible hash-based null, not a random walk; SHA256 modulo introduces the
usual negligible finite-hash modulo bias. Candidate order and node iteration
order cannot change its selections.

The protocol's primary path length is ``hops_to_endpoint``: edges to the first
cycle member, dead-end document, or tagged exit (including that outbound edge).
``traversal_edges_to_repeat`` separately counts one complete cycle plus the tail.
Legacy ``path_hops`` also includes that cycle traversal; use hops_to_endpoint for
reported path length. All basin shares use every supplied starting node,
including zero-outdegree documents.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
import hashlib
import json
import math


EXIT_KINDS = ("external", "unresolved", "boundary")
TERMINAL_KINDS = ("cycle", "deadend", *EXIT_KINDS)


def _json_id(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _validate(
    nodes: list[str], outgoing: dict[str, list[str]]
) -> tuple[list[str], dict[str, list[str]]]:
    if isinstance(nodes, (str, bytes)):
        raise TypeError("nodes must be a sequence of distinct string IDs")
    node_list = list(nodes)
    if any(not isinstance(node, str) or not node for node in node_list):
        raise ValueError("node IDs must be nonempty strings")
    if len(set(node_list)) != len(node_list):
        raise ValueError("duplicate node IDs")
    if any(node.startswith(tuple(kind + ":" for kind in EXIT_KINDS))
           for node in node_list):
        raise ValueError("node IDs cannot use reserved exit prefixes")
    if not isinstance(outgoing, Mapping):
        raise TypeError("outgoing must map node IDs to target sequences")
    node_set = set(node_list)
    if set(outgoing) - node_set:
        raise ValueError("outgoing contains source IDs absent from nodes")
    unique = {}
    for node in sorted(node_list):
        targets = outgoing.get(node, [])
        if not isinstance(targets, (list, tuple)):
            raise TypeError(f"targets for {node!r} must be a list or tuple")
        seen = set()
        unique[node] = []
        for target in targets:
            if not isinstance(target, str):
                raise ValueError(f"non-string target for {node!r}")
            if target not in node_set:
                kind, separator, raw = target.partition(":")
                if not separator or kind not in EXIT_KINDS or not raw:
                    raise ValueError(f"unknown or untagged target: {target!r}")
            if target not in seen:
                seen.add(target)
                unique[node].append(target)
    return sorted(node_list), unique


def _select(node: str, candidates: list[str], policy: str, seed: int) -> str | None:
    if not candidates:
        return None
    if policy == "first":
        return candidates[0]
    if policy == "last":
        return candidates[-1]
    ordered = sorted(candidates)
    digest = hashlib.sha256(_json_id([seed, node]).encode("utf-8")).digest()
    return ordered[int.from_bytes(digest, "big") % len(ordered)]


def analyze(
    nodes: list[str],
    outgoing: dict[str, list[str]],
    policy: str = "first",
    seed: int = 0,
    start_nodes: list[str] | None = None,
) -> dict:
    """Return functional-graph endpoints, per-start hops, and basin metrics.

    Endpoint IDs encode [kind, terminal] as compact JSON. A cycle's terminal is
    its lexicographically smallest rotation, retaining edge direction. Dead-end
    endpoints identify their document. Exit endpoints identify the exact tagged
    target, so distinct URLs/paths never collapse into a generic exit basin.

    ``per_start`` and ``endpoints`` are dictionaries keyed by node ID and endpoint
    ID, respectively. ``terminal_counts`` / ``terminal_fractions`` include every
    TERMINAL_KINDS entry. Empty-start-population shares and entropy are zero.
    ``start_nodes`` defaults to all nodes; a supplied subset changes the starting
    population and denominator, never the graph or selected edges. Only reached
    endpoints appear in the basin records. ``node_count`` remains the full graph
    size; ``start_count`` is the denominator. Choice distributions include tagged
    exits and count unique targets, not repeated occurrences.
    ``hops_to_endpoint`` is the protocol path length; ``path_hops`` is retained
    for compatibility as traversal to first repeat for cycles. These quantities
    differ by the cycle length. Do not report the latter as hops to cycle entry.
    """
    if policy not in {"first", "last", "random"}:
        raise ValueError("policy must be first, last, or random")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise TypeError("seed must be an integer")
    node_list, candidates = _validate(nodes, outgoing)
    node_set = set(node_list)
    if start_nodes is None:
        starts = node_list
    else:
        if isinstance(start_nodes, (str, bytes)):
            raise TypeError("start_nodes must be a sequence of distinct node IDs")
        starts = list(start_nodes)
        if any(not isinstance(node, str) for node in starts):
            raise ValueError("start_nodes must contain string node IDs")
        if len(set(starts)) != len(starts):
            raise ValueError("duplicate starting-node IDs")
        if set(starts) - node_set:
            raise ValueError("start_nodes contains IDs absent from nodes")
        starts = sorted(starts)
    selected = {node: _select(node, candidates[node], policy, seed)
                for node in node_list}
    # node -> (endpoint_id, kind, observation hops, cycle-entry hops or None)
    resolved: dict[str, tuple[str, str, int, int | None]] = {}
    endpoints: dict[str, dict] = {}

    def backfill(path: list[str], endpoint: str, kind: str, hops: int,
                 cycle_entry_hops: int | None) -> None:
        for node in reversed(path):
            hops += 1
            if cycle_entry_hops is not None:
                cycle_entry_hops += 1
            resolved[node] = (endpoint, kind, hops, cycle_entry_hops)

    for start in node_list:
        if start in resolved:
            continue
        path: list[str] = []
        positions: dict[str, int] = {}
        node = start
        while True:
            if node in resolved:
                backfill(path, *resolved[node])
                break
            if node in positions:
                cycle_start = positions[node]
                cycle = path[cycle_start:]
                rotation = cycle.index(min(cycle))
                canonical = cycle[rotation:] + cycle[:rotation]
                endpoint = _json_id(["cycle", canonical])
                endpoints[endpoint] = {"kind": "cycle", "cycle_nodes": canonical}
                for member in cycle:
                    resolved[member] = (endpoint, "cycle", len(cycle), 0)
                backfill(path[:cycle_start], endpoint, "cycle", len(cycle), 0)
                break
            positions[node] = len(path)
            path.append(node)
            target = selected[node]
            if target is None:
                endpoint = _json_id(["deadend", node])
                endpoints[endpoint] = {"kind": "deadend", "terminal_node": node}
                resolved[node] = (endpoint, "deadend", 0, None)
                backfill(path[:-1], endpoint, "deadend", 0, None)
                break
            if target not in node_set:
                kind = target.partition(":")[0]
                endpoint = _json_id([kind, target])
                endpoints[endpoint] = {"kind": kind, "terminal_target": target}
                resolved[node] = (endpoint, kind, 1, None)
                backfill(path[:-1], endpoint, kind, 1, None)
                break
            node = target

    total = len(starts)
    basin_counts = Counter(resolved[node][0] for node in starts)
    terminal_counts = Counter(resolved[node][1] for node in starts)
    endpoints = {endpoint: record for endpoint, record in endpoints.items()
                 if basin_counts[endpoint] > 0}
    for endpoint, record in endpoints.items():
        record["basin_count"] = basin_counts[endpoint]
        record["basin_share"] = basin_counts[endpoint] / total if total else 0.0
    entropy = -sum((count / total) * math.log2(count / total)
                   for count in basin_counts.values()) if total else 0.0
    max_cycle_count = max((record["basin_count"] for record in endpoints.values()
                           if record["kind"] == "cycle"), default=0)
    largest_cycle_basins = sorted(endpoint for endpoint, record in endpoints.items()
                                 if record["kind"] == "cycle"
                                 and record["basin_count"] == max_cycle_count)
    choice_distribution = Counter(len(candidates[node]) for node in node_list)
    start_choice_distribution = Counter(len(candidates[node]) for node in starts)
    return {
        "policy": policy,
        "seed": seed,
        "node_count": len(node_list),
        "start_count": total,
        "selected_edge_count": sum(target is not None for target in selected.values()),
        "unique_eligible_target_count": sum(map(len, candidates.values())),
        "distinct_target_count_distribution": {
            str(count): frequency for count, frequency in sorted(choice_distribution.items())
        },
        "start_distinct_target_count_distribution": {
            str(count): frequency for count, frequency in sorted(start_choice_distribution.items())
        },
        "real_choice_node_count": sum(len(candidates[node]) > 1 for node in node_list),
        "real_choice_start_count": sum(len(candidates[node]) > 1 for node in starts),
        "real_choice_nodes": [node for node in node_list if len(candidates[node]) > 1],
        "real_choice_start_nodes": [node for node in starts if len(candidates[node]) > 1],
        "selected_outgoing": selected,
        "per_start": {
            node: {"endpoint": resolved[node][0], "terminal_kind": resolved[node][1],
                   "path_hops": resolved[node][2],
                   "hops_to_endpoint": resolved[node][3] if resolved[node][1] == "cycle"
                   else resolved[node][2],
                   "hops_to_cycle_entry": resolved[node][3],
                   "traversal_edges_to_repeat": resolved[node][2]
                   if resolved[node][1] == "cycle" else None}
            for node in starts
        },
        "endpoints": dict(sorted(endpoints.items())),
        "endpoint_count": len(endpoints),
        "terminal_counts": {kind: terminal_counts[kind] for kind in TERMINAL_KINDS},
        "terminal_fractions": {
            kind: terminal_counts[kind] / total if total else 0.0
            for kind in TERMINAL_KINDS
        },
        "cycle_basin_max_fraction": max_cycle_count / total if total else 0.0,
        "cycle_basin_max_count": max_cycle_count,
        "largest_cycle_basin_endpoints": largest_cycle_basins,
        "endpoint_entropy_bits": entropy,
    }


def compare_endpoints(left_result: dict, right_result: dict) -> dict:
    """Compare analyze() results on exactly the same starting-node population.

    Empty-corpus agreement fractions are None (undefined), not perfect agreement.
    """
    left = left_result["per_start"]
    right = right_result["per_start"]
    if set(left) != set(right):
        raise ValueError("endpoint comparisons require identical starting-node sets")
    total = len(left)
    changed = sorted(node for node in left
                     if left[node]["endpoint"] != right[node]["endpoint"])
    same_kind = sum(left[node]["terminal_kind"] == right[node]["terminal_kind"]
                    for node in left)
    return {
        "start_count": total,
        "endpoint_agreement_count": total - len(changed),
        "endpoint_agreement_fraction": (total - len(changed)) / total if total else None,
        "terminal_kind_agreement_count": same_kind,
        "terminal_kind_agreement_fraction": same_kind / total if total else None,
        "changed_starts": changed,
    }


def all_link_summary(nodes: list[str], outgoing: dict[str, list[str]]) -> dict:
    """Describe directed SCCs without turning exits into artificial graph nodes.

    An internal-terminal SCC has no edge to another internal SCC. It is open if
    any member has a tagged exit; it is closed-terminal otherwise. A singleton
    dead end is a closed-terminal SCC but not a cycle. ``open_scc_count`` counts
    SCCs with any edge leaving the SCC, including edges to another internal SCC.
    Tagged exits are separately exposed as ``has_direct_exit``. An SCC can have
    no tagged exit and still be open because it points to another SCC.
    No basin or dominance claim is made by these SCC counts.
    """
    import networkx as nx

    node_list, candidates = _validate(nodes, outgoing)
    node_set = set(node_list)
    graph = nx.DiGraph()
    graph.add_nodes_from(node_list)
    graph.add_edges_from((node, target) for node in node_list
                         for target in candidates[node] if target in node_set)
    components = sorted(tuple(sorted(component))
                        for component in nx.strongly_connected_components(graph))
    component_of = {node: index for index, members in enumerate(components)
                    for node in members}
    records = []
    exit_counts = Counter()
    for index, members in enumerate(components):
        exit_targets = set()
        member_exit_counts = Counter()
        internal_terminal = True
        for node in members:
            for target in candidates[node]:
                if target in node_set:
                    if component_of[target] != index:
                        internal_terminal = False
                else:
                    exit_targets.add(target)
                    member_exit_counts[target.partition(":")[0]] += 1
        exit_counts.update(member_exit_counts)
        records.append({
            "scc_id": f"scc:{index}",
            "nodes": list(members),
            "size": len(members),
            "has_cycle": len(members) > 1 or graph.has_edge(members[0], members[0]),
            "internal_terminal": internal_terminal,
            "has_internal_exit": not internal_terminal,
            "has_direct_exit": bool(exit_targets),
            "open": not internal_terminal or bool(exit_targets),
            "closed_terminal": internal_terminal and not exit_targets,
            "exit_targets": sorted(exit_targets),
            "exit_edge_counts": {kind: member_exit_counts[kind] for kind in EXIT_KINDS},
        })
    return {
        "networkx_version": nx.__version__,
        "node_count": len(node_list),
        "unique_edge_count": sum(map(len, candidates.values())),
        "internal_edge_count": graph.number_of_edges(),
        "exit_edge_count": sum(exit_counts.values()),
        "exit_edge_counts": {kind: exit_counts[kind] for kind in EXIT_KINDS},
        "scc_count": len(records),
        "internal_terminal_scc_count": sum(record["internal_terminal"] for record in records),
        "closed_terminal_scc_count": sum(record["closed_terminal"] for record in records),
        "terminal_scc_count": sum(record["closed_terminal"] for record in records),
        "closed_terminal_cycle_scc_count": sum(record["closed_terminal"] and record["has_cycle"]
                                               for record in records),
        "open_internal_terminal_scc_count": sum(record["internal_terminal"] and record["has_direct_exit"]
                                                for record in records),
        "open_scc_count": sum(record["open"] for record in records),
        "sccs_with_direct_tagged_exit_count": sum(record["has_direct_exit"] for record in records),
        "sccs": records,
    }

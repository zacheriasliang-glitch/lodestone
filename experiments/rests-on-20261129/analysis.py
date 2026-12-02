"""Pure statistics for the agreed rests-on contract; no corpus or file access.

H1 consumes parser-selected lists, never chooses fields or infers roles. Formats
are not pooled. Occurrences (including duplicates) remain permutation positions.
H2 consumes caller-resolved node identities and metadata, never resolves targets.
All supplied nodes remain in each relation graph, including isolated nodes; the
caller must fix the node universe and starting population before real analysis.
"""

from collections import Counter
from collections.abc import Mapping
from fractions import Fraction
import hashlib
import heapq
import json


PROTOCOL_REPLICATES = 10000
ROLES = frozenset({"GOVERNANCE", "ORIENTATION", "PRECEDENT", "HOST", "SUBSTANCE",
                   "UNKNOWN", "AMBIGUOUS"})
UNCERTAIN_ROLES = frozenset({"UNKNOWN", "AMBIGUOUS"})
RANKS = ("rank1", "rank2", "rank3", "last")


def _integer(value, name, minimum=0):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")


def permutation_indices(receipt_id, length, replicate):
    """Return original occurrence indices in the exact Appendix A6 permutation.

    At each descending Fisher-Yates index i, counter c starts at zero. SHA-256
    hashes compact, non-ASCII-escaped UTF-8 JSON [replicate, receipt_id, i, c].
    Rejection sampling eliminates finite-digest modulo imbalance; the sequence is
    deterministic pseudorandom, not an assertion of independent physical draws.
    """
    if not isinstance(receipt_id, str) or not receipt_id:
        raise ValueError("receipt_id must be a nonempty string")
    _integer(length, "length")
    _integer(replicate, "replicate")
    indices = list(range(length))
    for i in range(length - 1, 0, -1):
        counter = 0
        modulus = i + 1
        limit = ((1 << 256) // modulus) * modulus
        while True:
            encoded = json.dumps([replicate, receipt_id, i, counter],
                                 separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            value = int.from_bytes(hashlib.sha256(encoded).digest(), "big")
            if value < limit:
                break
            counter += 1
        j = value % modulus
        indices[i], indices[j] = indices[j], indices[i]
    return indices


def _validate_units(units):
    if not isinstance(units, (list, tuple)):
        raise TypeError("units must be a list or tuple")
    seen = set()
    validated = []
    for unit in units:
        if not isinstance(unit, Mapping):
            raise ValueError("each unit must be a mapping")
        identifier = unit.get("receipt_id")
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            raise ValueError("receipt IDs must be distinct nonempty strings")
        if unit.get("format") not in {"markdown", "json"}:
            raise ValueError("format must be markdown or json")
        roles = unit.get("roles")
        if not isinstance(roles, (list, tuple)) or any(
                not isinstance(role, str) or role not in ROLES for role in roles):
            raise ValueError("roles must be a sequence of declared role strings")
        flag = unit.get("sorted_flag")
        if not isinstance(flag, bool):
            raise ValueError("sorted_flag must be a boolean supplied by the parser")
        if flag and len(roles) < 3:
            raise ValueError("exact-sorted flag requires at least three occurrences")
        seen.add(identifier)
        validated.append({"receipt_id": identifier, "format": unit["format"],
                          "roles": tuple(roles), "sorted_flag": flag})
    return sorted(validated, key=lambda unit: unit["receipt_id"])


def _code(role, unknown_value):
    return int(role in {"GOVERNANCE", "ORIENTATION"}
               or (unknown_value == 1 and role in UNCERTAIN_ROLES))


def _position(rank, length):
    return length - 1 if rank == "last" else int(rank[-1]) - 1


def _rank_result(units, rank, unknown_value, null_counts, replicates):
    eligible = [unit for unit in units if rank != "rank3" or len(unit["roles"]) >= 3]
    denominator = len(eligible)
    base = {"denominator": denominator,
            "receipt_ids": [unit["receipt_id"] for unit in eligible]}
    if not denominator:
        return {**base, "status": "NOT_EVALUABLE", "observed_count": None,
                "observed_share": None, "analytic_expected_share": None,
                "analytic_expectation_fraction": None, "effect_S_minus_E": None,
                "permutation_mean": None, "permutation_mean_minus_E": None,
                "upper_tail_count": None, "upper_tail_score": None,
                "null_success_counts": []}
    observed = sum(_code(unit["roles"][_position(rank, len(unit["roles"]))], unknown_value)
                   for unit in eligible)
    expected = sum((Fraction(sum(_code(role, unknown_value) for role in unit["roles"]),
                             len(unit["roles"])) for unit in eligible), Fraction()) / denominator
    share = Fraction(observed, denominator)
    null_mean = Fraction(sum(null_counts), replicates * denominator)
    # Integers give exact tie handling, without floating-point comparisons.
    upper_tail = sum(count >= observed for count in null_counts)
    return {**base, "status": "EVALUATED", "observed_count": observed,
            "observed_share": float(share), "analytic_expected_share": float(expected),
            "analytic_expectation_fraction": {"numerator": expected.numerator,
                                               "denominator": expected.denominator},
            "effect_S_minus_E": float(share - expected),
            "permutation_mean": float(null_mean),
            "permutation_mean_minus_E": float(null_mean - expected),
            "upper_tail_count": upper_tail,
            "upper_tail_score": (1 + upper_tail) / (1 + replicates),
            "null_success_counts": null_counts}


def analyze_h1(units, *, replicates=PROTOCOL_REPLICATES, criterion_enabled=True):
    """Analyze parser-selected role lists separately by format and sensitivity.

    Each unit is {receipt_id, format, roles, sorted_flag}. Length < 2 is excluded
    after field selection; no replacement list is sought here. Four cells per
    format cross all/sorted-excluded lists with UNKNOWN/AMBIGUOUS coded 0/1.
    rank1, rank2, rank3 and last use the same occurrence permutation, with rank3
    restricted to length >= 3. Raw null counts are indexed by replicate 0..N-1.

    Only Markdown/all_lists_unknown_zero/rank1 at N=10000 receives the agreed
    confirmatory criterion. Other scores remain explicitly descriptive. E uses
    the current coding and rank's receipt population. Finite permutation-mean
    deviation from analytic E is reported, not incorrectly required to equal 0.
    Set criterion_enabled=False for historical-parser and layout sensitivities:
    they retain the same descriptive scores but cannot receive a confirmatory
    criterion. The caller records the specific sensitivity provenance separately.
    """
    _integer(replicates, "replicates", 1)
    if not isinstance(criterion_enabled, bool):
        raise ValueError("criterion_enabled must be a boolean")
    validated = _validate_units(units)
    output = {"schema": "lodestone-rests-on-h1/v1", "replicates": replicates,
              "protocol_replicates": PROTOCOL_REPLICATES,
              "criterion_enabled": criterion_enabled,
              "replicate_range": {"start": 0, "stop_exclusive": replicates},
              "formats_pooled": False, "formats": {}}
    for format_name in ("markdown", "json"):
        population = [unit for unit in validated if unit["format"] == format_name]
        eligible = [unit for unit in population if len(unit["roles"]) >= 2]
        cells = {}
        for exclude_sorted in (False, True):
            for unknown_value in (0, 1):
                name = ("exclude_sorted" if exclude_sorted else "all_lists") + "_unknown_" + ("zero" if unknown_value == 0 else "one")
                chosen = [unit for unit in eligible if not exclude_sorted or not unit["sorted_flag"]]
                cells[name] = {"exclude_sorted": exclude_sorted, "unknown_value": unknown_value,
                               "units": chosen, "null_counts": {rank: [0] * replicates for rank in RANKS}}
        # Permute each receipt once per replicate and reuse it across all cells/ranks.
        for unit in eligible:
            n = len(unit["roles"])
            codes = {value: tuple(_code(role, value) for role in unit["roles"]) for value in (0, 1)}
            positions = {rank: _position(rank, n) for rank in RANKS if rank != "rank3" or n >= 3}
            active = [cell for cell in cells.values() if not cell["exclude_sorted"] or not unit["sorted_flag"]]
            for replicate in range(replicates):
                permutation = permutation_indices(unit["receipt_id"], n, replicate)
                for cell in active:
                    coded = codes[cell["unknown_value"]]
                    for rank, position in positions.items():
                        cell["null_counts"][rank][replicate] += coded[permutation[position]]
        rendered_cells = {}
        for name, cell in cells.items():
            rank_results = {rank: _rank_result(cell["units"], rank, cell["unknown_value"],
                                               cell["null_counts"][rank], replicates)
                            for rank in RANKS}
            applicable = (criterion_enabled and format_name == "markdown" and name == "all_lists_unknown_zero"
                          and replicates == PROTOCOL_REPLICATES)
            rank1 = rank_results["rank1"]
            met = rank1["upper_tail_score"] <= 0.025 if applicable and rank1["status"] == "EVALUATED" else None
            criterion_status = ("NOT_EVALUABLE" if rank1["status"] == "NOT_EVALUABLE" else
                                "MET" if met is True else "NOT_MET" if met is False else "NOT_APPLICABLE")
            rendered_cells[name] = {
                "status": rank1["status"], "unknown_value": cell["unknown_value"],
                "exclude_sorted": cell["exclude_sorted"], "eligible_receipt_count": len(cell["units"]),
                "sorted_excluded_count": len(eligible) - len(cell["units"]), "ranks": rank_results,
                "criterion": {"applicable": applicable, "rank": "rank1", "threshold": 0.025,
                              "status": criterion_status, "met": met,
                              "interpretation": "Recorded-order exceedance only; not causation, equivalence or robustness to every UNKNOWN assignment."},
            }
        output["formats"][format_name] = {
            "inference_scope": ("confirmatory_format_subset" if criterion_enabled else "descriptive_only")
            if format_name == "markdown" else "exploratory",
            "input_receipt_count": len(population), "eligible_receipt_count": len(eligible),
            "empty_list_count": sum(len(unit["roles"]) == 0 for unit in population),
            "singleton_count": sum(len(unit["roles"]) == 1 for unit in population),
            "sorted_flag_count": sum(unit["sorted_flag"] for unit in eligible),
            "analyses": rendered_cells,
        }
    return output


def _validate_graph(nodes, edges, start_nodes):
    if not isinstance(nodes, Mapping):
        raise TypeError("nodes must map explicit IDs to metadata")
    for node, metadata in nodes.items():
        if not isinstance(node, str) or not node or not isinstance(metadata, Mapping):
            raise ValueError("node IDs must be nonempty strings with mapping metadata")
        if not isinstance(metadata.get("terminal_class"), str) or not metadata["terminal_class"]:
            raise ValueError("every node requires an explicit terminal_class")
        if not isinstance(metadata.get("role", "UNKNOWN"), str):
            raise ValueError("node role must be a string")
    if not isinstance(edges, (list, tuple)):
        raise TypeError("edges must be a list or tuple")
    counts = Counter()
    for edge in edges:
        if not isinstance(edge, Mapping) or edge.get("relation") not in {"B", "P"}:
            raise ValueError("each edge requires relation B or P")
        source, target = edge.get("source"), edge.get("target")
        if not isinstance(source, str) or not isinstance(target, str) or source not in nodes or target not in nodes:
            raise ValueError("both edge endpoints must be explicitly supplied nodes")
        occurrences = edge.get("occurrences", 1)
        _integer(occurrences, "edge occurrences", 1)
        counts[(edge["relation"], source, target)] += occurrences
    if isinstance(start_nodes, (str, bytes)):
        raise ValueError("start_nodes must be a sequence of node IDs, not a string")
    starts = sorted(nodes) if start_nodes is None else list(start_nodes)
    if any(not isinstance(node, str) or node not in nodes for node in starts) or len(set(starts)) != len(starts):
        raise ValueError("start_nodes must be distinct supplied node IDs")
    return counts, sorted(starts)


def _components(adjacency):
    """Iterative Kosaraju SCC decomposition, independent of NetworkX."""
    visited = set()
    finish = []
    for start in sorted(adjacency):
        if start in visited:
            continue
        visited.add(start)
        stack = [(start, iter(sorted(adjacency[start])))]
        while stack:
            node, successors = stack[-1]
            target = next(successors, None)
            if target is None:
                finish.append(node)
                stack.pop()
            elif target not in visited:
                visited.add(target)
                stack.append((target, iter(sorted(adjacency[target]))))
    reverse = {node: set() for node in adjacency}
    for source, targets in adjacency.items():
        for target in targets:
            reverse[target].add(source)
    assigned = set()
    components = []
    for start in reversed(finish):
        if start in assigned:
            continue
        component = set()
        pending = [start]
        assigned.add(start)
        while pending:
            node = pending.pop()
            component.add(node)
            for target in reverse[node] - assigned:
                assigned.add(target)
                pending.append(target)
        components.append(tuple(sorted(component)))
    return sorted(components)


def _relation_summary(nodes, counts, starts, relation):
    edges = {(source, target): count for (kind, source, target), count in counts.items() if kind == relation}
    adjacency = {node: set() for node in nodes}
    indegree = Counter()
    for source, target in edges:
        adjacency[source].add(target)
        indegree[target] += 1
    components = _components(adjacency)
    owner = {node: index for index, members in enumerate(components) for node in members}
    outgoing = {index: set() for index in range(len(components))}
    incoming = Counter()
    for source, target in edges:
        left, right = owner[source], owner[target]
        if left != right:
            outgoing[left].add(right)
    for targets in outgoing.values():
        incoming.update(targets)
    pending = [index for index in outgoing if incoming[index] == 0]
    heapq.heapify(pending)
    topological = []
    while pending:
        index = heapq.heappop(pending)
        topological.append(index)
        for target in sorted(outgoing[index]):
            incoming[target] -= 1
            if incoming[target] == 0:
                heapq.heappush(pending, target)
    if len(topological) != len(components):
        raise RuntimeError("SCC condensation unexpectedly contains a cycle")
    shortest, longest, reachable, terminal_classes = {}, {}, {}, {}
    records = []
    for index in reversed(topological):
        if not outgoing[index]:
            members = components[index]
            cyclic = len(members) > 1 or members[0] in adjacency[members[0]]
            terminal_classes[index] = "TERMINAL_CYCLIC" if cyclic else nodes[members[0]]["terminal_class"]
            shortest[index] = longest[index] = 0
            reachable[index] = {index}
        else:
            shortest[index] = 1 + min(shortest[target] for target in outgoing[index])
            longest[index] = 1 + max(longest[target] for target in outgoing[index])
            reachable[index] = set().union(*(reachable[target] for target in outgoing[index]))
    for index, members in enumerate(components):
        records.append({"scc_id": f"scc:{index}", "nodes": list(members),
                        "has_cycle": len(members) > 1 or members[0] in adjacency[members[0]],
                        "outgoing_sccs": [f"scc:{target}" for target in sorted(outgoing[index])],
                        "terminal": index in terminal_classes,
                        "terminal_class": terminal_classes.get(index)})
    reach_counts = Counter(terminal for node in starts for terminal in reachable[owner[node]])
    terminals = [{**records[index], "reachable_from_start_count": reach_counts[index],
                  "reachable_from_start_share": reach_counts[index] / len(starts) if starts else None}
                 for index in sorted(terminal_classes)]
    role_groups = {}
    for role in sorted({metadata.get("role", "UNKNOWN") for metadata in nodes.values()}):
        ranked = sorted((node for node in nodes if nodes[node].get("role", "UNKNOWN") == role and indegree[node] > 0),
                        key=lambda node: (-indegree[node], node))
        top = ranked[:5]
        role_total = sum(indegree[node] for node in ranked)
        top_total = sum(indegree[node] for node in top)
        role_groups[role] = {"type_in_degree_total": role_total, "top5_in_degree_total": top_total,
                             "top5_share_within_type": top_total / role_total if role_total else None,
                             "top5_share_all_edges": top_total / len(edges) if edges else None,
                             "top5_nodes": [{"node": node, "in_degree": indegree[node]} for node in top],
                             "tie_break": "lexicographic node ID; topology counts unique edges, not occurrences"}
    return {
        "relation": relation, "node_count": len(nodes), "start_count": len(starts),
        "node_universe": "All supplied nodes, including nodes isolated in this relation.",
        "unique_edge_count": len(edges), "edge_occurrence_count": sum(edges.values()),
        "repeated_occurrence_count": sum(edges.values()) - len(edges),
        "in_degree": {node: indegree[node] for node in sorted(nodes)}, "top5_by_role": role_groups,
        "scc_count": len(components), "sccs": records, "terminal_components": terminals,
        "terminal_component_counts_by_class": dict(sorted(Counter(terminal_classes.values()).items())),
        "per_start": {node: {"scc_id": f"scc:{owner[node]}",
                             "shortest_terminal_distance": shortest[owner[node]],
                             "longest_terminal_distance": longest[owner[node]],
                             "reachable_terminal_sccs": [f"scc:{index}" for index in sorted(reachable[owner[node]])],
                             "reachable_observed_root_sccs": [f"scc:{index}" for index in sorted(reachable[owner[node]])
                                                              if terminal_classes[index] == "OBSERVED_ROOT"]}
                      for node in starts},
        "reachability_note": "Terminal reachability sets overlap; their start shares need not sum to one. Distances count condensation edges, not original graph hops.",
    }


def analyze_h2(nodes, edges, *, start_nodes=None):
    """Return separate B/P descriptive graph summaries, without a rewiring null.

    nodes maps each explicit ID to {terminal_class: str, role: str (optional)}.
    Every endpoint must exist in nodes, including distinct unresolved/external
    targets. Edges are {relation: 'B'|'P', source, target, occurrences: int=1}.
    Repeated edge records/counts add to occurrence accounting but not topology.
    Terminal singleton classes are preserved verbatim; terminal cycles override
    them with TERMINAL_CYCLIC. No semantic class or target identity is inferred.
    """
    counts, starts = _validate_graph(nodes, edges, start_nodes)
    return {"schema": "lodestone-rests-on-h2/v1", "descriptive_only": True,
            "relations": {relation: _relation_summary(nodes, counts, starts, relation)
                          for relation in ("B", "P")}}

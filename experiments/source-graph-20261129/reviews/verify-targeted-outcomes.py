"""Portable retention of the executed post-outcome numerical cross-check.

Uses only the standard library; does not import graph_metrics or NetworkX.
This checks saved extraction/results, not the separate manual source inspection.
Run from any directory. Defaults to the retained initial results-run-01 tree.
"""

import argparse
from collections import Counter
import json
from pathlib import Path


def trace(start, selected):
    seen = {}
    path = []
    node = start
    while node in selected:
        if node in seen:
            cycle = path[seen[node]:]
            rotation = cycle.index(min(cycle))
            cycle = cycle[rotation:] + cycle[:rotation]
            return ["cycle", cycle], seen[node], path + [node]
        seen[node] = len(path)
        path.append(node)
        target = selected[node]
        if target is None:
            return ["deadend", node], len(path) - 1, path
        node = target
    return [node.split(":", 1)[0], node], len(path), path + [node]


def verify(study, results_root):
    loaded = {}
    report = {"status": "PASS", "results_root": str(results_root), "arms": {}}
    for arm in ["primary_prose", "secondary_prose"]:
        extraction = json.loads((study / (arm + ".json")).read_text())
        summary = json.loads((study / results_root / arm / "RESULT.json").read_text())
        loaded[arm] = {}
        arm_report = {"policies": {}}
        for policy in ["first", "last"]:
            saved = json.loads((study / results_root / arm / (policy + ".json")).read_text())
            unique = {node: list(dict.fromkeys(extraction["outgoing"][node]))
                      for node in extraction["nodes"]}
            selected = {node: (targets[0] if policy == "first" else targets[-1])
                        if targets else None for node, targets in unique.items()}
            assert selected == saved["selected_outgoing"], (arm, policy, "selected edges")
            observed = {node: trace(node, selected) for node in extraction["primary_starts"]}
            assert set(observed) == set(saved["per_start"]), (arm, policy, "start population")
            for node, (endpoint, hops, path) in observed.items():
                record = saved["per_start"][node]
                assert endpoint == json.loads(record["endpoint"]), (arm, policy, node, "endpoint")
                expected_hops = record["hops_to_cycle_entry"] if record["terminal_kind"] == "cycle" else record["path_hops"]
                assert hops == expected_hops, (arm, policy, node, "hops")
            counts = Counter(value[0][0] for value in observed.values())
            assert all(saved["terminal_counts"][kind] == counts[kind]
                       for kind in saved["terminal_counts"]), (arm, policy, "terminal counts")
            loaded[arm][policy] = observed
            arm_report["policies"][policy] = {
                "starts": len(observed), "terminal_counts": dict(counts),
                "sum_endpoint_hops": sum(value[1] for value in observed.values()),
            }

        # SCCs independently obtained through pairwise mutual reachability.
        nodes = set(extraction["nodes"])
        adjacency = {node: set(extraction["outgoing"][node]) & nodes for node in nodes}
        reach = {}
        for node in nodes:
            visited = {node}
            pending = [node]
            while pending:
                current = pending.pop()
                new = adjacency[current] - visited
                visited.update(new)
                pending.extend(new)
            reach[node] = visited
        components = {frozenset(other for other in reach[node] if node in reach[other])
                      for node in nodes}
        saved_components = {frozenset(record["nodes"]): record
                            for record in summary["all_link_scc"]["sccs"]}
        assert components == set(saved_components), (arm, "SCC membership")
        cyclic = []
        for component in components:
            has_cycle = len(component) > 1 or any(node in adjacency[node] for node in component)
            exits = [(node, target) for node in component
                     for target in dict.fromkeys(extraction["outgoing"][node])
                     if target not in component]
            assert saved_components[component]["has_cycle"] == has_cycle
            assert saved_components[component]["closed_terminal"] == (not exits)
            assert saved_components[component]["open"] == bool(exits)
            if has_cycle:
                cyclic.append({"nodes": sorted(component), "open": bool(exits)})
        arm_report["scc_count"] = len(components)
        arm_report["cyclic_sccs"] = sorted(cyclic, key=lambda record: record["nodes"])
        arm_report["closed_cyclic_scc_count"] = sum(not record["open"] for record in cyclic)
        report["arms"][arm] = arm_report

    report["corpus_comparison"] = {}
    for policy in ["first", "last"]:
        primary = loaded["primary_prose"][policy]
        secondary = loaded["secondary_prose"][policy]
        report["corpus_comparison"][policy] = {
            "changes": [{"start": node, "primary": primary[node], "secondary": secondary[node]}
                        for node in sorted(primary) if primary[node][0] != secondary[node][0]],
            "terminal_type_changes": sum(primary[node][0][0] != secondary[node][0][0]
                                         for node in primary),
        }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--results-root", type=Path, default=Path("results-run-01"))
    args = parser.parse_args()
    print(json.dumps(verify(args.study, args.results_root), indent=2, sort_keys=True))

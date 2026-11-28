"""Reproduce fixed graph policies from already extracted, frozen input JSON."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

from graph_metrics import analyze, compare_endpoints, all_link_summary


def distribution(values, *, population="fixed_seeds"):
    descriptions = {
        "fixed_seeds": "Descriptive across fixed seeds; not a population interval",
        "starting_nodes": "Descriptive across the fixed starting-node population; not a population interval",
    }
    return {"n": len(values), "min": min(values), "median": statistics.median(values),
            "max": max(values), "mean": statistics.mean(values),
            "description": descriptions[population]}


def summarize_run(run):
    keys = ["policy", "seed", "node_count", "start_count", "unique_eligible_target_count",
            "distinct_target_count_distribution", "start_distinct_target_count_distribution",
            "real_choice_node_count", "real_choice_start_count", "terminal_counts",
            "terminal_fractions", "cycle_basin_max_fraction", "cycle_basin_max_count",
            "largest_cycle_basin_endpoints", "endpoint_entropy_bits", "endpoints"]
    result = {key: run[key] for key in keys}
    hops = [x["hops_to_cycle_entry"] if x["terminal_kind"] == "cycle" else x["path_hops"]
            for x in run["per_start"].values()]
    result["hops_to_cycle_entry_or_terminal"] = distribution(hops, population="starting_nodes") if hops else None
    return result


def validate_private_order(graph):
    """Gate lexical labels on actual original handle order, without reordering.

    An unresolved tag identifies an exit; it is not part of the serialized
    dependency handle and must not affect the lexical order being checked.
    """
    if not graph.get("private"):
        return
    for node in graph["nodes"]:
        targets = graph["outgoing"].get(node, [])
        if (not isinstance(targets, (list, tuple))
                or any(not isinstance(target, str) for target in targets)):
            raise ValueError("Private lexical control requires string target arrays")
        handles = [target.removeprefix("unresolved:") for target in targets]
        if handles != sorted(handles):
            raise ValueError("Private lexical control refuses unsorted dependency arrays")
    declared = graph.get("serialized_sorted_link_arrays")
    if declared is not None and (type(declared) is not int or declared != len(graph["nodes"])):
        raise ValueError("Private lexical control has an inconsistent sorted-array count")


def run_arm(graph_file, output):
    graph_file, output = Path(graph_file), Path(output)
    if output.exists():
        raise ValueError("Refusing to overwrite a prior study run")
    raw = graph_file.read_bytes()
    graph = json.loads(raw)
    validate_private_order(graph)
    starts = graph.get("primary_starts", graph["nodes"])
    output.mkdir(parents=True)
    runs = [analyze(graph["nodes"], graph["outgoing"], policy, start_nodes=starts)
            for policy in ["first", "last"]]
    random_runs = [analyze(graph["nodes"], graph["outgoing"], "random", seed, starts)
                   for seed in range(200)]
    for run in runs:
        (output / (run["policy"] + ".json")).write_text(json.dumps(run, indent=2) + "\n")
    # Raw per-node outcomes retained; compression has a fixed timestamp.
    with (output / "random-runs.json.gz").open("wb") as target:
        target.write(gzip.compress(json.dumps(random_runs, sort_keys=True).encode(), mtime=0))
    random_pairs = [compare_endpoints(random_runs[i], random_runs[i + 1])
                    for i in range(0, 200, 2)]
    (output / "random-pairs.json").write_text(json.dumps(random_pairs, indent=2) + "\n")
    first_last = compare_endpoints(*runs)
    first_random = [compare_endpoints(runs[0], run) for run in random_runs]
    concentrations = [x["cycle_basin_max_fraction"] for x in random_runs]
    result = {"schema": "lodestone-source-graph-results/v1",
              "computed_at": datetime.now(timezone.utc).isoformat(),
              "input_sha256": hashlib.sha256(raw).hexdigest(),
              "arm": graph.get("arm", "private_lexicographic_control"),
              "private": graph.get("private", False),
              "first": summarize_run(runs[0]), "last": summarize_run(runs[1]),
              "first_last_agreement": first_last,
              "random_cycle_concentration": distribution(concentrations),
              "random_pairs": random_pairs,
              "first_random_agreement": first_random,
              "random_terminal_fractions": {kind: distribution([x["terminal_fractions"][kind]
                                                                    for x in random_runs])
                                             for kind in runs[0]["terminal_fractions"]},
              "random_reference_position": {
                  policy: {"replicates_below": sum(v < run["cycle_basin_max_fraction"] for v in concentrations),
                           "replicates_equal": sum(v == run["cycle_basin_max_fraction"] for v in concentrations),
                           "replicates_above": sum(v > run["cycle_basin_max_fraction"] for v in concentrations)}
                  for policy, run in zip(["first", "last"], runs)},
              "all_link_scc": all_link_summary(graph["nodes"], graph["outgoing"]),
              "code_sha256": {name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                              for name in ["graph_metrics.py", "run_study.py"]}}
    if graph.get("private"):
        result["policy_labels"] = {"first": "lexicographic-min", "last": "lexicographic-max"}
    else:
        result["policy_labels"] = {"first": "first eligible distinct target", "last": "last of first-occurrence-distinct targets"}
    result["cycles_without_primary_start_member"] = {
        policy: [eid for eid, endpoint in run["endpoints"].items()
                 if endpoint["kind"] == "cycle" and not (set(endpoint["cycle_nodes"]) & set(starts))]
        for policy, run in zip(["first", "last"], runs)}
    (output / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph")
    parser.add_argument("output")
    args = parser.parse_args()
    result = run_arm(args.graph, args.output)
    print(json.dumps({"arm": result["arm"], "starts": result["first"]["start_count"],
                      "first_terminal_counts": result["first"]["terminal_counts"],
                      "last_terminal_counts": result["last"]["terminal_counts"]}, indent=2))

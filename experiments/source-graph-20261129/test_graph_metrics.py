"""Synthetic accounting/semantics tests; no real corpus is read."""

import unittest

from graph_metrics import analyze, all_link_summary, compare_endpoints


class FunctionalGraphTests(unittest.TestCase):
    def test_cycle_tail_self_cycle_and_dead_end(self):
        result = analyze(
            ["tail", "a", "b", "self", "dead"],
            {"tail": ["a"], "a": ["b"], "b": ["a"], "self": ["self"]},
        )
        starts = result["per_start"]
        self.assertEqual(starts["tail"]["endpoint"], starts["b"]["endpoint"])
        self.assertEqual(starts["tail"]["path_hops"], 3)
        self.assertEqual(starts["a"]["path_hops"], 2)
        self.assertEqual(starts["b"]["path_hops"], 2)
        self.assertEqual(starts["tail"]["hops_to_cycle_entry"], 1)
        self.assertEqual(starts["tail"]["hops_to_endpoint"], 1)
        self.assertEqual(starts["a"]["hops_to_cycle_entry"], 0)
        self.assertEqual(starts["a"]["hops_to_endpoint"], 0)
        self.assertEqual(starts["tail"]["traversal_edges_to_repeat"], 3)
        self.assertIsNone(starts["dead"]["hops_to_cycle_entry"])
        self.assertIsNone(starts["dead"]["traversal_edges_to_repeat"])
        self.assertEqual(starts["self"]["path_hops"], 1)
        self.assertEqual(starts["dead"]["path_hops"], 0)
        self.assertEqual(result["cycle_basin_max_fraction"], 3 / 5)
        self.assertEqual(result["terminal_counts"]["cycle"], 4)
        cycle = result["endpoints"][starts["tail"]["endpoint"]]
        self.assertEqual(cycle["cycle_nodes"], ["a", "b"])
        self.assertEqual(cycle["basin_count"], 3)

    def test_distinct_exit_targets_and_dead_ends_remain_distinct(self):
        nodes = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
        result = analyze(nodes, {
            "a": ["external:https://one.example"],
            "b": ["external:https://two.example"],
            "c": ["unresolved:missing.md"], "d": ["boundary:outside.md"],
            "g": ["a"], "h": ["external:https://one.example"], "i": ["e"],
        })
        starts = result["per_start"]
        self.assertNotEqual(starts["a"]["endpoint"], starts["b"]["endpoint"])
        self.assertNotEqual(starts["e"]["endpoint"], starts["f"]["endpoint"])
        self.assertEqual(starts["a"]["endpoint"], starts["h"]["endpoint"])
        self.assertEqual(starts["g"]["path_hops"], 2)
        self.assertEqual(starts["g"]["hops_to_endpoint"], 2)
        self.assertEqual(starts["i"]["path_hops"], 1)
        self.assertEqual(starts["i"]["hops_to_endpoint"], 1)
        self.assertEqual(result["terminal_counts"], {
            "cycle": 0, "deadend": 3, "external": 4, "unresolved": 1, "boundary": 1,
        })
        self.assertEqual(result["endpoint_count"], 6)

    def test_cycle_id_retains_direction_but_is_rotation_invariant(self):
        forward = {"a": ["b"], "b": ["c"], "c": ["a"]}
        rotated = {"c": ["a"], "a": ["b"], "b": ["c"]}
        reverse = {"a": ["c"], "b": ["a"], "c": ["b"]}
        one = analyze(["a", "b", "c"], forward)
        two = analyze(["c", "a", "b"], rotated)
        three = analyze(["c", "b", "a"], reverse)
        self.assertEqual(one, two)
        self.assertEqual(compare_endpoints(one, two)["endpoint_agreement_fraction"], 1.0)
        self.assertEqual(compare_endpoints(one, three)["endpoint_agreement_fraction"], 0.0)

    def test_first_last_use_stable_unique_targets(self):
        nodes = ["source", "a", "b"]
        outgoing = {"source": ["a", "b", "a"]}
        first = analyze(nodes, outgoing)
        last = analyze(nodes, outgoing, "last")
        self.assertEqual(first["selected_outgoing"]["source"], "a")
        self.assertEqual(last["selected_outgoing"]["source"], "b")
        self.assertEqual(first["unique_eligible_target_count"], 2)
        comparison = compare_endpoints(first, last)
        self.assertEqual(comparison["changed_starts"], ["source"])
        self.assertEqual(comparison["endpoint_agreement_fraction"], 2 / 3)
        self.assertEqual(comparison["terminal_kind_agreement_fraction"], 1.0)

    def test_random_repeat_target_and_iteration_order_invariance(self):
        nodes = ["a", "b", "c", "d"]
        base = {node: ["a", "b", "c", "external:x"] for node in nodes}
        shuffled = {node: ["external:x", "c", "a", "b", "c", "c"]
                    for node in reversed(nodes)}
        one = analyze(nodes, base, "random", 1729)
        two = analyze(list(reversed(nodes)), shuffled, "random", 1729)
        self.assertEqual(one, two)
        self.assertEqual(one, analyze(nodes, base, "random", 1729))
        # Adding an unrelated document must not reseed existing node choices.
        expanded = analyze(nodes + ["z"], base, "random", 1729)
        for node in nodes:
            self.assertEqual(one["selected_outgoing"][node],
                             expanded["selected_outgoing"][node])

    def test_random_is_one_fixed_selection_per_node_not_per_visit(self):
        nodes = ["a", "b", "c"]
        outgoing = {"a": ["a", "b"], "b": ["a", "c"], "c": ["b", "c"]}
        for seed in range(25):
            result = analyze(nodes, outgoing, "random", seed)
            self.assertEqual(result["terminal_counts"]["cycle"], 3)
            # Independently walk the already selected edges to the first repeat.
            for start in nodes:
                visited = set()
                current = start
                hops = 0
                while current not in visited:
                    visited.add(current)
                    current = result["selected_outgoing"][current]
                    hops += 1
                self.assertEqual(result["per_start"][start]["path_hops"], hops)

    def test_conservation_and_entropy_use_all_starts(self):
        nodes = ["a", "b", "c", "d"]
        result = analyze(nodes, {"a": ["a"], "b": ["a"]})
        self.assertEqual(sum(x["basin_count"] for x in result["endpoints"].values()), 4)
        self.assertAlmostEqual(sum(x["basin_share"] for x in result["endpoints"].values()), 1)
        self.assertEqual(sum(result["terminal_counts"].values()), 4)
        self.assertAlmostEqual(sum(result["terminal_fractions"].values()), 1)
        self.assertAlmostEqual(result["endpoint_entropy_bits"], 1.5)
        self.assertEqual(result["cycle_basin_max_fraction"], 0.5)

    def test_long_chain_does_not_require_recursion(self):
        nodes = [f"n{i:05}" for i in range(2500)]
        outgoing = {left: [right] for left, right in zip(nodes, nodes[1:])}
        result = analyze(nodes, outgoing)
        self.assertEqual(result["per_start"][nodes[0]]["path_hops"], 2499)
        self.assertEqual(result["terminal_counts"]["deadend"], 2500)
        self.assertEqual(result["endpoint_count"], 1)

    def test_start_subset_preserves_graph_and_uses_fixed_denominator(self):
        nodes = ["a", "b", "tail", "unused"]
        outgoing = {"a": ["b"], "b": ["a"], "tail": ["a"]}
        result = analyze(nodes, outgoing, start_nodes=["tail", "unused"])
        full = analyze(nodes, outgoing)
        self.assertEqual(result["selected_outgoing"], full["selected_outgoing"])
        self.assertEqual(result["node_count"], 4)
        self.assertEqual(result["start_count"], 2)
        self.assertEqual(set(result["per_start"]), {"tail", "unused"})
        self.assertEqual(result["cycle_basin_max_fraction"], 0.5)
        self.assertEqual(result["terminal_counts"]["cycle"], 1)
        self.assertEqual(sum(record["basin_count"] for record in result["endpoints"].values()), 2)
        only_tail = analyze(nodes, outgoing, start_nodes=["tail"])
        self.assertEqual(only_tail["endpoint_count"], 1)
        self.assertEqual(only_tail["cycle_basin_max_fraction"], 1.0)
        empty_starts = analyze(nodes, outgoing, start_nodes=[])
        self.assertEqual(empty_starts["node_count"], 4)
        self.assertEqual(empty_starts["start_count"], 0)
        self.assertEqual(empty_starts["endpoint_count"], 0)
        self.assertEqual(empty_starts["cycle_basin_max_fraction"], 0.0)

    def test_all_largest_cycle_ties_and_choice_counts(self):
        nodes = ["a", "b", "c", "d", "z"]
        outgoing = {"a": ["a"], "b": ["a", "a", "b"],
                    "c": ["c"], "d": ["c", "d", "external:x"]}
        result = analyze(nodes, outgoing)
        self.assertEqual(result["cycle_basin_max_fraction"], 2 / 5)
        ties = result["largest_cycle_basin_endpoints"]
        self.assertEqual(len(ties), 2)
        self.assertEqual({tuple(result["endpoints"][endpoint]["cycle_nodes"])
                          for endpoint in ties}, {("a",), ("c",)})
        self.assertEqual(result["distinct_target_count_distribution"],
                         {"0": 1, "1": 2, "2": 1, "3": 1})
        self.assertEqual(result["real_choice_node_count"], 2)
        self.assertEqual(result["real_choice_nodes"], ["b", "d"])
        subset = analyze(nodes, outgoing, start_nodes=["b", "z"])
        self.assertEqual(subset["real_choice_start_count"], 1)
        self.assertEqual(subset["real_choice_start_nodes"], ["b"])
        self.assertEqual(subset["start_distinct_target_count_distribution"],
                         {"0": 1, "2": 1})

    def test_empty_corpus_and_invalid_inputs(self):
        empty = analyze([], {})
        self.assertEqual(empty["endpoint_entropy_bits"], 0)
        self.assertEqual(empty["cycle_basin_max_fraction"], 0)
        self.assertIsNone(compare_endpoints(empty, empty)["endpoint_agreement_fraction"])
        invalid = [(["a", "a"], {}), (["a"], {"a": ["missing"]}),
                   (["a"], {"missing": []}), (["external:x"], {}),
                   (["a"], {"a": ["external:"]})]
        for nodes, outgoing in invalid:
            with self.subTest(nodes=nodes, outgoing=outgoing):
                with self.assertRaises(ValueError):
                    analyze(nodes, outgoing)
        with self.assertRaises(ValueError):
            analyze(["a"], {}, "unknown")
        with self.assertRaises(TypeError):
            analyze(["a"], {"a": "a"})
        with self.assertRaises(TypeError):
            analyze([], {}, seed=True)
        with self.assertRaises(ValueError):
            compare_endpoints(empty, analyze(["a"], {}))
        with self.assertRaises(ValueError):
            analyze(["a"], {}, start_nodes=["missing"])
        with self.assertRaises(ValueError):
            analyze(["a"], {}, start_nodes=["a", "a"])


class AllLinkTests(unittest.TestCase):
    def test_open_terminal_scc_is_not_closed_attractor(self):
        result = all_link_summary(
            ["a", "b", "c", "d", "e", "tail"],
            {"a": ["b", "external:x"], "b": ["a"], "c": ["c"],
             "e": ["boundary:outside"], "tail": ["a", "unresolved:missing"]},
        )
        records = {tuple(record["nodes"]): record for record in result["sccs"]}
        self.assertTrue(records[("a", "b")]["internal_terminal"])
        self.assertTrue(records[("a", "b")]["has_direct_exit"])
        self.assertFalse(records[("a", "b")]["closed_terminal"])
        self.assertTrue(records[("d",)]["closed_terminal"])
        self.assertFalse(records[("d",)]["has_cycle"])
        self.assertFalse(records[("tail",)]["internal_terminal"])
        self.assertTrue(records[("tail",)]["has_direct_exit"])
        self.assertEqual(result["scc_count"], 5)
        self.assertEqual(result["internal_terminal_scc_count"], 4)
        self.assertEqual(result["closed_terminal_scc_count"], 2)
        self.assertEqual(result["closed_terminal_cycle_scc_count"], 1)
        self.assertEqual(result["open_internal_terminal_scc_count"], 2)
        self.assertEqual(result["open_scc_count"], 3)
        self.assertEqual(result["internal_edge_count"], 4)
        self.assertEqual(result["exit_edge_count"], 3)
        self.assertEqual(sum(record["size"] for record in result["sccs"]), 6)

    def test_all_link_summary_is_permutation_invariant_and_deduplicated(self):
        one = all_link_summary(["a", "b"], {"a": ["b", "external:x"], "b": ["a"]})
        two = all_link_summary(["b", "a"], {"b": ["a"], "a": ["external:x", "b", "b"]})
        self.assertEqual(one, two)
        self.assertEqual(one["node_count"], 2)
        self.assertEqual(one["unique_edge_count"], 3)

    def test_internal_exit_alone_makes_scc_open(self):
        result = all_link_summary(["a", "b"], {"a": ["b"]})
        records = {tuple(record["nodes"]): record for record in result["sccs"]}
        self.assertTrue(records[("a",)]["open"])
        self.assertTrue(records[("a",)]["has_internal_exit"])
        self.assertFalse(records[("a",)]["has_direct_exit"])
        self.assertFalse(records[("b",)]["open"])
        self.assertEqual(result["open_scc_count"], 1)
        self.assertEqual(result["sccs_with_direct_tagged_exit_count"], 0)
        self.assertEqual(result["terminal_scc_count"], 1)

    def test_empty_all_link_graph(self):
        result = all_link_summary([], {})
        self.assertEqual(result["scc_count"], 0)
        self.assertEqual(result["unique_edge_count"], 0)
        self.assertEqual(result["sccs"], [])


if __name__ == "__main__":
    unittest.main()

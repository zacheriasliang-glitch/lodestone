"""Synthetic tests only: no receipt corpus, frozen inputs, or model calls."""

import copy
import json
import unittest
from unittest.mock import patch

from analysis import analyze_h1, analyze_h2, permutation_indices


def unit(identifier, roles, *, format_name="markdown", sorted_flag=False):
    return {"receipt_id": identifier, "format": format_name, "roles": roles, "sorted_flag": sorted_flag}


def primary(result, format_name="markdown"):
    return result["formats"][format_name]["analyses"]["all_lists_unknown_zero"]


def nodes(*names):
    return {name: {"terminal_class": "OBSERVED_ROOT", "role": "SUBSTANCE"} for name in names}


def edge(source, target, relation="P", occurrences=1):
    return {"relation": relation, "source": source, "target": target, "occurrences": occurrences}


class PermutationTests(unittest.TestCase):
    def test_known_ascii_and_unicode_vectors(self):
        self.assertEqual(permutation_indices("RCP-20261129T000000Z-abcdef012345", 6, 17), [1, 3, 5, 0, 2, 4])
        self.assertEqual(permutation_indices("réçu-猫", 5, 0), [4, 2, 1, 3, 0])
        self.assertEqual(permutation_indices("r", 0, 0), [])
        self.assertEqual(permutation_indices("r", 1, 0), [0])

    def test_rejection_and_counter_reset_per_index(self):
        calls = []
        values = iter([(1 << 256) - 1, 0, 1])
        class Digest:
            def __init__(self, value): self.value = value
            def digest(self): return self.value.to_bytes(32, "big")
        def fake_sha(data):
            calls.append(json.loads(data))
            return Digest(next(values))
        with patch("analysis.hashlib.sha256", side_effect=fake_sha):
            self.assertEqual(permutation_indices("r", 3, 5), [2, 1, 0])
        self.assertEqual(calls, [[5, "r", 2, 0], [5, "r", 2, 1], [5, "r", 1, 0]])


class H1Tests(unittest.TestCase):
    def test_all_ties_score_one_with_full_protocol_replicates(self):
        result = analyze_h1([unit("r", ["GOVERNANCE", "ORIENTATION"])])
        cell = primary(result)
        rank = cell["ranks"]["rank1"]
        self.assertEqual(result["replicates"], 10000)
        self.assertEqual(rank["upper_tail_score"], 1)
        self.assertEqual(rank["upper_tail_count"], 10000)
        self.assertEqual(rank["effect_S_minus_E"], 0)
        self.assertEqual(cell["criterion"]["status"], "NOT_MET")
        self.assertTrue(cell["criterion"]["applicable"])

    def test_empty_and_singleton_not_evaluable(self):
        result = analyze_h1([unit("empty", []), unit("single", ["GOVERNANCE"])], replicates=10)
        cell = primary(result)
        self.assertEqual(cell["status"], "NOT_EVALUABLE")
        for rank in cell["ranks"].values():
            self.assertIsNone(rank["observed_share"])
            self.assertIsNone(rank["upper_tail_score"])
            self.assertEqual(rank["null_success_counts"], [])
        self.assertEqual(result["formats"]["markdown"]["singleton_count"], 1)
        self.assertEqual(result["formats"]["markdown"]["empty_list_count"], 1)

    def test_tail_score_plus_one_and_observed_ties(self):
        # One tied replicate and two smaller replicates: (1 + 1)/(1 + 3).
        with patch("analysis.permutation_indices", side_effect=[[0, 1], [1, 0], [1, 0]]):
            result = analyze_h1([unit("r", ["GOVERNANCE", "SUBSTANCE"])], replicates=3)
        rank = primary(result)["ranks"]["rank1"]
        self.assertEqual(rank["null_success_counts"], [1, 0, 0])
        self.assertEqual(rank["upper_tail_count"], 1)
        self.assertEqual(rank["upper_tail_score"], 0.5)

    def test_layout_sensitivity_disables_criterion_without_changing_statistics(self):
        units = [unit("r", ["GOVERNANCE", "SUBSTANCE"])]
        enabled = analyze_h1(units)
        disabled = analyze_h1(units, criterion_enabled=False)
        self.assertEqual(primary(enabled)["ranks"], primary(disabled)["ranks"])
        self.assertTrue(primary(enabled)["criterion"]["applicable"])
        self.assertFalse(primary(disabled)["criterion"]["applicable"])
        self.assertIsNone(primary(disabled)["criterion"]["met"])
        self.assertEqual(primary(disabled)["criterion"]["status"], "NOT_APPLICABLE")
        self.assertEqual(disabled["formats"]["markdown"]["inference_scope"], "descriptive_only")
        with self.assertRaises(ValueError): analyze_h1([], criterion_enabled="false")

    def test_receipt_weighting_and_rank_specific_denominators(self):
        result = analyze_h1([unit("short", ["GOVERNANCE", "SUBSTANCE"]),
                             unit("long", ["SUBSTANCE"] * 5 + ["ORIENTATION"])], replicates=100)
        ranks = primary(result)["ranks"]
        self.assertEqual(ranks["rank1"]["denominator"], 2)
        self.assertEqual(ranks["rank1"]["observed_share"], 0.5)
        self.assertAlmostEqual(ranks["rank1"]["analytic_expected_share"], 1 / 3)
        self.assertAlmostEqual(ranks["rank1"]["effect_S_minus_E"], 1 / 6)
        self.assertEqual(ranks["rank3"]["denominator"], 1)
        self.assertAlmostEqual(ranks["rank3"]["analytic_expected_share"], 1 / 6)
        self.assertEqual(ranks["last"]["observed_share"], 0.5)

    def test_one_permutation_preserves_rank_joint_structure(self):
        result = analyze_h1([unit("r", ["GOVERNANCE", "SUBSTANCE", "SUBSTANCE"])], replicates=50)
        ranks = primary(result)["ranks"]
        for values in zip(*(ranks[rank]["null_success_counts"] for rank in ("rank1", "rank2", "rank3"))):
            self.assertEqual(sum(values), 1)
        self.assertEqual(ranks["last"]["null_success_counts"], ranks["rank3"]["null_success_counts"])

    def test_unknown_coding_changes_observed_and_expected_consistently(self):
        result = analyze_h1([unit("r", ["UNKNOWN", "GOVERNANCE", "AMBIGUOUS"])], replicates=40)
        cells = result["formats"]["markdown"]["analyses"]
        low = cells["all_lists_unknown_zero"]["ranks"]["rank1"]
        high = cells["all_lists_unknown_one"]["ranks"]["rank1"]
        self.assertEqual(low["observed_share"], 0)
        self.assertAlmostEqual(low["analytic_expected_share"], 1 / 3)
        self.assertEqual(high["observed_share"], 1)
        self.assertEqual(high["analytic_expected_share"], 1)
        self.assertEqual(high["permutation_mean"], 1)
        self.assertEqual(high["upper_tail_score"], 1)
        self.assertFalse(cells["all_lists_unknown_one"]["criterion"]["applicable"])

    def test_sorted_exclusion_format_separation_and_duplicate_occurrences(self):
        result = analyze_h1([unit("sorted", ["GOVERNANCE"] * 2 + ["SUBSTANCE"], sorted_flag=True),
                             unit("other", ["SUBSTANCE", "GOVERNANCE"], format_name="json")], replicates=20)
        markdown = result["formats"]["markdown"]["analyses"]
        self.assertEqual(markdown["all_lists_unknown_zero"]["eligible_receipt_count"], 1)
        self.assertAlmostEqual(markdown["all_lists_unknown_zero"]["ranks"]["rank1"]["analytic_expected_share"], 2 / 3)
        self.assertEqual(markdown["exclude_sorted_unknown_zero"]["status"], "NOT_EVALUABLE")
        self.assertEqual(primary(result, "json")["ranks"]["rank1"]["observed_share"], 0)
        self.assertFalse(primary(result, "json")["criterion"]["applicable"])

    def test_input_order_invariance_and_no_mutation(self):
        data = [unit("b", ["HOST", "GOVERNANCE"]), unit("a", ["ORIENTATION", "UNKNOWN", "PRECEDENT"])]
        before = copy.deepcopy(data)
        self.assertEqual(analyze_h1(data, replicates=25), analyze_h1(list(reversed(data)), replicates=25))
        self.assertEqual(data, before)

    def test_invalid_inputs_refuse_instead_of_silent_recoding(self):
        for data in [[unit("a", ["TYPO", "HOST"])],
                     [unit("a", ["HOST", "HOST"], sorted_flag=True)],
                     [unit("a", []), unit("a", [])]]:
            with self.assertRaises(ValueError): analyze_h1(data, replicates=2)
        with self.assertRaises(ValueError): analyze_h1([], replicates=0)


class H2Tests(unittest.TestCase):
    def test_overlapping_roots_and_condensation_distances(self):
        graph = nodes("a", "b", "c", "r1", "r2")
        links = [edge("a", "b"), edge("a", "c"), edge("b", "r1"), edge("c", "r1"), edge("c", "r2")]
        result = analyze_h2(graph, links, start_nodes=["a", "b", "r1"])["relations"]["P"]
        self.assertEqual(result["per_start"]["a"]["shortest_terminal_distance"], 2)
        self.assertEqual(result["per_start"]["a"]["longest_terminal_distance"], 2)
        self.assertEqual(len(result["per_start"]["a"]["reachable_terminal_sccs"]), 2)
        terminals = {x["nodes"][0]: x for x in result["terminal_components"]}
        self.assertEqual(terminals["r1"]["reachable_from_start_count"], 3)
        self.assertEqual(terminals["r2"]["reachable_from_start_count"], 1)
        self.assertGreater(sum(x["reachable_from_start_share"] for x in terminals.values()), 1)

    def test_shortest_and_longest_can_differ(self):
        result = analyze_h2(nodes("a", "b", "r"), [edge("a", "r"), edge("a", "b"), edge("b", "r")], start_nodes=["a"])["relations"]["P"]
        self.assertEqual(result["per_start"]["a"]["shortest_terminal_distance"], 1)
        self.assertEqual(result["per_start"]["a"]["longest_terminal_distance"], 2)

    def test_cycles_open_cycles_and_distinct_unresolved_endpoints(self):
        graph = nodes("a", "b", "c", "r", "missing", "ambiguous", "revision")
        graph["missing"]["terminal_class"] = "MISSING_OR_OUT_OF_CORPUS"
        graph["ambiguous"]["terminal_class"] = "AMBIGUOUS_TARGET"
        graph["revision"]["terminal_class"] = "UNRESOLVED_REVISION"
        links = [edge("a", "b"), edge("b", "a"), edge("b", "r"), edge("c", "c")]
        result = analyze_h2(graph, links)["relations"]["P"]
        self.assertEqual(result["per_start"]["a"]["shortest_terminal_distance"], 1)
        self.assertEqual(result["per_start"]["b"]["shortest_terminal_distance"], 1)
        self.assertEqual(result["terminal_component_counts_by_class"], {
            "AMBIGUOUS_TARGET": 1, "MISSING_OR_OUT_OF_CORPUS": 1, "OBSERVED_ROOT": 1,
            "TERMINAL_CYCLIC": 1, "UNRESOLVED_REVISION": 1})

    def test_relations_and_occurrence_counts_are_separate(self):
        graph = nodes("a", "b", "r")
        links = [edge("a", "b", occurrences=3), edge("a", "b", occurrences=2), edge("a", "r", "B")]
        result = analyze_h2(graph, links, start_nodes=["a"])["relations"]
        self.assertEqual(result["P"]["unique_edge_count"], 1)
        self.assertEqual(result["P"]["edge_occurrence_count"], 5)
        self.assertEqual(result["P"]["repeated_occurrence_count"], 4)
        self.assertEqual(result["P"]["in_degree"]["b"], 1)
        self.assertEqual(result["P"]["in_degree"]["r"], 0)
        self.assertEqual(result["B"]["in_degree"]["r"], 1)
        self.assertEqual(result["P"]["top5_by_role"]["SUBSTANCE"]["top5_share_all_edges"], 1)

    def test_order_invariance_and_empty_start_population(self):
        graph = nodes("a", "b", "r")
        links = [edge("a", "b"), edge("b", "r")]
        one = analyze_h2(graph, links, start_nodes=[])
        two = analyze_h2(dict(reversed(list(graph.items()))), list(reversed(links)), start_nodes=[])
        self.assertEqual(one, two)
        self.assertEqual(one["relations"]["P"]["per_start"], {})
        self.assertIsNone(one["relations"]["P"]["terminal_components"][0]["reachable_from_start_share"])
        self.assertEqual(analyze_h2({}, [])["relations"]["P"]["scc_count"], 0)

    def test_top_five_type_and_all_edge_denominators(self):
        graph = nodes("a", "b", "c", "s", *(f"g{i}" for i in range(1, 7)))
        for i in range(1, 7): graph[f"g{i}"]["role"] = "GOVERNANCE"
        links = [edge("a", f"g{i}", "B") for i in range(1, 7)] + [edge("b", "s", "B"), edge("c", "s", "B")]
        result = analyze_h2(graph, links)["relations"]["B"]["top5_by_role"]["GOVERNANCE"]
        self.assertEqual(result["type_in_degree_total"], 6)
        self.assertEqual(result["top5_in_degree_total"], 5)
        self.assertEqual(result["top5_share_within_type"], 5 / 6)
        self.assertEqual(result["top5_share_all_edges"], 5 / 8)
        self.assertEqual([item["node"] for item in result["top5_nodes"]], [f"g{i}" for i in range(1, 6)])

    def test_long_chain_is_iterative(self):
        names = [f"n{i:04}" for i in range(1200)]
        result = analyze_h2(nodes(*names), [edge(a, b) for a, b in zip(names, names[1:])], start_nodes=[names[0]])
        self.assertEqual(result["relations"]["P"]["per_start"][names[0]]["longest_terminal_distance"], 1199)

    def test_unresolved_node_identity_must_be_explicit(self):
        with self.assertRaises(ValueError): analyze_h2(nodes("a"), [edge("a", "missing")])
        with self.assertRaises(ValueError): analyze_h2({"a": {}}, [])
        with self.assertRaises(ValueError): analyze_h2(nodes("a"), [edge("a", "a", occurrences=0)])
        with self.assertRaises(ValueError): analyze_h2(nodes("a"), [], start_nodes=["a", "a"])
        with self.assertRaises(ValueError): analyze_h2(nodes("a"), [], start_nodes="a")


if __name__ == "__main__":
    unittest.main()

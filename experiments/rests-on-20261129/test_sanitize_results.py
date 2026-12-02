"""Synthetic public-export checks; no private corpus or outcome access."""

from copy import deepcopy
import json
import unittest

from analysis import analyze_h1, analyze_h2
from sanitize_results import ExportError, public_json_bytes, sanitize_h1, sanitize_h2


SECRET = "PRIVATE-SENTINEL-/Users/private/source/RCP-20990101T000000Z-abcdef012345"
HASH_ID = "repository-path:" + "a" * 64


def inject_extras(value):
    """Add hidden text in every object, including otherwise numeric objects."""
    if isinstance(value, dict):
        for child in list(value.values()): inject_extras(child)
        value["unexpected_private_payload"] = {"path": SECRET, "hashed_endpoint": HASH_ID}
    elif isinstance(value, list):
        for child in value: inject_extras(child)


def h1_fixture():
    return analyze_h1([
        {"receipt_id": SECRET, "format": "markdown", "roles": ["GOVERNANCE", "SUBSTANCE", "UNKNOWN"], "sorted_flag": False},
        {"receipt_id": HASH_ID, "format": "markdown", "roles": ["SUBSTANCE", "ORIENTATION"], "sorted_flag": False},
        {"receipt_id": "private-json", "format": "json", "roles": ["ORIENTATION", "SUBSTANCE", "GOVERNANCE"], "sorted_flag": True},
    ], replicates=31)


def h2_fixture():
    names = [SECRET + str(i) for i in range(6)] + [HASH_ID]
    a, b, x, y, c, d, isolated = names
    nodes = {name: {"terminal_class": "OBSERVED_ROOT", "role": "PRECEDENT",
                    "resolution_states": ["RESOLVED"], "role_states": ["PRECEDENT"],
                    "path": SECRET, "revision": HASH_ID, "observed_versions": [{"private": SECRET}]}
             for name in names}
    nodes[x].update(terminal_class="MIXED_RESOLUTION", role="AMBIGUOUS",
                    resolution_states=["MISSING", "RESOLVED", "MISSING"],
                    role_states=["UNKNOWN", "GOVERNANCE"])
    nodes[y].update(role="ORIENTATION", role_states=["ORIENTATION"])
    edges = [{"relation": "B", "source": source, "target": target,
              "occurrences": 2 if (source, target) == (a, x) else 1}
             for source, target in ((a, x), (a, y), (b, c), (c, d), (d, c))]
    graph = {"relation": "B", "projection": "logical", "nodes": nodes,
             "edges": edges, "start_nodes": [a, b, isolated], "private": SECRET}
    private = analyze_h2(nodes, edges, start_nodes=graph["start_nodes"])
    return graph, private


class H1PublicTests(unittest.TestCase):
    def test_counts_and_null_replicates_survive_without_identifiers_or_text(self):
        raw = h1_fixture()
        saved = deepcopy(raw)
        public = sanitize_h1(raw)
        encoded = public_json_bytes(public).decode()
        self.assertEqual(raw, saved)
        self.assertNotIn(SECRET, encoded)
        self.assertNotIn(HASH_ID, encoded)
        self.assertNotIn("receipt_ids", encoded)
        self.assertNotIn("interpretation", encoded)
        for fmt, data in raw["formats"].items():
            for cell, value in data["analyses"].items():
                for rank, result in value["ranks"].items():
                    expected = {key: val for key, val in result.items() if key != "receipt_ids"}
                    self.assertEqual(public["formats"][fmt]["analyses"][cell]["ranks"][rank], expected)

    def test_extras_at_every_private_h1_nesting_are_dropped(self):
        raw = h1_fixture()
        inject_extras(raw)
        encoded = public_json_bytes(sanitize_h1(raw)).decode()
        self.assertNotIn("unexpected_private_payload", encoded)
        self.assertNotIn(SECRET, encoded)
        self.assertNotIn(HASH_ID, encoded)

    def test_empty_status_and_descriptive_criterion_are_retained(self):
        raw = analyze_h1([], replicates=4, criterion_enabled=False)
        public = sanitize_h1(raw)
        rank = public["formats"]["markdown"]["analyses"]["all_lists_unknown_zero"]["ranks"]["rank1"]
        self.assertEqual(rank["status"], "NOT_EVALUABLE")
        self.assertIsNone(rank["upper_tail_score"])
        self.assertFalse(public["criterion_enabled"])
        public_json_bytes(public)

    def test_private_text_cannot_hide_in_allowed_scalar_or_enum_fields(self):
        for mutation in ("count", "status", "scope", "fraction", "null_counts"):
            with self.subTest(mutation=mutation):
                raw = h1_fixture()
                fmt = raw["formats"]["markdown"]
                rank = fmt["analyses"]["all_lists_unknown_zero"]["ranks"]["rank1"]
                if mutation == "count": rank["denominator"] = SECRET
                elif mutation == "status": rank["status"] = SECRET
                elif mutation == "scope": fmt["inference_scope"] = SECRET
                elif mutation == "fraction": rank["analytic_expectation_fraction"]["numerator"] = SECRET
                else: rank["null_success_counts"][0] = SECRET
                with self.assertRaises(ExportError) as caught: sanitize_h1(raw)
                self.assertNotIn(SECRET, str(caught.exception))

    def test_invalid_counts_and_nonfinite_numbers_refuse(self):
        for val in (float("nan"), float("inf"), SECRET):
            raw = h1_fixture()
            raw["formats"]["markdown"]["analyses"]["all_lists_unknown_zero"]["ranks"]["rank1"]["observed_share"] = val
            with self.assertRaises(ExportError): sanitize_h1(raw)
        raw = h1_fixture()
        raw["formats"]["markdown"]["analyses"]["all_lists_unknown_zero"]["ranks"]["rank1"]["null_success_counts"] = [0]
        with self.assertRaises(ExportError): sanitize_h1(raw)


class H2PublicTests(unittest.TestCase):
    def test_branch_cycle_overlap_and_indegree_aggregates_preserved(self):
        graph, private = h2_fixture()
        public = sanitize_h2(private["relations"]["B"], graph=graph)
        data = public["relations"]["B"]
        self.assertEqual(data["node_count"], 7)
        self.assertEqual(data["start_count"], 3)
        self.assertEqual(data["unique_edge_count"], 5)
        self.assertEqual(data["edge_occurrence_count"], 6)
        self.assertEqual(data["sorted_in_degree"], [0, 0, 0, 1, 1, 1, 2])
        self.assertEqual(data["depth_distributions"]["shortest"], [{"distance": 0, "start_count": 1}, {"distance": 1, "start_count": 2}])
        self.assertEqual(data["depth_distributions"]["shortest"], data["depth_distributions"]["longest"])
        self.assertEqual(data["terminal_component_counts_by_class"], {"TERMINAL_CYCLIC": 1, "OBSERVED_ROOT": 2, "MIXED_RESOLUTION": 1})
        reach = data["terminal_reachability_count_distribution_by_class"]
        self.assertEqual(sum(row["reachable_from_start_count"] * row["terminal_count"] for rows in reach.values() for row in rows), 4)
        counts = data["node_metadata_counts"]
        self.assertEqual(counts["mixed_resolution_node_count"], 1)
        self.assertEqual(counts["resolution_state_node_counts"], {"RESOLVED": 7, "MISSING": 1})
        self.assertEqual(counts["mixed_role_state_node_count"], 1)
        for role, raw in private["relations"]["B"]["top5_by_role"].items():
            self.assertEqual(data["top5_by_role"][role], {key: value for key, value in raw.items() if key not in ("top5_nodes", "tie_break")})
        encoded = public_json_bytes(public).decode()
        for forbidden in (SECRET, HASH_ID, "scc:", "per_start", "top5_nodes", "observed_versions"):
            self.assertNotIn(forbidden, encoded)

    def test_private_h2_nesting_and_scc_identifiers_do_not_leak(self):
        graph, private = h2_fixture()
        summary = private["relations"]["B"]
        summary["private"] = {"nested": SECRET}
        for start in summary["per_start"].values():
            start.update(scc_id=SECRET, reachable_terminal_sccs=[HASH_ID], private={"path": SECRET})
        for terminal in summary["terminal_components"]:
            terminal.update(scc_id=SECRET, nodes=[HASH_ID], outgoing_sccs=[SECRET], private=SECRET)
        for group in summary["top5_by_role"].values():
            group.update(tie_break=SECRET, private={"nested": SECRET})
            for node in group["top5_nodes"]: node["path"] = SECRET
        summary["sccs"] = [{"private": SECRET, "hashed": HASH_ID}]
        encoded = public_json_bytes(sanitize_h2(summary, graph=graph)).decode()
        self.assertNotIn(SECRET, encoded)
        self.assertNotIn(HASH_ID, encoded)

    def test_enum_keys_are_not_a_free_text_export_channel(self):
        for location in ("role", "terminal", "graph_state", "graph_role_state"):
            graph, private = h2_fixture()
            summary = private["relations"]["B"]
            if location == "role": summary["top5_by_role"][SECRET] = next(iter(summary["top5_by_role"].values()))
            elif location == "terminal": summary["terminal_component_counts_by_class"][SECRET] = 1
            elif location == "graph_state": next(iter(graph["nodes"].values()))["resolution_states"] = [SECRET]
            else: next(iter(graph["nodes"].values()))["role_states"] = [SECRET]
            with self.subTest(location=location), self.assertRaises(ExportError) as caught:
                sanitize_h2(summary, graph=graph)
            self.assertNotIn(SECRET, str(caught.exception))

    def test_full_and_pipeline_input_forms_and_metadata_boundaries(self):
        graph, private = h2_fixture()
        public = sanitize_h2(private)
        self.assertEqual(set(public["relations"]), {"B", "P"})
        self.assertIsNone(public["relations"]["B"]["node_metadata_counts"])
        with self.assertRaises(ExportError): sanitize_h2(private, graph=graph)
        wrapper = {"schema": "lodestone-rests-on-pipeline-h2/v1", "relation": "B", "projection": "logical",
                   "summary": private["relations"]["B"], "unsupported_reference_count": 4, "unsupported_field_count": 2,
                   "graph_sha256": HASH_ID, "path": SECRET}
        wrapped = sanitize_h2(wrapper, graph=graph)
        self.assertEqual(wrapped["unsupported_reference_count"], 4)
        self.assertEqual(wrapped["unsupported_field_count"], 2)
        self.assertNotIn(HASH_ID, public_json_bytes(wrapped).decode())
        altered = deepcopy(graph)
        altered["nodes"]["other-private-node"] = altered["nodes"].pop(next(iter(altered["nodes"])))
        with self.assertRaises(ExportError): sanitize_h2(wrapper, graph=altered)
        altered = deepcopy(graph)
        altered["projection"] = "versioned"
        with self.assertRaises(ExportError): sanitize_h2(wrapper, graph=altered)

    def test_empty_graph_and_missing_metadata_are_explicit(self):
        private = analyze_h2({}, [], start_nodes=[])
        result = sanitize_h2(private)
        self.assertEqual(result["relations"]["B"]["depth_distributions"], {"shortest": [], "longest": []})
        public_json_bytes(result)
        graph, private = h2_fixture()
        first = next(iter(graph["nodes"].values()))
        del first["resolution_states"]
        del first["role_states"]
        data = sanitize_h2(private["relations"]["B"], graph=graph)["relations"]["B"]["node_metadata_counts"]
        self.assertEqual(data["nodes_missing_resolution_states"], 1)
        self.assertEqual(data["nodes_missing_role_states"], 1)

    def test_optional_p_target_policy_is_an_allowlisted_enum(self):
        _, private = h2_fixture()
        wrapper = {"schema": "lodestone-rests-on-pipeline-h2/v1", "relation": "P", "projection": "versioned",
                   "summary": private["relations"]["P"], "unsupported_reference_count": 0, "unsupported_field_count": 0}
        self.assertIsNone(sanitize_h2(wrapper)["p_target_policy"])
        for policy in ("context", "frozen-citation"):
            wrapper["p_target_policy"] = policy
            self.assertEqual(sanitize_h2(wrapper)["p_target_policy"], policy)
            public_json_bytes(sanitize_h2(wrapper))
        wrapper["p_target_policy"] = SECRET
        with self.assertRaises(ExportError): sanitize_h2(wrapper)

    def test_inconsistent_aggregates_refuse(self):
        _, private = h2_fixture()
        private["relations"]["B"]["unique_edge_count"] += 1
        with self.assertRaises(ExportError): sanitize_h2(private)


class PublicSerializerTests(unittest.TestCase):
    def test_private_schemas_cannot_be_serialized(self):
        with self.assertRaises(ExportError): public_json_bytes(h1_fixture())
        with self.assertRaises(ExportError): public_json_bytes(h2_fixture()[1])

    def test_unknown_fields_rejected_at_every_public_object_depth(self):
        graph, raw_h2 = h2_fixture()
        fixtures = [sanitize_h1(h1_fixture()), sanitize_h2(raw_h2["relations"]["B"], graph=graph)]
        def paths(value, prefix=()):
            if isinstance(value, dict):
                yield prefix
                for key, child in value.items(): yield from paths(child, prefix + (key,))
            elif isinstance(value, list):
                for i, child in enumerate(value): yield from paths(child, prefix + (i,))
        for public in fixtures:
            for path in paths(public):
                changed = deepcopy(public)
                target = changed
                for key in path: target = target[key]
                target["private_injected"] = SECRET
                with self.subTest(path=path), self.assertRaises(ExportError): public_json_bytes(changed)

    def test_deterministic_json_roundtrip_and_no_alias_to_private_input(self):
        raw = h1_fixture()
        public = sanitize_h1(raw)
        first = public_json_bytes(public)
        self.assertEqual(first, public_json_bytes(json.loads(first)))
        raw["formats"]["markdown"]["analyses"]["all_lists_unknown_zero"]["ranks"]["rank1"]["null_success_counts"][0] = 999
        self.assertEqual(first, public_json_bytes(public))


if __name__ == "__main__":
    unittest.main()

"""Regression for the population labels of otherwise unchanged distributions."""
import unittest

from graph_metrics import analyze
from run_study import distribution, summarize_run


class DistributionLabelsTests(unittest.TestCase):
    def test_hop_summary_names_starting_population_and_keeps_observed_values(self):
        run = analyze(["a", "b"], {"a": ["b"], "b": []})
        hops = summarize_run(run)["hops_to_cycle_entry_or_terminal"]
        self.assertEqual(hops, {
            "n": 2, "min": 0, "median": 0.5, "max": 1, "mean": 0.5,
            "description": "Descriptive across the fixed starting-node population; not a population interval",
        })

    def test_replicate_distribution_keeps_seed_population_label(self):
        self.assertEqual(distribution([0, 1, 2])["description"],
                         "Descriptive across fixed seeds; not a population interval")


if __name__ == "__main__":
    unittest.main()

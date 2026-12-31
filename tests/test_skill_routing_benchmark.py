import gc
import sys
import warnings
import unittest
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from skill_routing_benchmark import (
    SCENARIOS, benchmark_cold_cli, benchmark_full_hook, benchmark_root_isolation,
    benchmark_ecosystem_sectors,
    evaluate_matrix, run_benchmark, run_paired_benchmark, summarize,
)
from skill_router import route_task


class SkillRoutingBenchmarkTests(unittest.TestCase):
    def test_percentiles_require_twenty_samples(self):
        summary = summarize([3, 1, 2])
        self.assertEqual(summary["p50"], 2)
        self.assertIsNone(summary["p95"])

    def test_percentile_interpolates_twenty_samples(self):
        summary = summarize(list(range(1, 21)))
        self.assertEqual(summary["p95"], 19.05)
        self.assertIsNone(summary["p99"])

    def test_p99_requires_one_hundred_samples(self):
        self.assertEqual(summarize(list(range(1, 101)))["p99"], 99.01)

    def test_benchmark_reports_separate_stages_and_discloses_scope(self):
        result = run_benchmark(samples=2, warmups=0)
        self.assertEqual(set(result["scenarios"]), set(SCENARIOS))
        self.assertIn("Graphify subprocess", result["scope"])
        self.assertEqual(result["native_token_usage"], "UNMEASURED")
        self.assertEqual(result["scenarios"]["root_cause"]["route_ms"]["count"], 2)

    def test_sample_bounds_reject_boolean_and_zero(self):
        with self.assertRaises(ValueError):
            run_benchmark(samples=True)
        with self.assertRaises(ValueError):
            run_benchmark(samples=0)

    def test_paired_benchmark_keeps_raw_pairs_and_reports_bootstrap_interval(self):
        from unittest.mock import patch

        with patch("skill_routing_benchmark.SCENARIOS", {"small": "Explain the project architecture."}):
            result = run_paired_benchmark(samples=20, warmups=0, bootstrap_iterations=100)

        scenario = result["scenarios"]["small"]
        self.assertEqual(result["parameters"]["paired_samples_per_scenario"], 20)
        self.assertEqual(len(scenario["paired_samples"]["baseline_route_ms"]), 20)
        self.assertEqual(scenario["route_ms"]["baseline"]["count"], 20)
        self.assertIsNotNone(scenario["route_ms"]["paired_p95_change_ci95_percent"])
        self.assertEqual(result["native_token_usage"], "UNMEASURED")

    def test_paired_benchmark_explicitly_cleans_baseline_module_tempdirs(self):
        from unittest.mock import patch

        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always", ResourceWarning)
            with patch("skill_routing_benchmark.SCENARIOS", {"small": "Explain the project architecture."}):
                run_paired_benchmark(samples=20, warmups=0, bootstrap_iterations=100)
            gc.collect()

        leaked_tempdirs = [warning for warning in captured
                           if issubclass(warning.category, ResourceWarning)
                           and "TemporaryDirectory" in str(warning.message)]
        self.assertEqual(leaked_tempdirs, [])

    def test_real_skill_inventory_matrix_reports_unavailable_and_no_route_cases(self):
        result = evaluate_matrix([
            {"id": "linux", "skill": "aec-linux-diagnostics", "kind": "positive",
             "prompt": "Check Linux systemd service failure."},
            {"id": "none", "skill": "aec-implementation", "kind": "no_route",
             "prompt": "Tell me a sleepy cat joke."},
            {"id": "missing", "skill": "reverse-engineer-anything", "kind": "unavailable",
             "prompt": "Use reverse-engineer-anything for this task."},
        ])
        # Client and third-party skill inventories vary by host. Verify the
        # names shipped by AEC, rather than pinning the host-specific total.
        inventory = route_task(ROOT, "Read the installed skill inventory for routing evaluation.", include_catalog=True)
        catalog_names = {item.get("name") for item in inventory.get("skill_catalog", [])}
        shipped_skill_names = {path.parent.name for path in (ROOT / "skills").glob("*/SKILL.md") if path.is_file()}
        self.assertTrue(shipped_skill_names.issubset(catalog_names), sorted(shipped_skill_names - catalog_names))
        shipped_skill_count = len(shipped_skill_names)
        self.assertGreaterEqual(result["catalog_skill_count"], shipped_skill_count)
        self.assertEqual(result["positive_recall"], 1.0)
        self.assertEqual(result["no_route_ask_client_rate"], 1.0)
        self.assertEqual(result["unavailable_ask_client_rate"], 1.0)

    def test_matrix_checks_explicit_forbidden_skill_routes(self):
        case = {
            "id": "frontend-policy",
            "skill": "design-taste-frontend",
            "kind": "negative",
            "forbidden_skills": ["aec-uiux-browser", "design-taste-frontend"],
            "prompt": "Keep visual-design skills available for future frontend requests.",
        }
        result = evaluate_matrix([case])
        self.assertEqual(result["forbidden_skill_checks"], 2)
        self.assertEqual(result["forbidden_skill_false_activations"], 0)
        self.assertEqual(result["guarded_case_false_activation_rate"], 0.0)

        from unittest.mock import patch
        with patch("skill_routing_benchmark.recommend_skills", return_value={
            "recommendations": [{"name": "aec-uiux-browser"}],
        }):
            failing = evaluate_matrix([case])
        self.assertEqual(failing["guarded_case_failures"], 1)
        self.assertEqual(
            failing["forbidden_activation_details"],
            [{"case_id": "frontend-policy", "skill": "aec-uiux-browser"}],
        )

    def test_holdout_corpus_enforces_no_ui_route_for_frontend_policy(self):
        fixture = json.loads((ROOT / "tests/fixtures/skill_routing/cases.json").read_text(encoding="utf-8"))
        case = next(item for item in fixture["cases"] if item["id"] == "holdout-frontend-policy")
        result = evaluate_matrix([case])
        self.assertEqual(result["guarded_case_total"], 1)
        self.assertEqual(result["guarded_case_failures"], 0)

    def test_matrix_reports_per_family_and_exact_primary_expectations(self):
        cases = [{
            "id": "linux-boundary", "skill": "aec-linux-diagnostics", "kind": "positive",
            "family": "linux_host", "expected_primary": "aec-linux-diagnostics",
            "prompt": "Diagnose why the Linux NTFS mount is read-only and writes fail.",
        }, {
            "id": "sandbox-boundary", "skill": "aec-desktop-bridge", "kind": "positive",
            "family": "workspace_bridge", "expected_primary": "aec-desktop-bridge",
            "prompt": "Probe the workspace.write bridge; the sandbox is read-only.",
        }]
        result = evaluate_matrix(cases)
        self.assertEqual(result["expected_primary_checks"], 2)
        self.assertEqual(result["expected_primary_failures"], 0)
        self.assertEqual(result["per_family"]["linux_host"]["positive_recall"], 1.0)
        self.assertEqual(result["per_family"]["workspace_bridge"]["positive_recall"], 1.0)

    def test_extended_benchmarks_measure_cold_cli_hook_and_root_isolation(self):
        cold = benchmark_cold_cli(samples=1)
        hook = benchmark_full_hook(samples=1)
        roots = benchmark_root_isolation(samples_per_root=1)
        self.assertEqual(set(cold), set(SCENARIOS))
        self.assertEqual(set(hook), set(SCENARIOS))
        self.assertEqual(roots["1"]["cross_root_leakage_count"], 0)
        self.assertEqual(roots["64"]["cross_root_leakage_count"], 0)
        self.assertEqual(roots["64"]["unique_selected_skill_count"], 64)

    def test_synthetic_ecosystem_sectors_reconcile_without_external_actions(self):
        result = benchmark_ecosystem_sectors(samples=1)
        self.assertEqual(result["task_store_two_client_contention"]["lost_update_count"], 0)
        self.assertEqual(
            result["graph_parent_membership_reconciliation"]["64"]["unregistered_roots_scanned"], 0,
        )
        self.assertEqual(
            result["skill_lifecycle_metadata_mutations"]["stale_catalog_observations"], 0,
        )
        self.assertEqual(result["capability_negotiation"]["provider_api_calls"], 0)

    def test_frozen_corpus_covers_every_registered_rule_and_independent_holdout(self):
        fixture = json.loads((ROOT / "tests/fixtures/skill_routing/cases.json").read_text(encoding="utf-8"))
        cases = fixture["cases"]
        self.assertEqual(len({case["skill"] for case in cases if case["split"] == "registered-rule-compatibility"}), 40)
        self.assertGreaterEqual(sum(case["split"] == "holdout" for case in cases), 10)


if __name__ == "__main__":
    unittest.main()

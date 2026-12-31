import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from graphify_scale_benchmark import (  # noqa: E402
    _scenario_summary,
    create_synthetic_fixture,
    summarize_samples,
    verify_registry_isolation,
)


class GraphifyScaleBenchmarkTests(unittest.TestCase):
    def test_three_or_more_samples_get_p50_but_not_unsupported_p95(self):
        summary = summarize_samples([3.0, 1.0, 2.0])

        self.assertEqual(summary["sample_count"], 3)
        self.assertEqual(summary["min_seconds"], 1.0)
        self.assertEqual(summary["p50_seconds"], 2.0)
        self.assertEqual(summary["max_seconds"], 3.0)
        self.assertIsNone(summary["p95_seconds"])
        self.assertEqual(summary["p95_min_samples"], 20)

    def test_twenty_samples_get_interpolated_p95(self):
        summary = summarize_samples([float(value) for value in range(1, 21)])

        self.assertEqual(summary["sample_count"], 20)
        self.assertEqual(summary["p50_seconds"], 10.5)
        self.assertEqual(summary["p95_seconds"], 19.05)

    def test_scenario_summary_records_each_query_status_and_retry_count(self):
        summary = _scenario_summary([
            {"elapsed_seconds": 0.4, "status": "READY", "grounded_status": "READY", "query_retry_count": 0},
            {"elapsed_seconds": 0.5, "status": "READY", "grounded_status": "READY", "query_retry_count": 1},
            {"elapsed_seconds": 0.3, "status": "READY", "grounded_status": "READY", "query_retry_count": 0},
        ])

        self.assertEqual(summary["sample_statuses"], ["READY", "READY", "READY"])
        self.assertEqual(summary["query_retry_counts"], [0, 1, 0])
        self.assertEqual(summary["grounded_ready_sample_count"], 3)

    def test_synthetic_fixture_keeps_external_graph_store_outside_every_source_root(self):
        with tempfile.TemporaryDirectory(prefix="aec-scale-fixture-test-") as temp:
            workspace = Path(temp)
            fixture = create_synthetic_fixture(
                workspace / "projects", root_count=4, large_shard_files=3, padding_bytes=64,
            )

            roots = fixture["roots"]
            self.assertEqual(len(roots), 4)
            self.assertEqual(fixture["large_root"], roots[0])
            self.assertEqual(len(list((roots[0] / "src").glob("*.py"))), 3)
            self.assertEqual(len(list((roots[1] / "src").glob("*.py"))), 1)
            self.assertFalse(any((root / "graphify-out").exists() for root in roots))
            self.assertTrue(all((root / "src").is_dir() for root in roots))

    def test_registry_isolation_rejects_any_root_not_in_the_synthetic_fixture(self):
        expected = [Path("/tmp/fixture-one").resolve()]
        fixture_registry = {
            "roots": [
                {"root_path": str(expected[0])},
                {"root_path": str(Path("/tmp/unrelated-project").resolve())},
            ],
        }

        with self.assertRaisesRegex(ValueError, "unrelated registered roots"):
            verify_registry_isolation(expected, fixture_registry)


if __name__ == "__main__":
    unittest.main()

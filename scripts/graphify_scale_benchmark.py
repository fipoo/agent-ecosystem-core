#!/usr/bin/env python3
"""Measure AEC Graphify behavior on isolated synthetic project roots."""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    import resource
except ImportError:  # pragma: no cover - unavailable on Windows
    resource = None

from graphify_registry import (  # noqa: E402
    load_registry,
    project_id_for_root,
    query_parent_first,
    register_root,
    storage_usage,
    sync_registered_graphs,
)


DEFAULT_ROOT_COUNTS = (1, 4, 16, 64)
MIN_P50_SAMPLES = 3
MIN_P95_SAMPLES = 20
MAX_ROOT_COUNT = 64
MAX_PADDING_BYTES = 1024 * 1024
SCALE_QUERY = "How does the synthetic project expose its selected Graphify scale entry?"
SCALE_SEED = "src/fixture_0000.py::scale_entry()"


class BenchmarkError(RuntimeError):
    """The benchmark fixture or measured Graphify operation failed validation."""


def _positive_int(value: Any, name: str, *, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise ValueError(f"{name} must be between 1 and {maximum}")
    return value


def _nonnegative_int(value: Any, name: str, *, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= maximum:
        raise ValueError(f"{name} must be between 0 and {maximum}")
    return value


def _percentile(values: Sequence[float], quantile: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    fraction = position - lower
    value = ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction
    return round(value, 6)


def summarize_samples(values: Sequence[float]) -> dict[str, Any]:
    """Report percentiles only after the sample count can support them."""
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise ValueError("samples must be a sequence of non-negative finite numbers")
    samples = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("samples must be a sequence of non-negative finite numbers")
        normalized = float(value)
        if not math.isfinite(normalized) or normalized < 0:
            raise ValueError("samples must be a sequence of non-negative finite numbers")
        samples.append(normalized)
    if not samples:
        raise ValueError("samples cannot be empty")

    return {
        "sample_count": len(samples),
        "min_seconds": round(min(samples), 6),
        "p50_seconds": _percentile(samples, 0.50) if len(samples) >= MIN_P50_SAMPLES else None,
        "p95_seconds": _percentile(samples, 0.95) if len(samples) >= MIN_P95_SAMPLES else None,
        "max_seconds": round(max(samples), 6),
        "p50_min_samples": MIN_P50_SAMPLES,
        "p95_min_samples": MIN_P95_SAMPLES,
    }


def _fixture_source(root_index: int, file_index: int, padding_bytes: int, revision: int) -> str:
    function_name = "scale_entry" if root_index == 0 and file_index == 0 else f"fixture_{root_index:03d}_{file_index:04d}"
    padding = "#" + ("x" * padding_bytes) if padding_bytes else "# synthetic fixture\n"
    return (
        f"# synthetic AEC Graphify scale fixture root={root_index} file={file_index}\n"
        f"def {function_name}():\n"
        f"    return {revision}\n"
        f"{padding}\n"
    )


def create_synthetic_fixture(
    projects_root: str | Path,
    *,
    root_count: int,
    large_shard_files: int,
    padding_bytes: int,
) -> dict[str, Any]:
    """Create explicit source-only roots; Graphify storage is managed separately."""
    root_count = _positive_int(root_count, "root_count", maximum=MAX_ROOT_COUNT)
    large_shard_files = _positive_int(large_shard_files, "large_shard_files", maximum=10_000)
    padding_bytes = _nonnegative_int(padding_bytes, "padding_bytes", maximum=MAX_PADDING_BYTES)
    projects = Path(projects_root).expanduser().resolve(strict=False)
    projects.mkdir(parents=True, exist_ok=True)
    roots: list[Path] = []
    source_files_by_root: dict[str, int] = {}
    for root_index in range(root_count):
        root = projects / f"synthetic-root-{root_index:03d}"
        source_dir = root / "src"
        source_dir.mkdir(parents=True, exist_ok=True)
        file_count = large_shard_files if root_index == 0 else 1
        for file_index in range(file_count):
            source_path = source_dir / f"fixture_{file_index:04d}.py"
            source_path.write_text(
                _fixture_source(root_index, file_index, padding_bytes, 0),
                encoding="utf-8",
            )
        roots.append(root)
        source_files_by_root[str(root)] = file_count
    return {
        "roots": roots,
        "large_root": roots[0],
        "source_files_by_root": source_files_by_root,
        "source_file_count": sum(source_files_by_root.values()),
        "padding_bytes_per_source": padding_bytes,
    }


def verify_registry_isolation(expected_roots: Sequence[str | Path], registry: Mapping[str, Any]) -> dict[str, Any]:
    """Require the isolated registry to contain exactly the supplied synthetic roots."""
    expected = {str(Path(root).expanduser().resolve(strict=False)) for root in expected_roots}
    rows = registry.get("roots")
    if not isinstance(rows, list):
        raise ValueError("registry roots must be a list")
    actual = set()
    for row in rows:
        raw = row.get("root_path") if isinstance(row, Mapping) else None
        if not isinstance(raw, str) or not raw:
            raise ValueError("registry contains a root without a valid path")
        actual.add(str(Path(raw).expanduser().resolve(strict=False)))
    if len(actual) != len(rows):
        raise ValueError("registry contains duplicate synthetic roots")
    unrelated = actual - expected
    missing = expected - actual
    if unrelated:
        raise ValueError(f"unrelated registered roots found: {len(unrelated)}")
    if missing:
        raise ValueError(f"synthetic roots missing from registry: {len(missing)}")
    return {"registered_root_count": len(actual), "unrelated_root_count": 0}


def _peak_rss_bytes() -> int | None:
    if resource is None:
        return None
    try:
        own = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        children = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    except (AttributeError, OSError, ValueError):
        return None
    scale = 1024 if sys.platform.startswith("linux") else 1
    return max(int(own), int(children)) * scale


def _rss_metric_scope() -> str:
    if resource is None:
        return "unavailable on this platform"
    return "maximum RSS of the isolated benchmark worker or any Graphify child process"


def _worker(payload: Mapping[str, Any]) -> dict[str, Any]:
    operation = payload.get("operation")
    graph_root = Path(str(payload["graph_root"])).expanduser().resolve(strict=False)
    registry_path = Path(str(payload["registry_path"])).expanduser().resolve(strict=False)
    graphify = str(payload["graphify_executable"])
    roots = [Path(value).expanduser().resolve(strict=True) for value in payload["roots"]]
    if not roots:
        raise BenchmarkError("worker received no synthetic roots")
    if any(root == graph_root or graph_root.is_relative_to(root) for root in roots):
        raise BenchmarkError("external Graphify storage must stay outside every source root")

    before = load_registry(registry_path, graph_root=graph_root)
    membership = verify_registry_isolation(roots, before)
    started = time.perf_counter()
    root_outcomes: list[dict[str, Any]] = []
    query_status = None
    query_grounded_status = None
    query_retry_count = 0

    if operation == "sync":
        result = sync_registered_graphs(
            graphify_executable=graphify,
            registry_path=registry_path,
            graph_root=graph_root,
            total_budget_seconds=60 * 60,
        )
        if result.get("status") not in {"CURRENT", "UPDATED"}:
            raise BenchmarkError(f"synthetic full sync did not finish current: {result.get('status')}")
        root_outcomes = [
            {
                "root": Path(str(row.get("root", ""))).name,
                "status": row.get("status"),
                "code_refresh": row.get("code_refresh"),
                "source_files": row.get("source_files"),
            }
            for row in result.get("roots", [])
        ]
        if len(root_outcomes) != len(roots) or any(
            row.get("status") not in {"CURRENT", "UPDATED"} for row in root_outcomes
        ):
            raise BenchmarkError("full sync did not retain a current result for every synthetic root")
        if result.get("parent_index", {}).get("status") != "CURRENT":
            raise BenchmarkError("synthetic full sync did not leave the membership parent current")
    elif operation == "query":
        selected = Path(str(payload["selected_root"])).expanduser().resolve(strict=True)
        if selected not in roots:
            raise BenchmarkError("selected query root is not in the synthetic registry")
        result = query_parent_first(
            selected,
            SCALE_QUERY,
            depth=1,
            budget=None,
            seeds=(SCALE_SEED,),
            max_shards=1,
            graphify_executable=graphify,
            registry_path=registry_path,
            graph_root=graph_root,
        )
        if result.get("status") != "READY" or result.get("grounded_status") != "READY":
            raise BenchmarkError(f"selected-root query did not return grounded READY: {result.get('status')}")
        if result.get("siblings"):
            raise BenchmarkError("selected-root query included an unrelated sibling shard")
        query_status = result.get("status")
        query_grounded_status = result.get("grounded_status")
        recovery = result.get("recovery")
        if isinstance(recovery, Mapping):
            attempts = recovery.get("attempts", [])
            if isinstance(attempts, list):
                query_retry_count = sum(
                    len(item.get("attempts", [])) if isinstance(item, Mapping) else 0
                    for item in attempts
                )
    else:
        raise BenchmarkError("worker operation must be 'sync' or 'query'")
    elapsed = time.perf_counter() - started

    after = load_registry(registry_path, graph_root=graph_root)
    membership = verify_registry_isolation(roots, after)
    rows = {row["project_id"]: row for row in after["roots"]}
    root_zero_id = project_id_for_root(roots[0])
    large_root_state = rows.get(root_zero_id, {})
    if large_root_state.get("status") != "READY" or large_root_state.get("freshness") != "CURRENT":
        raise BenchmarkError("large synthetic root is not READY/CURRENT after the measured operation")
    if any((root / "graphify-out").exists() for root in roots):
        raise BenchmarkError("Graphify wrote output inside a synthetic source root")

    storage = storage_usage(graph_root, project_root=roots[0])
    return {
        "operation": operation,
        "status": query_status or result.get("status"),
        "grounded_status": query_grounded_status,
        "elapsed_seconds": round(elapsed, 6),
        "peak_rss_bytes": _peak_rss_bytes(),
        "peak_rss_metric_scope": _rss_metric_scope(),
        "registered_root_count": membership["registered_root_count"],
        "unrelated_root_count": membership["unrelated_root_count"],
        "query_retry_count": query_retry_count,
        "root_outcomes": root_outcomes,
        "aggregate_allocated_bytes": storage["aggregate"]["allocated_bytes"],
        "aggregate_limit_bytes": storage["aggregate"]["limit_bytes"],
        "large_root_allocated_bytes": storage["project"]["allocated_bytes"],
        "large_root_limit_bytes": storage["project"]["limit_bytes"],
        "filesystem_available_bytes": storage["filesystem"]["available_bytes"],
        "free_reserve_bytes": storage["filesystem"]["free_reserve_bytes"],
        "reserve_breached": storage["filesystem"]["reserve_breached"],
        "storage_status": storage["status"],
    }


def _run_worker(payload: Mapping[str, Any], worker_env: Mapping[str, str]) -> dict[str, Any]:
    command = [sys.executable, str(Path(__file__).resolve()), "--worker-json", json.dumps(payload)]
    try:
        completed = subprocess.run(
            command,
            cwd=Path(__file__).resolve().parents[1],
            env=dict(worker_env),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60 * 60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise BenchmarkError(f"isolated benchmark worker failed: {exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()[-1200:]
        raise BenchmarkError(f"isolated {payload.get('operation')} failed: {detail}")
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise BenchmarkError("isolated worker did not return valid JSON") from exc
    if not isinstance(result, dict):
        raise BenchmarkError("isolated worker returned an invalid result")
    return result


def _operation_payload(
    operation: str,
    *,
    roots: Sequence[Path],
    graph_root: Path,
    registry_path: Path,
    graphify: str,
) -> dict[str, Any]:
    return {
        "operation": operation,
        "roots": [str(root) for root in roots],
        "graph_root": str(graph_root),
        "registry_path": str(registry_path),
        "graphify_executable": graphify,
    }


def _scenario_summary(samples: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    summary = {
        "timing": summarize_samples([float(row["elapsed_seconds"]) for row in samples]),
        "sample_statuses": [row.get("status") for row in samples],
        "peak_rss_bytes_max": max(
            (row["peak_rss_bytes"] for row in samples if isinstance(row.get("peak_rss_bytes"), int)),
            default=None,
        ),
        "aggregate_allocated_bytes_after_last_sample": samples[-1].get("aggregate_allocated_bytes"),
        "large_root_allocated_bytes_after_last_sample": samples[-1].get("large_root_allocated_bytes"),
        "storage_status_after_last_sample": samples[-1].get("storage_status"),
        "root_outcomes_after_last_sample": samples[-1].get("root_outcomes", []),
    }
    if any("query_retry_count" in row for row in samples):
        summary["query_retry_counts"] = [row.get("query_retry_count") for row in samples]
        summary["grounded_ready_sample_count"] = sum(
            row.get("status") == "READY" and row.get("grounded_status") == "READY"
            for row in samples
        )
    return summary


def _graphify_version(graphify: str) -> str:
    try:
        result = subprocess.run(
            [graphify, "--version"], capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise BenchmarkError(f"cannot inspect Graphify CLI version: {exc}") from exc
    if result.returncode != 0:
        raise BenchmarkError("Graphify CLI version check failed")
    return result.stdout.strip() or result.stderr.strip()


def _memory_capacity_bytes() -> int | None:
    try:
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
    except (AttributeError, OSError, TypeError, ValueError):
        return None


def run_benchmark(args: argparse.Namespace) -> dict[str, Any]:
    counts = list(args.root_counts)
    if not counts or counts != sorted(set(counts)):
        raise BenchmarkError("root counts must be unique positive values in ascending order")
    if counts[0] < 1 or counts[-1] > MAX_ROOT_COUNT:
        raise BenchmarkError(f"root counts must stay between 1 and {MAX_ROOT_COUNT}")
    _positive_int(args.samples, "samples", maximum=100)
    _positive_int(args.large_files, "large_files", maximum=10_000)
    _nonnegative_int(args.padding_bytes, "padding_bytes", maximum=MAX_PADDING_BYTES)

    graphify = args.graphify or shutil.which("graphify")
    if not graphify:
        raise BenchmarkError("Graphify CLI is required; the benchmark does not install it")
    graphify = str(Path(graphify).expanduser().resolve(strict=True))
    version = _graphify_version(graphify)

    with tempfile.TemporaryDirectory(prefix="aec-graphify-scale-") as temp:
        workspace = Path(temp).resolve()
        projects_root = workspace / "synthetic-projects"
        graph_root = workspace / "external-graph-store"
        registry_path = graph_root / "registry.json"
        isolated_home = workspace / "worker-home"
        for directory in (projects_root, graph_root, isolated_home):
            directory.mkdir(parents=True, exist_ok=True)
        fixture = create_synthetic_fixture(
            projects_root,
            root_count=max(counts),
            large_shard_files=args.large_files,
            padding_bytes=args.padding_bytes,
        )
        roots: list[Path] = fixture["roots"]
        worker_env = dict(os.environ)
        worker_env.update({
            "HOME": str(isolated_home),
            "XDG_CACHE_HOME": str(isolated_home / ".cache"),
            "XDG_DATA_HOME": str(isolated_home / ".local" / "share"),
        })

        scenarios = []
        previous_count = 0
        for root_count in counts:
            newly_registered = roots[previous_count:root_count]
            for index, root in enumerate(newly_registered, start=previous_count):
                register_root(
                    root,
                    label=f"synthetic-root-{index:03d}",
                    registry_path=registry_path,
                    graph_root=graph_root,
                )
            selected_roots = roots[:root_count]
            sync_payload = _operation_payload(
                "sync", roots=selected_roots, graph_root=graph_root,
                registry_path=registry_path, graphify=graphify,
            )
            initial_sync = _run_worker(sync_payload, worker_env)

            query_payload = _operation_payload(
                "query", roots=selected_roots, graph_root=graph_root,
                registry_path=registry_path, graphify=graphify,
            )
            query_payload["selected_root"] = str(selected_roots[0])
            query_runs = [_run_worker(query_payload, worker_env) for _ in range(args.samples)]

            unchanged_runs = [_run_worker(sync_payload, worker_env) for _ in range(args.samples)]
            changed_runs = []
            for revision in range(1, args.samples + 1):
                changed_source = selected_roots[0] / "src" / "fixture_0000.py"
                changed_source.write_text(
                    _fixture_source(0, 0, args.padding_bytes, revision), encoding="utf-8",
                )
                changed_runs.append(_run_worker(sync_payload, worker_env))

            if any((root / "graphify-out").exists() for root in selected_roots):
                raise BenchmarkError("Graphify output appeared inside a synthetic source root")
            registry = load_registry(registry_path, graph_root=graph_root)
            membership = verify_registry_isolation(selected_roots, registry)
            large_source_bytes = sum(
                path.stat().st_size for path in (selected_roots[0] / "src").glob("*.py")
            )
            final_storage = storage_usage(graph_root, project_root=selected_roots[0])
            scenarios.append({
                "registered_roots": root_count,
                "new_roots_in_initial_sync": len(newly_registered),
                "large_shard": {
                    "source_files": fixture["source_files_by_root"][str(selected_roots[0])],
                    "source_bytes": large_source_bytes,
                    "graph_allocated_bytes": final_storage["project"]["allocated_bytes"],
                },
                "initial_full_sync": {
                    "elapsed_seconds": initial_sync["elapsed_seconds"],
                    "peak_rss_bytes": initial_sync["peak_rss_bytes"],
                    "status": initial_sync["status"],
                    "root_outcomes": initial_sync["root_outcomes"],
                },
                "selected_root_query": _scenario_summary(query_runs),
                "unchanged_full_sync": _scenario_summary(unchanged_runs),
                "one_file_changed_full_sync": _scenario_summary(changed_runs),
                "registry_isolation": membership,
                "aggregate_storage": {
                    "allocated_bytes": final_storage["aggregate"]["allocated_bytes"],
                    "limit_bytes": final_storage["aggregate"]["limit_bytes"],
                    "available_bytes": final_storage["filesystem"]["available_bytes"],
                    "free_reserve_bytes": final_storage["filesystem"]["free_reserve_bytes"],
                    "reserve_breached": final_storage["filesystem"]["reserve_breached"],
                    "status": final_storage["status"],
                },
            })
            previous_count = root_count

    memory_bytes = _memory_capacity_bytes()
    safe_counts = [
        row["registered_roots"] for row in scenarios
        if row["aggregate_storage"]["status"] == "OK"
        and not row["aggregate_storage"]["reserve_breached"]
        and all(
            sample.get("storage_status_after_last_sample") == "OK"
            for sample in (row["selected_root_query"], row["unchanged_full_sync"], row["one_file_changed_full_sync"])
        )
    ]
    return {
        "status": "READY",
        "schema_version": 1,
        "graphify_version": version,
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "physical_memory_bytes": memory_bytes,
        },
        "fixture": {
            "root_counts": counts,
            "large_shard_files": args.large_files,
            "padding_bytes_per_source": args.padding_bytes,
            "samples_per_query_and_sync_scenario": args.samples,
            "p50_min_samples": MIN_P50_SAMPLES,
            "p95_min_samples": MIN_P95_SAMPLES,
            "storage_scope": "temporary external Graphify store containing only the listed synthetic roots",
            "rss_metric_scope": _rss_metric_scope(),
        },
        "observed_synthetic_envelope": {
            "largest_root_count_with_all_storage_checks_ok": max(safe_counts, default=None),
            "largest_root_count_tested": max(counts),
            "boundary": "largest successful synthetic fixture exercised on this host; not a universal or production-project limit",
        },
        "command": (
            "python3 scripts/graphify_scale_benchmark.py --root-counts "
            + " ".join(str(value) for value in counts)
            + f" --samples {args.samples} --large-files {args.large_files} --padding-bytes {args.padding_bytes}"
        ),
        "scenarios": scenarios,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root-counts", nargs="+", type=int, default=list(DEFAULT_ROOT_COUNTS))
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--large-files", type=int, default=128)
    parser.add_argument("--padding-bytes", type=int, default=4096)
    parser.add_argument("--graphify", help="Graphify executable path; defaults to PATH")
    parser.add_argument("--worker-json", help=argparse.SUPPRESS)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.worker_json is not None:
            payload = json.loads(args.worker_json)
            if not isinstance(payload, Mapping):
                raise BenchmarkError("worker payload must be a JSON object")
            print(json.dumps(_worker(payload), sort_keys=True, separators=(",", ":")))
            return 0
        result = run_benchmark(args)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (BenchmarkError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Graphify scale benchmark failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

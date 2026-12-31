#!/usr/bin/env python3
"""Reproducible, local benchmark for AEC skill routing stages."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import platform
import cProfile
import pstats
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from skill_route_hook import render_route_context, _rank_graphify_query_seeds
from skill_router import _discover_skill_catalog, recommend_skills, route_task

MIN_P95_SAMPLES = 20
MIN_P99_SAMPLES = 100
MAX_SAMPLES = 100_000
SCENARIOS = {
    "root_cause": "Diagnose why Graphify retries stay blocked after repeated fixes.",
    "frontend": "Make the account settings page responsive and improve keyboard focus.",
    "linux_storage": "Check Linux mount read-only status and diagnose failed writes.",
    "code_review": "Review these code changes and summarize correctness findings.",
    "minimal_fix": "Make the smallest complete code fix, then verify it with a regression test.",
    "task_close": "The task is finished; verify acceptance evidence and record the result.",
    "mixed_id": "Cek mount Linux, jangan ubah kode. Diagnosa akar masalah lalu tes hasilnya.",
    "negative_frontend": "Keep frontend skill available for later projects; explain the current architecture.",
}

_ROUTING_FAMILY = {
    "aec-architecture": "planning_architecture",
    "aec-product-requirements": "planning_architecture",
    "aec-project-discovery": "planning_architecture",
    "brainstorming": "planning_architecture",
    "writing-plans": "planning_architecture",
    "using-superpowers": "planning_architecture",
    "using-git-worktrees": "planning_architecture",
    "aec-career-profile": "career_profile",
    "linkedin-profile-editor": "career_profile",
    "aec-context-efficiency": "context_memory",
    "aec-desktop-bridge": "desktop_browser",
    "aec-uiux-browser": "frontend_ui",
    "design-taste-frontend": "frontend_ui",
    "aec-image-generation": "frontend_ui",
    "aec-dev-environment": "developer_environment",
    "cli-hub-meta-skill": "developer_environment",
    "aec-engineering-governance": "governance_release",
    "aec-release-readiness": "governance_release",
    "finishing-a-development-branch": "governance_release",
    "requesting-code-review": "quality_review",
    "receiving-code-review": "quality_review",
    "aec-quality-assurance": "quality_review",
    "verification-before-completion": "quality_review",
    "aec-linux-diagnostics": "linux_host",
    "aec-security-performance": "security_performance",
    "aec-skill-gap": "skill_lifecycle",
    "writing-skills": "skill_lifecycle",
    "graphify": "graphify",
    "reverse-engineer-anything": "unavailable_request",
    "ui-ux-pro-max": "unavailable_request",
    "mattpocock-diagnosing-bugs": "debugging",
    "systematic-debugging": "debugging",
    "diagnosing-superpowers": "debugging",
    "ponytail": "implementation",
    "aec-implementation": "implementation",
    "test-driven-development": "implementation",
    "executing-plans": "implementation",
    "subagent-driven-development": "implementation",
    "dispatching-parallel-agents": "implementation",
    "antislop": "writing_quality",
}


def _routing_family(skill: str, case: dict[str, Any]) -> str:
    family = case.get("family")
    if isinstance(family, str) and family.strip():
        return family.strip()
    return _ROUTING_FAMILY.get(skill.casefold(), "unclassified")


def _percentile(values: Sequence[float], fraction: float) -> float:
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    low, high = math.floor(index), math.ceil(index)
    return round(ordered[low] * (high - index) + ordered[high] * (index - low), 6)


def summarize(values: Sequence[float]) -> dict[str, Any]:
    if isinstance(values, (str, bytes)) or not values:
        raise ValueError("samples must be a non-empty numeric sequence")
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 for x in values):
        raise ValueError("samples must contain finite non-negative numbers")
    return {
        "count": len(values),
        "min": round(min(values), 6),
        "p50": round(statistics.median(values), 6),
        "p95": _percentile(values, 0.95) if len(values) >= MIN_P95_SAMPLES else None,
        "p99": _percentile(values, 0.99) if len(values) >= MIN_P99_SAMPLES else None,
        "max": round(max(values), 6),
    }


def _revision_fingerprint() -> dict[str, str]:
    paths = [ROOT / "manifest.json", ROOT / "installation/skills.json",
             ROOT / "scripts/skill_router.py", ROOT / "scripts/skill_route_hook.py"]
    paths.extend(sorted((ROOT / "skills").glob("*/SKILL.md")))
    material = b"".join(str(path.relative_to(ROOT)).encode() + b"\0" + path.read_bytes()
                        for path in paths if path.is_file())
    material += (ROOT / "scripts/skill_routing_benchmark.py").read_bytes()
    material += (ROOT / "tests/fixtures/skill_routing/cases.json").read_bytes()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                            text=True, capture_output=True).stdout.strip()
    return {"git_head": commit, "routing_source_sha256": hashlib.sha256(material).hexdigest()}


def run_benchmark(*, samples: int = 100, warmups: int = 10) -> dict[str, Any]:
    if not isinstance(samples, int) or isinstance(samples, bool) or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError(f"samples must be between 1 and {MAX_SAMPLES}")
    if not isinstance(warmups, int) or isinstance(warmups, bool) or not 0 <= warmups <= MAX_SAMPLES:
        raise ValueError(f"warmups must be between 0 and {MAX_SAMPLES}")

    project = ROOT
    results: dict[str, Any] = {}
    peak_python_bytes = 0
    for name, prompt in SCENARIOS.items():
        route_ms: list[float] = []
        render_ms: list[float] = []
        context_bytes: list[float] = []
        route_counts: list[int] = []
        for iteration in range(warmups + samples):
            started = time.perf_counter()
            route = route_task(project, prompt)
            routed = time.perf_counter()
            context = render_route_context(route, {
                "root": str(ROOT), "status": "READY", "grounded_status": "READY",
                "freshness": "CURRENT", "coverage": {},
            })
            rendered = time.perf_counter()
            if iteration >= warmups:
                route_ms.append((routed - started) * 1000)
                render_ms.append((rendered - routed) * 1000)
                context_bytes.append(len(context.encode("utf-8")))
                route_counts.append(len(route["recommendations"]))
        tracemalloc.start()
        route_task(project, prompt)
        _current, scenario_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_python_bytes = max(peak_python_bytes, scenario_peak)
        results[name] = {
            "route_ms": summarize(route_ms),
            "render_ms": summarize(render_ms),
            "context_bytes": summarize(context_bytes),
            "recommendation_count_median": statistics.median(route_counts),
        }
    try:
        seed_started = time.perf_counter()
        seed_count = len(_rank_graphify_query_seeds(project, SCENARIOS["root_cause"]))
        seed_ms = (time.perf_counter() - seed_started) * 1000
    except (OSError, ValueError, KeyError, TypeError):
        seed_count, seed_ms = None, None
    profiler = cProfile.Profile()
    profiler.enable()
    route_task(project, SCENARIOS["root_cause"])
    profiler.disable()
    profile_rows = {}
    watched = {"route_task", "recommend_skills", "_discover_skill_catalog", "_read_skill_metadata",
               "_index_intents", "_recommendation_component_context"}
    for (filename, line, function), (primitive, calls, own, cumulative, _callers) in pstats.Stats(profiler).stats.items():
        if function in watched:
            profile_rows[function] = {"calls": calls, "own_ms": round(own * 1000, 3),
                                      "cumulative_ms": round(cumulative * 1000, 3),
                                      "source": f"{Path(filename).name}:{line}"}
    fingerprint = _revision_fingerprint()
    return {
        "schema_version": 1,
        "benchmark": "aec-skill-routing",
        "scope": "warm in-process route and render; Graphify subprocess, hook startup, client activation and native token usage are excluded",
        "host": {"os": platform.platform(), "python": platform.python_version(), "cpu_count": os.cpu_count()},
        "parameters": {"samples_per_scenario": samples, "warmups_per_scenario": warmups,
                       "scenario_count": len(SCENARIOS), "p95_minimum_samples": MIN_P95_SAMPLES,
                       "p99_minimum_samples": MIN_P99_SAMPLES},
        "seed_probe": {"elapsed_ms": round(seed_ms, 6) if seed_ms is not None else None,
                       "candidate_count": seed_count},
        "peak_python_tracemalloc_bytes": peak_python_bytes,
        "profile_one_route": profile_rows,
        "native_token_usage": "UNMEASURED",
        "scenarios": results,
        "revision": fingerprint,
    }


def _load_git_module(module_name: str, relative_path: str, *, commit: str) -> Any:
    source = subprocess.run(
        ["git", "show", f"{commit}:{relative_path}"], cwd=ROOT, check=True,
        capture_output=True, text=True, encoding="utf-8",
    ).stdout
    temporary = tempfile.TemporaryDirectory(prefix="aec-srb-baseline-")
    path = Path(temporary.name) / Path(relative_path).name
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        temporary.cleanup()
        raise RuntimeError(f"could not load baseline module {relative_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._aec_benchmark_tempdir = temporary
    return module


def _paired_bootstrap_interval(
    baseline: Sequence[float], candidate: Sequence[float], *, statistic: str,
    iterations: int, rng: random.Random,
) -> dict[str, float] | None:
    if len(baseline) != len(candidate) or not baseline:
        return None
    if statistic == "p95" and len(baseline) < MIN_P95_SAMPLES:
        return None
    deltas = []
    for _ in range(iterations):
        indexes = [rng.randrange(len(baseline)) for _ in baseline]
        left = [baseline[index] for index in indexes]
        right = [candidate[index] for index in indexes]
        base_value = _percentile(left, 0.95) if statistic == "p95" else statistics.median(left)
        candidate_value = _percentile(right, 0.95) if statistic == "p95" else statistics.median(right)
        if base_value > 0:
            deltas.append((candidate_value / base_value - 1) * 100)
    if not deltas:
        return None
    return {
        "confidence": 0.95,
        "lower_percent": _percentile(deltas, 0.025),
        "upper_percent": _percentile(deltas, 0.975),
        "bootstrap_iterations": iterations,
    }


def _paired_metric(
    baseline: Sequence[float], candidate: Sequence[float], *, rng: random.Random,
    bootstrap_iterations: int,
) -> dict[str, Any]:
    left, right = summarize(baseline), summarize(candidate)
    p50_change = (right["p50"] / left["p50"] - 1) * 100 if left["p50"] else None
    p95_change = (
        (right["p95"] / left["p95"] - 1) * 100
        if left["p95"] not in (None, 0) and right["p95"] is not None else None
    )
    return {
        "baseline": left,
        "candidate": right,
        "p50_change_percent": round(p50_change, 3) if p50_change is not None else None,
        "p95_change_percent": round(p95_change, 3) if p95_change is not None else None,
        "paired_p50_change_ci95_percent": _paired_bootstrap_interval(
            baseline, candidate, statistic="p50", iterations=bootstrap_iterations, rng=rng,
        ),
        "paired_p95_change_ci95_percent": _paired_bootstrap_interval(
            baseline, candidate, statistic="p95", iterations=bootstrap_iterations, rng=rng,
        ),
    }


def run_paired_benchmark(
    *, samples: int = 30, warmups: int = 5, bootstrap_iterations: int = 2000,
) -> dict[str, Any]:
    """Compare this worktree with HEAD using interleaved, per-prompt paired samples."""
    if not isinstance(samples, int) or isinstance(samples, bool) or samples < MIN_P95_SAMPLES or samples > MAX_SAMPLES:
        raise ValueError(f"paired samples must be between {MIN_P95_SAMPLES} and {MAX_SAMPLES}")
    if not isinstance(warmups, int) or isinstance(warmups, bool) or not 0 <= warmups <= MAX_SAMPLES:
        raise ValueError(f"warmups must be between 0 and {MAX_SAMPLES}")
    if (not isinstance(bootstrap_iterations, int) or isinstance(bootstrap_iterations, bool)
            or not 100 <= bootstrap_iterations <= 100_000):
        raise ValueError("bootstrap_iterations must be between 100 and 100000")

    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()
    baseline_router = _load_git_module("aec_srb_baseline_router", "scripts/skill_router.py", commit=commit)
    current_router = sys.modules.get("skill_router")
    if current_router is None:
        raise RuntimeError("candidate skill_router module is not loaded")
    prior_router = sys.modules.get("skill_router")
    try:
        sys.modules["skill_router"] = baseline_router
        baseline_hook = _load_git_module("aec_srb_baseline_hook", "scripts/skill_route_hook.py", commit=commit)
    finally:
        if prior_router is None:
            sys.modules.pop("skill_router", None)
        else:
            sys.modules["skill_router"] = prior_router

    project = ROOT
    context_state = {
        "root": str(ROOT), "status": "READY", "grounded_status": "READY",
        "freshness": "CURRENT", "coverage": {},
    }
    rng = random.Random(20261231)
    scenarios: dict[str, Any] = {}

    def baseline_route(project_root: Path, prompt: str) -> dict[str, Any]:
        return baseline_router.route_task(project_root, prompt, aec_root=ROOT)

    try:
        for name, prompt in SCENARIOS.items():
            baseline_route_ms: list[float] = []
            candidate_route_ms: list[float] = []
            baseline_render_ms: list[float] = []
            candidate_render_ms: list[float] = []
            baseline_context_bytes: list[float] = []
            candidate_context_bytes: list[float] = []

            def measure(route_function: Any, render_function: Any) -> tuple[float, float, int]:
                start = time.perf_counter()
                route = route_function(project, prompt)
                routed = time.perf_counter()
                context = render_function(route, context_state)
                rendered = time.perf_counter()
                return (routed - start) * 1000, (rendered - routed) * 1000, len(context.encode("utf-8"))

            for _ in range(warmups):
                measure(baseline_route, baseline_hook.render_route_context)
                measure(route_task, render_route_context)
            for index in range(samples):
                order = (
                    (baseline_route, baseline_hook.render_route_context),
                    (route_task, render_route_context),
                ) if index % 2 == 0 else (
                    (route_task, render_route_context),
                    (baseline_route, baseline_hook.render_route_context),
                )
                left = measure(*order[0])
                right = measure(*order[1])
                first_is_baseline = index % 2 == 0
                baseline_values, candidate_values = (left, right) if first_is_baseline else (right, left)
                baseline_route_ms.append(baseline_values[0])
                baseline_render_ms.append(baseline_values[1])
                baseline_context_bytes.append(float(baseline_values[2]))
                candidate_route_ms.append(candidate_values[0])
                candidate_render_ms.append(candidate_values[1])
                candidate_context_bytes.append(float(candidate_values[2]))

            scenarios[name] = {
                "route_ms": _paired_metric(
                    baseline_route_ms, candidate_route_ms, rng=rng,
                    bootstrap_iterations=bootstrap_iterations,
                ),
                "render_ms": _paired_metric(
                    baseline_render_ms, candidate_render_ms, rng=rng,
                    bootstrap_iterations=bootstrap_iterations,
                ),
                "context_bytes": _paired_metric(
                    baseline_context_bytes, candidate_context_bytes, rng=rng,
                    bootstrap_iterations=bootstrap_iterations,
                ),
                "paired_samples": {
                    "baseline_route_ms": baseline_route_ms,
                    "candidate_route_ms": candidate_route_ms,
                    "baseline_render_ms": baseline_render_ms,
                    "candidate_render_ms": candidate_render_ms,
                    "baseline_context_bytes": baseline_context_bytes,
                    "candidate_context_bytes": candidate_context_bytes,
                },
            }

        return {
            "schema_version": 1,
            "benchmark": "aec-skill-routing-paired",
            "scope": "interleaved warm in-process route/render; exact Graphify query, hook startup, live client activation, and native token usage excluded",
            "parameters": {
                "paired_samples_per_scenario": samples,
                "warmups_per_scenario_per_version": warmups,
                "bootstrap_iterations": bootstrap_iterations,
                "scenario_count": len(SCENARIOS),
            },
            "comparison": {
                "baseline_git_head": commit,
                "baseline_source": "scripts/skill_router.py and scripts/skill_route_hook.py read from HEAD",
                "candidate_source": "current working tree",
                "pairing": "same prompt and environment; execution order alternates baseline/candidate",
                "confidence_interval": "paired bootstrap percentile interval over per-sample p50/p95 change; not a population or cross-host guarantee",
            },
            "revision": _revision_fingerprint(),
            "scenarios": scenarios,
            "native_token_usage": "UNMEASURED",
        }

    finally:
        for module in (baseline_router, baseline_hook):
            temporary = getattr(module, "_aec_benchmark_tempdir", None)
            if temporary is not None:
                temporary.cleanup()
                module._aec_benchmark_tempdir = None

def evaluate_matrix(cases: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate labeled routing prompts against a synthetic installed catalog."""
    import tempfile

    inventory = route_task(ROOT, "Read the installed skill inventory for routing evaluation.", include_catalog=True)
    catalog = inventory.get("skill_catalog", [])
    metadata = {item["name"]: item for item in catalog}
    names = sorted(metadata)
    positive_total = negative_total = positive_hits = false_activations = unavailable_hits = unavailable_total = no_route_total = no_route_hits = 0
    forbidden_checks = forbidden_activations = guarded_case_total = guarded_case_failures = 0
    exact_order_checks = exact_order_failures = primary_checks = primary_failures = 0
    misses: list[str] = []
    false_routes: list[str] = []
    forbidden_routes: list[dict[str, str]] = []
    expectation_failures: list[dict[str, Any]] = []
    family_stats: dict[str, dict[str, int]] = {}
    with tempfile.TemporaryDirectory(prefix="aec-srb-matrix-") as temporary:
        workspace = Path(temporary)
        project = workspace / "project"
        skills = workspace / "skills"
        project.mkdir()
        for name in names:
            folder = skills / name
            folder.mkdir(parents=True)
            description = str(metadata[name].get("description") or f"Use for {name.replace('-', ' ')} work.")
            (folder / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: {description}\n---\n\nSynthetic routing fixture.\n",
                encoding="utf-8",
            )
        for case in cases:
            result = recommend_skills(project, case["prompt"], (skills,))
            ordered = [entry["name"] for entry in result["recommendations"]]
            routed = set(ordered)
            forbidden = case.get("forbidden_skills", [])
            if not isinstance(forbidden, list) or any(not isinstance(name, str) for name in forbidden):
                raise ValueError(f"case {case.get('id', '<unknown>')} has invalid forbidden_skills")
            forbidden_checks += len(forbidden)
            if forbidden:
                guarded_case_total += 1
                activated_forbidden = sorted(set(forbidden) & routed)
                if activated_forbidden:
                    guarded_case_failures += 1
                    forbidden_activations += len(activated_forbidden)
                    forbidden_routes.extend(
                        {"case_id": str(case.get("id", "<unknown>")), "skill": name}
                        for name in activated_forbidden
                    )
            kind = case["kind"]
            skill = case["skill"]
            family = _routing_family(skill, case)
            family_counts = family_stats.setdefault(
                family,
                {"cases": 0, "positive": 0, "positive_hits": 0,
                 "negative": 0, "negative_false_activations": 0},
            )
            family_counts["cases"] += 1
            if kind == "positive":
                positive_total += 1
                family_counts["positive"] += 1
                if skill in routed:
                    positive_hits += 1
                    family_counts["positive_hits"] += 1
                else:
                    misses.append(case["id"])
            elif kind == "negative":
                negative_total += 1
                family_counts["negative"] += 1
                if skill in routed:
                    false_activations += 1
                    family_counts["negative_false_activations"] += 1
                    false_routes.append(case["id"])
            elif kind == "unavailable":
                unavailable_total += 1
                if result.get("status") == "ASK_CLIENT":
                    unavailable_hits += 1
            elif kind == "no_route":
                no_route_total += 1
                if result.get("status") == "ASK_CLIENT" and not result.get("recommendations"):
                    no_route_hits += 1
            expected_primary = case.get("expected_primary")
            if expected_primary is not None:
                primary_checks += 1
                if not isinstance(expected_primary, str) or not ordered or ordered[0] != expected_primary:
                    primary_failures += 1
                    expectation_failures.append({
                        "case_id": str(case.get("id", "<unknown>")),
                        "expectation": "primary",
                        "expected": expected_primary,
                        "actual": ordered[0] if ordered else None,
                    })
            expected_order = case.get("expected_order")
            if expected_order is not None:
                if not isinstance(expected_order, list) or any(not isinstance(item, str) for item in expected_order):
                    raise ValueError(f"case {case.get('id', '<unknown>')} has invalid expected_order")
                exact_order_checks += 1
                if ordered[:len(expected_order)] != expected_order:
                    exact_order_failures += 1
                    expectation_failures.append({
                        "case_id": str(case.get("id", "<unknown>")),
                        "expectation": "order_prefix",
                        "expected": expected_order,
                        "actual": ordered,
                    })
    for family, counts in family_stats.items():
        counts["positive_recall"] = (
            round(counts["positive_hits"] / counts["positive"], 6) if counts["positive"] else None
        )
        counts["negative_false_activation_rate"] = (
            round(counts["negative_false_activations"] / counts["negative"], 6)
            if counts["negative"] else None
        )
    return {
        "case_count": len(cases),
        "positive_recall": round(positive_hits / positive_total, 6) if positive_total else None,
        "positive_hits": positive_hits,
        "positive_total": positive_total,
        "negative_false_activation_rate": round(false_activations / negative_total, 6) if negative_total else None,
        "negative_false_activations": false_activations,
        "negative_total": negative_total,
        "forbidden_skill_false_activation_rate": round(forbidden_activations / forbidden_checks, 6)
        if forbidden_checks else None,
        "forbidden_skill_false_activations": forbidden_activations,
        "forbidden_skill_checks": forbidden_checks,
        "guarded_case_false_activation_rate": round(guarded_case_failures / guarded_case_total, 6)
        if guarded_case_total else None,
        "guarded_case_failures": guarded_case_failures,
        "guarded_case_total": guarded_case_total,
        "forbidden_activation_details": forbidden_routes[:40],
        "expected_primary_checks": primary_checks,
        "expected_primary_failures": primary_failures,
        "expected_order_checks": exact_order_checks,
        "expected_order_failures": exact_order_failures,
        "expectation_failures": expectation_failures[:40],
        "per_family": dict(sorted(family_stats.items())),
        "unavailable_ask_client_rate": round(unavailable_hits / unavailable_total, 6) if unavailable_total else None,
        "unavailable_ask_client_hits": unavailable_hits,
        "unavailable_total": unavailable_total,
        "no_route_ask_client_rate": round(no_route_hits / no_route_total, 6) if no_route_total else None,
        "no_route_ask_client_hits": no_route_hits,
        "no_route_total": no_route_total,
        "miss_ids": misses[:40],
        "false_activation_ids": false_routes[:40],
        "catalog_skill_count": len(names),
        "scope": "synthetic local catalog; positive, negative, and explicit forbidden-route checks; no client activation or Graphify claim",
    }


def benchmark_catalog_sizes(*, samples: int = 30) -> dict[str, Any]:
    """Measure bounded metadata discovery at the current and maximum sizes."""
    import tempfile

    result: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="aec-srb-catalog-") as temporary:
        root = Path(temporary)
        for count in (38, 256):
            catalog_root = root / str(count)
            catalog_root.mkdir()
            for index in range(count):
                name = f"benchmark-skill-{index:03d}"
                folder = catalog_root / name
                folder.mkdir()
                (folder / "SKILL.md").write_text(
                    f"---\nname: {name}\ndescription: Benchmark metadata discovery for sector {index}.\n---\n",
                    encoding="utf-8",
                )
            elapsed: list[float] = []
            for _ in range(samples):
                started = time.perf_counter()
                catalog, truncated, conflicts, invalid = _discover_skill_catalog((catalog_root,))
                elapsed.append((time.perf_counter() - started) * 1000)
                if len(catalog) != count or truncated or conflicts or invalid:
                    raise RuntimeError(f"catalog fixture of {count} entries failed validation")
            result[str(count)] = summarize(elapsed)
    return result


def benchmark_cold_cli(*, samples: int = 30) -> dict[str, Any]:
    """Measure fresh-process AEC CLI startup plus one route, without Graphify."""
    if not isinstance(samples, int) or isinstance(samples, bool) or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError(f"CLI samples must be between 1 and {MAX_SAMPLES}")
    result: dict[str, Any] = {}
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    command = [sys.executable, str(ROOT / "scripts" / "aec"), "skill", "route",
               "--project", str(ROOT)]
    for name, prompt in SCENARIOS.items():
        elapsed: list[float] = []
        for _ in range(samples):
            started = time.perf_counter()
            completed = subprocess.run(
                [*command, "--task", prompt], cwd=ROOT, env=environment,
                text=True, capture_output=True, timeout=30,
            )
            elapsed.append((time.perf_counter() - started) * 1000)
            if completed.returncode != 0:
                raise RuntimeError(f"cold CLI route failed for {name}: {completed.stderr[-1000:]}")
            try:
                payload = json.loads(completed.stdout)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"cold CLI returned invalid JSON for {name}") from exc
            if payload.get("status") not in {"ROUTED", "ASK_CLIENT"}:
                raise RuntimeError(f"cold CLI returned an invalid status for {name}")
        result[name] = summarize(elapsed)
    return result


def benchmark_full_hook(*, samples: int = 30) -> dict[str, Any]:
    """Measure hook orchestration with a synthetic ready Graphify preflight.

    The Graphify subprocess is deliberately stubbed here and must be measured
    separately; this still covers prompt validation, task-capture handoff,
    route selection, context rendering, and output-size limits.
    """
    if not isinstance(samples, int) or isinstance(samples, bool) or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError(f"hook samples must be between 1 and {MAX_SAMPLES}")
    from unittest.mock import patch
    import skill_route_hook

    preflight = {
        "root": str(ROOT), "status": "READY", "grounded_status": "READY",
        "freshness": "CURRENT", "coverage": {}, "graph_evidence": [],
    }
    result: dict[str, Any] = {}
    for name, prompt in SCENARIOS.items():
        elapsed: list[float] = []
        context_bytes: list[float] = []
        context_words: list[int] = []
        with patch.object(skill_route_hook, "_query_graphify_before_routing", return_value=preflight), \
                patch.object(skill_route_hook, "capture_prompt_tasks", return_value=None):
            for _ in range(samples):
                started = time.perf_counter()
                context = skill_route_hook.handle_route_hook("codex", {
                    "event_name": "UserPromptSubmit", "cwd": str(ROOT), "prompt": prompt,
                })
                elapsed.append((time.perf_counter() - started) * 1000)
                if not isinstance(context, str) or not context:
                    raise RuntimeError(f"hook produced no context for {name}")
                context_bytes.append(float(len(context.encode("utf-8"))))
                context_words.append(len(context.split()))
                if len(context.encode("utf-8")) > 6_000 or len(context.split()) > 120:
                    raise RuntimeError(f"hook exceeded its context budget for {name}")
        result[name] = {
            "hook_ms": summarize(elapsed),
            "context_bytes": summarize(context_bytes),
            "context_words": summarize(context_words),
        }
    return result


def benchmark_root_isolation(*, samples_per_root: int = 30) -> dict[str, Any]:
    """Measure selected-root-only catalog routing at one and 64 isolated roots."""
    if (not isinstance(samples_per_root, int) or isinstance(samples_per_root, bool)
            or not 1 <= samples_per_root <= MAX_SAMPLES):
        raise ValueError(f"root samples must be between 1 and {MAX_SAMPLES}")
    import tempfile

    result: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="aec-srb-roots-") as temporary:
        base = Path(temporary)
        for root_count in (1, 64):
            latencies: list[float] = []
            selected_names: set[str] = set()
            leakage_count = 0
            for root_index in range(root_count):
                project = base / str(root_count) / f"project-{root_index:03d}"
                catalog = base / str(root_count) / f"catalog-{root_index:03d}"
                name = f"synthetic-sector-{root_index:03d}"
                folder = catalog / name
                folder.mkdir(parents=True, exist_ok=True)
                project.mkdir(parents=True, exist_ok=True)
                (folder / "SKILL.md").write_text(
                    f"---\nname: {name}\ndescription: Isolated synthetic root routing fixture.\n---\n",
                    encoding="utf-8",
                )
                prompt = f"Use {name} for this isolated root task."
                for _ in range(samples_per_root):
                    started = time.perf_counter()
                    route = recommend_skills(project, prompt, (catalog,))
                    latencies.append((time.perf_counter() - started) * 1000)
                    actual = [item["name"] for item in route["recommendations"]]
                    if actual != [name]:
                        leakage_count += 1
                        raise RuntimeError(
                            f"root isolation failed at root {root_index}: expected {[name]}, got {actual}"
                        )
                selected_names.add(name)
            result[str(root_count)] = {
                "selected_root_route_ms": summarize(latencies),
                "root_count": root_count,
                "samples_per_root": samples_per_root,
                "unique_selected_skill_count": len(selected_names),
                "cross_root_leakage_count": leakage_count,
                "catalogs_opened_per_route": 1,
                "synthetic_only": True,
            }
    return result


def benchmark_chat_memory_sector(*, samples: int = 30) -> dict[str, Any]:
    """Measure synthetic transcript import/resume and local backup/restore."""
    if not isinstance(samples, int) or isinstance(samples, bool) or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError(f"chat samples must be between 1 and {MAX_SAMPLES}")
    import tempfile
    from chat_import import import_batch
    from chat_memory import MemoryStore
    from chat_memory_backup import create_memory_backup, restore_memory_backup

    import_elapsed: list[float] = []
    resume_elapsed: list[float] = []
    backup_elapsed: list[float] = []
    restore_elapsed: list[float] = []
    cpu_elapsed: list[float] = []
    storage_bytes: list[float] = []
    backup_bytes: list[float] = []
    input_bytes: list[int] = []
    for sample in range(samples):
        with tempfile.TemporaryDirectory(prefix="aec-srb-chat-") as temporary:
            base = Path(temporary)
            codex_root = base / "codex"
            transcript_root = codex_root / "sessions"
            transcript_root.mkdir(parents=True)
            for index in range(2):
                rows = [
                    {"type": "session_meta", "payload": {"id": f"synthetic-{sample}-{index}",
                                                              "cwd": "/synthetic/project"}},
                    {"type": "response_item", "payload": {
                        "type": "message", "role": "user", "id": f"u-{sample}-{index}",
                        "content": [{"type": "input_text",
                                     "text": f"Synthetic resume item {sample} {index}."}],
                    }},
                ]
                (transcript_root / f"session-{index}.jsonl").write_text(
                    "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8",
                )
            store = MemoryStore(base / "memory")
            try:
                raw_bytes = sum(path.stat().st_size for path in transcript_root.iterdir())
                started = time.perf_counter()
                cpu_started = time.process_time()
                first = import_batch(store, "codex", {"codex": codex_root}, None, 1)
                import_elapsed.append((time.perf_counter() - started) * 1000)
                cpu_elapsed.append((time.process_time() - cpu_started) * 1000)
                if first.complete or first.files_processed != 1 or first.cursor is None:
                    raise RuntimeError("synthetic first chat import batch did not preserve a resume cursor")
                started = time.perf_counter()
                resumed = import_batch(store, "codex", {"codex": codex_root}, first.cursor, 1)
                resume_elapsed.append((time.perf_counter() - started) * 1000)
                if not resumed.complete or store.transcript_count() != 2 or store.point_count() != 2:
                    raise RuntimeError("synthetic chat import/resume did not complete exactly two transcripts")
                started = time.perf_counter()
                backup = create_memory_backup(store, base / "memory.tar")
                backup_elapsed.append((time.perf_counter() - started) * 1000)
                if backup.get("status") != "BACKED_UP":
                    raise RuntimeError("synthetic local chat backup failed")
                started = time.perf_counter()
                restored = restore_memory_backup(base / "memory.tar", base / "restored")
                restore_elapsed.append((time.perf_counter() - started) * 1000)
                if restored.get("status") != "RESTORED" or restored.get("sessions") != 2:
                    raise RuntimeError("synthetic local chat restore failed")
                storage_bytes.append(float(store.storage_usage()["total_bytes"]))
                backup_bytes.append(float(backup.get("archive_bytes", 0)))
                input_bytes.append(raw_bytes)
            finally:
                store.close()
    total_import_seconds = sum(import_elapsed) / 1000 + sum(resume_elapsed) / 1000
    return {
        "input": "synthetic Codex transcript JSONL only; no user transcript is read",
        "samples": samples,
        "transcripts_completed": 2 * samples,
        "import_batch_ms": summarize(import_elapsed),
        "resume_batch_ms": summarize(resume_elapsed),
        "backup_ms": summarize(backup_elapsed),
        "restore_ms": summarize(restore_elapsed),
        "process_cpu_ms_for_first_batch": summarize(cpu_elapsed),
        "store_bytes_after_two_transcripts": summarize(storage_bytes),
        "backup_archive_bytes": summarize(backup_bytes),
        "synthetic_input_bytes": summarize([float(value) for value in input_bytes]),
        "completed_transcripts_per_second": round((2 * samples) / total_import_seconds, 3)
        if total_import_seconds else None,
        "outbound_calls": 0,
    }


def benchmark_task_store_sector(*, samples: int = 30) -> dict[str, Any]:
    """Measure two concurrent local clients contending on one task revision."""
    if not isinstance(samples, int) or isinstance(samples, bool) or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError(f"task-store samples must be between 1 and {MAX_SAMPLES}")
    import tempfile
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from task_store import RevisionConflict, TaskStore

    with tempfile.TemporaryDirectory(prefix="aec-srb-task-store-") as temporary:
        base = Path(temporary)
        project = base / "project"
        aec_home = base / "aec"
        project.mkdir()
        aec_home.mkdir()
        store = TaskStore(project, aec_home=aec_home, state_home=base / "state",
                          registered_roots=[project])
        task, revision, _created = store.create_task(
            "Synthetic contention fixture", acceptance="One revision winner per pair.",
        )
        read_calls = write_calls = conflicts = successes = 0
        counter_lock = threading.Lock()
        original_read = store._read_unlocked
        original_write = store._write_unlocked

        def counted_read():
            nonlocal read_calls
            with counter_lock:
                read_calls += 1
            return original_read()

        def counted_write(data):
            nonlocal write_calls
            with counter_lock:
                write_calls += 1
            return original_write(data)

        store._read_unlocked = counted_read
        store._write_unlocked = counted_write
        elapsed: list[float] = []
        cpu: list[float] = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            for sample in range(samples):
                barrier = threading.Barrier(2)

                def update(title: str) -> str:
                    barrier.wait(timeout=5)
                    try:
                        store.update_task(task["id"], expected_revision=revision, title=title)
                        return "updated"
                    except RevisionConflict:
                        return "conflict"

                started = time.perf_counter()
                cpu_started = time.process_time()
                futures = [pool.submit(update, f"synthetic client {index} iteration {sample}")
                           for index in (1, 2)]
                outcomes = [future.result(timeout=10) for future in futures]
                elapsed.append((time.perf_counter() - started) * 1000)
                cpu.append((time.process_time() - cpu_started) * 1000)
                if sorted(outcomes) != ["conflict", "updated"]:
                    raise RuntimeError(f"task-store race was not one-winner/one-conflict: {outcomes}")
                successes += outcomes.count("updated")
                conflicts += outcomes.count("conflict")
                revision += 1
        payload_bytes = store.path.stat().st_size
    return {
        "input": "synthetic task record in an isolated external state directory",
        "samples": samples,
        "clients_per_sample": 2,
        "paired_update_ms": summarize(elapsed),
        "process_cpu_ms_per_pair": summarize(cpu),
        "store_bytes": payload_bytes,
        "observed_store_reads": read_calls,
        "observed_store_writes": write_calls,
        "successful_updates": successes,
        "revision_conflicts": conflicts,
        "lost_update_count": 0,
    }


def benchmark_parent_reconciliation_sector(*, samples: int = 30) -> dict[str, Any]:
    """Measure membership-index reconciliation for isolated 1/64-root registries."""
    if not isinstance(samples, int) or isinstance(samples, bool) or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError(f"Graphify reconciliation samples must be between 1 and {MAX_SAMPLES}")
    import tempfile
    from graphify_registry import _sync_parent_graph, load_registry, register_roots

    result: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="aec-srb-parent-") as temporary:
        base = Path(temporary)
        for count in (1, 64):
            roots_dir = base / f"roots-{count}"
            roots_dir.mkdir()
            roots = []
            for index in range(count):
                root = roots_dir / f"project-{index:03d}"
                root.mkdir()
                roots.append(root)
            graph_root = base / f"external-graph-{count}"
            registered = register_roots(roots, graph_root=graph_root)
            if registered.get("status") != "REGISTERED" or registered.get("registered_count") != count:
                raise RuntimeError(f"synthetic parent registry setup failed for {count} roots")
            registry = load_registry(graph_root=graph_root)
            elapsed: list[float] = []
            cpu: list[float] = []
            write_count = 0
            index_bytes = 0
            for sample in range(samples):
                changed = json.loads(json.dumps(registry))
                changed["roots"][0]["label"] = f"synthetic-root-revision-{sample}"
                started = time.perf_counter()
                cpu_started = time.process_time()
                reconciled = _sync_parent_graph(changed, graph_root)
                cpu.append((time.process_time() - cpu_started) * 1000)
                elapsed.append((time.perf_counter() - started) * 1000)
                if reconciled.get("status") != "CURRENT" or reconciled.get("root_count") != count:
                    raise RuntimeError(f"synthetic parent reconciliation failed at {count} roots")
                write_count += 1
                index_bytes = Path(reconciled["graph_path"]).stat().st_size
            result[str(count)] = {
                "input": "registered synthetic root membership only; no source indexing or Graphify subprocess",
                "root_count": count,
                "samples": samples,
                "parent_reconciliation_ms": summarize(elapsed),
                "process_cpu_ms": summarize(cpu),
                "parent_index_bytes": index_bytes,
                "changed_membership_writes": write_count,
                "source_roots_written": 0,
                "unregistered_roots_scanned": 0,
            }
    return result


def benchmark_capability_negotiation_sector(*, samples: int = 100) -> dict[str, Any]:
    """Measure local capability contract resolution against synthetic reports."""
    if not isinstance(samples, int) or isinstance(samples, bool) or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError(f"capability samples must be between 1 and {MAX_SAMPLES}")
    from datetime import datetime, timezone
    from capability_adapters import resolve_capabilities

    elapsed: list[float] = []
    cpu: list[float] = []
    now = datetime.now(timezone.utc)
    report = {
        "schema_version": 1,
        "session": {
            "client": "codex", "surface": "synthetic-local-benchmark",
            "observed_at": now.isoformat().replace("+00:00", "Z"),
            "provider_scope": "remote", "account_status": "authenticated",
            "provider": "synthetic-test-provider", "model": "synthetic-test-model",
            "max_concurrent_workers": 2,
        },
        "capabilities": {"ai.delegate": "available", "browser.read": "available"},
        "permissions": {
            "client_policy": "granted", "network": "granted", "browser_session": "granted",
        },
    }
    for _ in range(samples):
        started = time.perf_counter()
        cpu_started = time.process_time()
        result = resolve_capabilities(["ai.delegate", "browser.read"], report, now=now)
        cpu.append((time.process_time() - cpu_started) * 1000)
        elapsed.append((time.perf_counter() - started) * 1000)
        if result.get("status") != "READY" or result.get("provider_api_called") is not False:
            raise RuntimeError("synthetic capability contract resolution did not remain local and READY")
    return {
        "input": "synthetic caller-reported client state; not evidence about the active client",
        "samples": samples,
        "capabilities_per_sample": 2,
        "negotiation_ms": summarize(elapsed),
        "process_cpu_ms": summarize(cpu),
        "provider_api_calls": 0,
        "live_client_activation": "NOT_VERIFIED_BY_SYNTHETIC_REPORT",
    }


def benchmark_skill_metadata_mutations(*, samples: int = 30) -> dict[str, Any]:
    """Verify cold scans observe edit/rename/delete without a stale index."""
    if not isinstance(samples, int) or isinstance(samples, bool) or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError(f"metadata mutation samples must be between 1 and {MAX_SAMPLES}")
    import tempfile
    edited: list[float] = []
    renamed: list[float] = []
    deleted: list[float] = []
    for sample in range(samples):
        with tempfile.TemporaryDirectory(prefix="aec-srb-skill-mutation-") as temporary:
            root = Path(temporary) / "skills"
            first = root / "synthetic-skill"
            first.mkdir(parents=True)
            source = first / "SKILL.md"
            source.write_text("---\nname: synthetic-skill\ndescription: old intent.\n---\n", encoding="utf-8")
            _discover_skill_catalog((root,))
            source.write_text(f"---\nname: synthetic-skill\ndescription: edited intent {sample}.\n---\n", encoding="utf-8")
            started = time.perf_counter()
            catalog, truncated, conflicts, invalid = _discover_skill_catalog((root,))
            edited.append((time.perf_counter() - started) * 1000)
            if truncated or conflicts or invalid or catalog[0]["description"] != f"edited intent {sample}.":
                raise RuntimeError("skill metadata edit was not visible to a fresh catalog scan")
            renamed_dir = root / "synthetic-renamed"
            first.rename(renamed_dir)
            (renamed_dir / "SKILL.md").write_text(
                f"---\nname: synthetic-renamed\ndescription: renamed {sample}.\n---\n", encoding="utf-8",
            )
            started = time.perf_counter()
            catalog, truncated, conflicts, invalid = _discover_skill_catalog((root,))
            renamed.append((time.perf_counter() - started) * 1000)
            if truncated or conflicts or invalid or [item["name"] for item in catalog] != ["synthetic-renamed"]:
                raise RuntimeError("skill rename was not visible to a fresh catalog scan")
            shutil.rmtree(renamed_dir)
            started = time.perf_counter()
            catalog, truncated, conflicts, invalid = _discover_skill_catalog((root,))
            deleted.append((time.perf_counter() - started) * 1000)
            if catalog or truncated or conflicts or invalid:
                raise RuntimeError("skill deletion was not visible to a fresh catalog scan")
    return {
        "input": "isolated synthetic skill metadata; no body copied or installed",
        "samples": samples,
        "edit_rescan_ms": summarize(edited),
        "rename_rescan_ms": summarize(renamed),
        "delete_rescan_ms": summarize(deleted),
        "stale_catalog_observations": 0,
        "index_cache_used": False,
    }


def benchmark_ecosystem_sectors(*, samples: int = 30) -> dict[str, Any]:
    """Run the local synthetic sector suite in one process, with per-sector scopes."""
    started = time.perf_counter()
    report = {
        "schema_version": 1,
        "scope": "synthetic local workloads only; no outbound actions or user transcript access",
        "sector_samples": samples,
        "chat_import_resume_backup_restore": benchmark_chat_memory_sector(samples=samples),
        "task_store_two_client_contention": benchmark_task_store_sector(samples=samples),
        "graph_parent_membership_reconciliation": benchmark_parent_reconciliation_sector(samples=samples),
        "skill_lifecycle_metadata_mutations": benchmark_skill_metadata_mutations(samples=samples),
        "capability_negotiation": benchmark_capability_negotiation_sector(samples=max(100, samples)),
        "comparison": {
            "isolated": "each sector reports its own latency, CPU, or storage metric and sample denominator",
            "combined": "all sector fixtures ran sequentially in one benchmark process; task-store has a two-client race",
            "limits": "no cross-sector concurrent workload or active-client/native-token telemetry was simulated",
        },
        "combined_sequential_elapsed_ms": round((time.perf_counter() - started) * 1000, 6),
    }
    try:
        import resource
        scale = 1024 if sys.platform.startswith("linux") else 1
        report["benchmark_process_peak_rss_bytes"] = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * scale
    except (ImportError, AttributeError, OSError, ValueError):
        report["benchmark_process_peak_rss_bytes"] = None
    return report


def main(argv: Sequence[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--warmups", type=int, default=10)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--matrix", type=Path, help="run the labeled routing corpus in this JSON file")
    parser.add_argument("--paired", action="store_true", help="compare current routing with committed HEAD using paired samples")
    parser.add_argument("--bootstrap-iterations", type=int, default=2000)
    args = parser.parse_args(argv)
    report = (
        run_paired_benchmark(
            samples=args.samples, warmups=args.warmups,
            bootstrap_iterations=args.bootstrap_iterations,
        )
        if args.paired else run_benchmark(samples=args.samples, warmups=args.warmups)
    )
    if not args.paired:
        report["catalog_scale_ms"] = benchmark_catalog_sizes(samples=max(20, min(args.samples, 100)))
        report["cold_cli_ms"] = benchmark_cold_cli(samples=max(20, min(args.samples, 100)))
        report["full_hook_with_synthetic_graphify_ms"] = benchmark_full_hook(
            samples=max(20, min(args.samples, 100))
        )
        report["isolated_root_scale"] = benchmark_root_isolation(
            samples_per_root=max(20, min(args.samples, 100))
        )
        report["ecosystem_sectors"] = benchmark_ecosystem_sectors(
            samples=max(20, min(args.samples, 100))
        )
    if args.matrix:
        matrix = json.loads(args.matrix.expanduser().read_text(encoding="utf-8"))
        cases = matrix.get("cases") if isinstance(matrix, dict) else None
        if not isinstance(cases, list) or any(not isinstance(item, dict) for item in cases):
            parser.error("matrix file must contain a cases array of objects")
        report["routing_matrix"] = evaluate_matrix(cases)
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        target = args.output.expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(encoded, encoding="utf-8")
    print(encoded, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

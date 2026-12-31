# AEC skill-routing and context-efficiency benchmark plan

- **Date:** 2026-12-31
- **State:** Implemented and benchmarked locally on `testing-ai`; candidate remains uncommitted. Full-suite and Graphify acceptance are in the verification record.
- **Owner:** AEC coordinator
- **Related tasks:** SRB-00 through SRB-05 (`atm_f537e7d9bd28413d` through `atm_ca21b6be6efe4bb4`)
- **Primary implementation:** `scripts/skill_router.py`, `scripts/skill_route_hook.py`, and `scripts/skill_routing_benchmark.py`
- **Coverage ledger:** [`../AEC_SKILL_COVERAGE_LEDGER.md`](../AEC_SKILL_COVERAGE_LEDGER.md)

## Decision

Keep skill discovery as a bounded scan of skill metadata. At the measured 38-skill installation, discovery is far below the 300 ms route target; the synthetic 256-skill catalog also remains below that target. A revision-keyed cache would add invalidation rules for edits, disable/rename/delete, install changes, and concurrent refresh while saving little measured time. Reconsider an index only if the cold-process or full-hook p95 crosses the target on representative catalogs, with paired evidence that the index saves more than its invalidation and storage costs.

Keep the router as advice-only. It reads bounded skill metadata, returns at most five ordered recommendations with an explicit workflow phase and rights/scope metadata, and does not load skill bodies or change client activation. The prompt hook renders at most three current-phase recommendations and remains within 120 words / 6,000 characters. An unavailable, disabled, conflicting, or unverified client capability remains `ASK_CLIENT`/unverified; no similar skill, model, provider, or permission is substituted.

Keep Graphify as a separately measured prerequisite. The skill-routing harness uses an explicitly synthetic `READY/CURRENT` preflight for the hook stage; it does not pretend to measure a native Graphify subprocess. Native Graphify scale and current-root status are recorded separately. A stale or incomplete graph blocks grounded claims.

## Baseline and hypotheses

- Original task-store note: 6 prompts × 10 warm samples, median 59.11 ms, p95 80.82 ms, and median rendered context 1,245 bytes; the Graphify state was simulated and graph I/O was excluded.
- Frozen benchmark artifact: `/home/iqbal/.local/share/ai-engineering/benchmarks/aec-srb/baseline.json`, 8 scenarios × 30 samples after 5 warmups. It records the exact per-scenario route/render/context values, source SHA-256 `805ea2f2d326e39b41172fde53b69e6379d957bc1f2e8b84d89d30919310a5d3`, and native token usage `UNMEASURED`.
- Before implementation, Graphify was `READY/CURRENT` at `4f380ed6decf886ee6746877bd3f579985a6e84154e3677b3c8d3237df4633f3`; that hash is a pre-change baseline, not final acceptance evidence.
- Hypotheses: exact host/UI/review/session boundaries should reduce false activations; mapping each route rule to a phase should make dependencies testable; cold CLI, full hook, and 1/64-root probes may reveal costs hidden by the warm in-process route benchmark.

## Frozen test and measurement protocol

1. Use English, Indonesian, adjacent-skill, mixed-scope, no-route, unavailable, and explicit negative-control prompts. Holdout expectations include exact primary skill, selected ordering, and forbidden skills where those boundaries matter. Report each intent family and denominators, not only an aggregate score.
2. Measure route, render, cold CLI, full hook, catalog discovery, selected-root isolation, Graphify, task capture, and other sector work separately. The hook benchmark supplies a synthetic Graphify result and labels that exclusion. No provider API is called by the benchmark.
3. For each paired routing run, use 30 interleaved baseline/candidate pairs per scenario, five warmups per version, alternating execution order, and 2,000 paired bootstrap iterations. Run the protocol three times from the same exact source fingerprint. Treat p50/p95 confidence intervals as this host's sample evidence, not a cross-host guarantee.
4. Record p50/p95/p99 when the sample count supports them, peak Python allocation and RSS when available, serialized context bytes, catalog size, storage deltas, errors/retries, and operations completed. Native billed-token use is recorded only from a current client counter that reconciles to the active turn; otherwise it stays `UNMEASURED`.
5. Exercise synthetic isolated roots only. One and 64-root routing fixtures must prove one selected catalog per route and zero cross-root skill leakage. Graphify scale uses its separately owned synthetic-root harness and external temporary storage.
6. Test repeated/disabled/renamed/deleted skill metadata and fresh/cold process behavior before adopting any cache. A speedup caused by skipped advice, missing Graphify checks, omitted rights metadata, or an incomplete hook is rejected.
7. Existing implementation gaps outside routing receive their original task ID and explicit evidence status in the component ledger. This benchmark does not grant permission to alter those subsystems or claim their performance.

## Measured outcome

The frozen corpus now has 185 cases for 38 available skills and two unavailable targets. Positive recall is 96/96; negative false activations are 0/82; forbidden-skill activations are 0/16; unavailable requests are ASK_CLIENT 6/6; the no-route case is ASK_CLIENT 1/1. Nine primary expectations and one phase-order expectation pass.

Three exact-fingerprint paired runs used 30 pairs per scenario, five warmups per version, and 2,000 bootstrap iterations. The median p95 route improvement across eight scenarios was 30.30%, 25.46%, and 29.54%. Paired median rendered context was 1,092.5 B on HEAD and 855 B on the candidate, 21.74% lower; three individual contexts increased because the candidate includes correct skill, QA, phase, or rights advice omitted by the baseline. Native billed-token usage remains UNMEASURED.

At 100 samples, cold CLI p95 remained below 300 ms for every scenario; the 38- and synthetic 256-skill metadata catalogs measured 8.07 ms and 57.42 ms p95. Synthetic 1/64-root routing opened one catalog per route and had zero cross-root leakage. The 100-sample synthetic AEC sector suite reported zero task-store lost updates, zero stale catalog observations, zero source-root writes during parent reconciliation, and zero provider calls during capability negotiation. Exact per-sector outputs and limitations are in the SRB architecture update.

The paired-baseline module loader initially emitted two temporary-directory ResourceWarnings. A regression test captured the warnings, and explicit finally cleanup removed them; the focused suite now passes without warnings. No cache/index was added: the observed catalog latency does not justify stale-index invalidation, storage growth, or edit/rename/delete edge cases.

## Acceptance and release boundary

- Matrix: zero positive misses and zero explicit forbidden-skill activations; unavailable and no-route requests remain `ASK_CLIENT`; expected primary and phase-order checks pass.
- Runtime: target a 20% lower warm route p95 and 15% lower median rendered context bytes on cases with equivalent useful route output. When the committed baseline lacks a recommendation or required metadata, label that case **not comparable** and do not call a larger correct context a regression or a token saving.
- Scale: cold CLI and hook p95 remain below the 300 ms route target where measured; 38/256 catalogs and 1/64 isolated roots have no truncation, stale-index reuse, or cross-root leakage.
- Quality: focused and full AEC suites pass; final Graphify root and parent are current; a focused English query is source-checked; status and verification records point to the exact run artifacts.
- Rights: new router, benchmark, test, and documentation material is AEC-generated with no new third-party dependency. Third-party skill bodies remain in their recorded external/local-external scope and are not copied into this report or AEC runtime context.
- Publication: local work only. Hosted CI remains `NOT RUN` for an uncommitted worktree; no commit, push, merge, or publish is part of SRB.

## Known limits

The benchmark can verify AEC's recommendation and local hook behavior, not whether a fresh Codex/Claude client actually loaded a skill. The current session report contract and native telemetry are client-owned. Byte counts describe rendered context, not billed tokens. Remote clients, other hosts, macOS, and Windows require their own fresh-session or hosted evidence.

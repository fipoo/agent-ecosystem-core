# README Before/After, 43-Skill Map, and Graphify Fallback — 2027-01-01

- **Tasks:** `AEC-MERMAID-README-01` and its current-documentation follow-up `AEC-WRITING-02`.
- **Branch:** `testing-ai`. Work remains local and uncommitted; Hosted CI has not run for this candidate.
- **Purpose:** Make the public README match the current AEC design and installation experience, compare the previous README summary with today's documented flow, reconcile current skill counts, and repair the local Graphify document-classification gap found during closeout.

## Before and after

- **Before:** The earlier README described four broad steps: resolve a project and query Graphify; read instructions and route skills; coordinate and verify work; refresh Graphify and report. It did not show Graphify recovery boundaries, worker-mode choice, the client activation boundary, task-by-task acceptance, or the final focused query.
- **After:** The first README Mermaid view labels that prior text as **BEFORE** and the current AEC flow as **AFTER**. The current path shows the selected-root Graphify gate; bounded refresh and requery; canonical instructions and compact intent; matching skill recommendations; client-controlled activation; coordinator selection among coordinator-only, sequential, and capacity-bounded parallel work; worker proposal reconciliation; coordinator-owned testing; per-item task records; and Graphify closeout.
- This is a comparison of README coverage. It does not claim that this documentation change modified the runtime.
- The second and third diagrams show 16 AEC source-tree skill candidates and 27 external candidates: 24 AEC-managed plus three client-external. `SHARED_SHORTLIST` and the phase anchors connect all three diagrams. A diagram edge means a candidate can be recommended when its trigger matches; it does not mean a skill always runs.

## Mermaid delta

```mermaid
flowchart LR
    BEFORE["Earlier README: four broad steps"] --> AFTER["Current README: Graphify gate, coordinator work-mode choice, conditional workers, task QA, Graphify closeout"]
    AFTER --> MAPS["16 AEC skills + 24 AEC-managed external + 3 client-external"]
    MAPS --> CLIENT["Client controls skill activation and tools"]
```

## Writing Pro Max process and source checks

Applied the Writing Pro Max full-workflow stages in-session: research the existing README and architecture shapes, keep a source-backed claim ledger, align the plan and update record, write and edit the README, humanize prose, verify claims and links, and review the final diff. Used the installed `readme-and-release-writer`, `prose-editor`, `docs-humanizer`, and `accuracy-verifier` instructions. Dedicated `docs-planner`, `docs-auditor`, `docs-reviewer`, and `docs-quality-scorer` satellite skills are not installed, so their bounded checks were performed manually; this does not prove those satellite skills are available in a fresh client session.

| README claim | Primary evidence checked |
|---|---|
| Setup registers AEC first; other project roots require explicit registration | `docs/INSTALLATION.md`, `core/PROJECT_DISCOVERY.md`, `scripts/graphify_registry.py` |
| Graphify runs before project-flow analysis; incomplete coverage stays visible | `core/ENGINEERING_RULES.md`, `core/PROJECT_DISCOVERY.md`, `scripts/skill_route_hook.py`, `scripts/graphify_registry.py` |
| Router returns at most five distinct recommendations; the active client owns loading and activation | `scripts/skill_router.py`, `ARCHITECTURE.md`, `docs/SKILL_ROUTING_MAP.md` |
| Parallel work requires independent bounded tasks and current native-client capacity; fan-out is at most three | `core/ENGINEERING_RULES.md`, `scripts/task_orchestrator.py`, native worker profile docs |
| Coordinator reconciles proposals and verifies tests before preparing a successor | `core/ENGINEERING_RULES.md`, `scripts/task_orchestrator.py`, `skills/aec-quality-assurance/SKILL.md` |
| Current catalog is 43: 16 AEC, 24 AEC-managed external, and 3 client-external | `aec skill list`, `manifest.json`, `docs/SKILL_ROUTING_MAP.md`, `tests/test_templates.py` |
| The prior README had four broad prose steps | `git show HEAD:README.md` before editing the working tree |

## Graphify fallback repair

The first AEC refresh returned `BLOCKED`. Native Graphify's detector omitted an already-indexed Markdown plan because the path is ignored by a fresh scan. The deterministic local heading extractor had already produced entries, but the next classification check required Graphify's detector to repeat the same classification, so it rejected the staged graph.

Added `_classify_semantic_documents()` in `scripts/graphify_registry.py`. It accepts detector results as before and uses the local `document` classification only for supported UTF-8 text files already selected by the verified manifest or AEC's explicit architecture-update inclusion. Unsupported formats and uncontained paths remain unclassified and block publication. The new regression reproduced the detector omission before the fix and passed afterward. The Graphify-registry suite passed **152/152**; the full AEC suite passed **693/693** after the change.

Historical `38`-entry/`22`-external checkpoints remain in their dated records. The current architecture parent, README, skill map, and index use the current 43-entry totals.

## Markdown scope and treatment

The audit scanned all 790 physical Markdown files. The 210 visible/current files contain 252 relative links with zero broken targets and zero encoding errors. The 580 ignored/archive files contain 423 relative links; 149 stale targets occur only in backups (143) and generated reports (6). They remain untouched to preserve historical snapshots. Only current claims, navigation, and links that were inaccurate or unclear changed. Third-party payloads remain in the external per-user store.

## Verification

- **README and diagram regression:** `tests.test_templates` passed **35/35**. `tests.test_graphify_registry` passed **152/152** (AEC run `da9c4eb60a004c5185542876a0a61cd6`). The full AEC suite passed **693/693** in **147.334 seconds**, exit 0, cleanup complete (AEC run `cf82364ee2a54ae1a05e6ec9aada34ce`). `py_compile` and `git diff --check` passed. An initial full run exposed two stale 19-entry manifest assertions and one README phrase assertion; the expectations and wording were corrected before the final full run.
- **Markdown/link audit:** Checked all **790** physical Markdown files for UTF-8 and relative links. The **210** visible/current files have **252** local links, **0 broken paths**, and **0 encoding errors**. The **580** ignored/archive files have 149 historical stale links in backups (143) and generated reports (6); all were preserved unchanged.
- **Graphify state/hash/query:** The local fallback published the AEC shard `READY/CURRENT` with 126 files and zero pending sources. Focused README and fallback queries returned `READY`, grounded `READY`, depth 1, native budget, no truncation. Exact final hashes and the last query are recorded in the local AEC status after the final affected-source refresh; this indexed record avoids a self-referential hash.
- **Hosted CI:** `NOT RUN` for this local candidate; no publication candidate was pushed.
- **Rights/provenance:** `NO_NEW_COMPONENTS`; no third-party payload was copied into AEC.
- **Git:** No commit, push, merge, or PR update was performed.
- **Next action:** Keep Graphify evidence synchronized after the final docs/status closeout, then report the local candidate. Commit and publication remain separate user-approved actions.

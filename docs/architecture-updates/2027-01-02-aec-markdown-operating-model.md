# AEC-WRITING-03: Align current Markdown with the AEC operating model — 2027-01-02

- **Branch and base:** `testing-ai`, based on `e4f2c71cd0d5151a1d7de97285a4a173ca5e692a`. This documentation candidate is local and uncommitted.
- **Scope:** Reviewed all 208 Markdown files tracked at the start and classified them by authority, audience, freshness, and role. The visible tree also includes local `PROJECT.md` and `STATUS.md`, the ignored Pantry Tracker demo handoff, and this new update record. AEC memory/status are maintained locally; the demo handoff stays project-specific. No external project or third-party skill body was edited.
- **Intent:** Make current documentation tell one accurate AEC story: coordinator-first selected-root Graphify, canonical project context, conditional skill advice, client-controlled activation, capacity-aware work mode, coordinator-owned task QA, affected-source Graphify closeout, and clear rights/Git boundaries.

## Before and after

- **Before:** README and architecture describe selected-root repair, but the installation guide says stale or incomplete queries always withhold recommendations and never refresh implicitly. Three project instruction templates repeat Graphify CLI and post-change refresh rules. The architecture index says the Windows lock fix still needs Hosted CI although both exact-head workflows have passed; the README's latest-update line is dated one day earlier.
- **After:** The installation guide matches the one-attempt local repair and requery behavior in the prompt hook. The three templates share one concise AEC instruction block. The README, current architecture, index, and Windows lock record now agree on the fix and Hosted CI result. Historical records remain snapshots rather than being rewritten as current behavior.
- The changes align documentation with existing code; they do not add an executable runtime feature.

```mermaid
flowchart LR
    subgraph BEFORE["BEFORE — documentation drift"]
        B1["README: current Graphify-first flow"] --> B2["Install guide: stale and incomplete queries always withhold routing"]
        B2 --> B3["Templates: repeated Graphify gate and refresh instructions"]
        B3 --> B4["Index: exact-head Windows CI still pending"]
    end
    subgraph AFTER["AFTER — one current operating model"]
        A1["README: user-facing flow and current update"] --> A2["Install and skill guides: setup and client boundaries"]
        A2 --> A3["Architecture and templates: bounded Graphify recovery, coordinator work, task QA"]
        A3 --> A4["Dated records: revision-specific evidence and explicit CI state"]
    end
```

## Source-backed consistency checks

| Contract | Primary evidence |
|---|---|
| Graphify precedes project analysis; a repairable registered parent/shard gets bounded local repair and a fresh query | `core/ENGINEERING_RULES.md`, `scripts/skill_route_hook.py`, `scripts/graphify_registry.py` |
| Worker dispatch is conditional, native-client capacity is authoritative, and fan-out is at most three | `core/ENGINEERING_RULES.md`, `scripts/task_orchestrator.py` (`MAX_WORKERS = 3`) |
| The coordinator owns acceptance; worker test proposals are not test results | `core/ENGINEERING_RULES.md`, `skills/aec-quality-assurance/SKILL.md`, `scripts/task_orchestrator.py` |
| Skill setup exposes three profiles; the current catalog has 16 AEC, 24 AEC-managed external, and 3 client-external entries | `docs/CORE_SKILLS.md`, `manifest.json`, `docs/SKILL_ROUTING_MAP.md` |
| Windows locks serialize first-use contenders without a marker-byte write | `scripts/file_locks.py`, `tests/test_file_locks.py`, [Windows lock record](2027-01-02-aec-windows-lock-first-use.md) |

The Markdown audit classified the 208 tracked files: three root guides, nine core policies, 56 other docs, 17 AEC skill files/references, three adapters, 108 project-template files, and 12 Pantry Tracker demo fixtures. A final pass across 212 visible Markdown files checked 260 local links and found no missing targets or encoding errors. Dated 38-entry skill checkpoints and Pantry Tracker examples remain scoped to their original snapshot or sample project.

## Verification and publication boundary

- Focused documentation/template suite: **35/35 passed**, `python3 -m unittest tests.test_templates -q`; the final post-record run is in the local AEC status checkpoint.
- Full local AEC suite: **694/694 passed** in **212.229 seconds**, exit 0, cleanup complete (AEC run `9f478c5b78964237b5c81a5738d4a8fd`).
- Final affected-source Graphify refresh/query is recorded in local `STATUS.md`, which is ignored and outside the indexed source set to avoid self-referential graph evidence.
- Hosted CI for this uncommitted documentation candidate: **NOT RUN**. The preceding lock-fix commit `e4f2c71cd0d5151a1d7de97285a4a173ca5e692a` passed push run [#45](https://github.com/fipoo/agent-ecosystem-core/actions/runs/53240987661) and pull-request run [#46](https://github.com/fipoo/agent-ecosystem-core/actions/runs/53240992311), with 9/9 jobs passing in each.
- **Rights:** `NO_NEW_COMPONENTS`; no third-party payload or license text was added.
- **Git:** No commit or push has been made for this candidate. The user authorized a push to `testing-ai`; AEC engineering rules still require explicit confirmation of the exact commit after review. `main` remains untouched.
- **Next action:** Present the exact diff, branch, and commit message for confirmation. Hosted CI for this candidate remains unrun until a confirmed commit is pushed.

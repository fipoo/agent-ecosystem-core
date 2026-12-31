# Skill phase routing and mandatory QA closeout

- **Date:** 2026-12-30
- **Branch:** `testing-ai`
- **Task:** GSFI-01 (`atm_dbb23bdcf3c2443e`)
- **Component:** Local skill router and task acceptance lifecycle.
- **Rights:** `NO_NEW_COMPONENTS`; external skills remain in their separate stores with their upstream notices.
- **Hosted CI:** `NOT RUN` for this local worktree.

## Outcome

AEC now routes by task phase. Difficult or unclear root causes and repeated Graphify retry failures put Matt Pocock's diagnosing-bugs skill first. A minimal code change puts Ponytail first only when implementation intent is also present, followed by `aec-implementation` and quality assurance. Architecture-only and unrelated tasks do not receive the Ponytail priority boost.

Task-close wording routes `aec-quality-assurance` without requiring the user to type “QA”. The coordinator still runs checks and owns the result. The task store requires acceptance criteria, `test_result=PASS`, and an evidence reference before accepting `VERIFIED`; affected Graphify sources and a focused source-checked query must also be current before a successor is prepared.

## Gaps found and repaired

- The direct “smallest code fix for Graphify retry seed ambiguity” route gave Graphify the primary role and could omit Ponytail. Minimal code triggers now raise Ponytail for implementation requests and preserve the implementation and QA companions.
- The Indonesian phrase “Kenapa skill itu tidak pernah muncul?” returned `ASK_CLIENT`. Equivalent English and Indonesian miss-report phrases now route `diagnosing-superpowers`.
- A negated code instruction such as “jangan ubah kode project” could still match the positive implementation trigger. Trigger matching now ignores an action only when a nearby negation governs it.
- Linux network-interface troubleshooting did not have a specific route. English and Indonesian Linux interface phrases now route `aec-linux-diagnostics`, without also recommending project implementation when code changes are negated.
- The installed `linkedin-profile-editor` used generic metadata fallback. It now has explicit English and Indonesian triggers.
- The active catalog now reports 38 available skills, 38 explicit trigger mappings, and zero metadata-only fallbacks. Two optional rule targets, `reverse-engineer-anything` and `ui-ux-pro-max`, are not installed; AEC keeps them visible as unavailable and does not install or substitute them.
- “Matt Pocock” and “Pony Tail” are accepted as explicit skill-name aliases.
- A live CLI probe exposed two gaps after the initial matrix passed: natural “diagnose why … exhausts three retries” wording missed Matt, and generic “gate/only” overlap in an external frontend description produced an unrelated recommendation. The router now recognizes English “diagnose why” and Indonesian “diagnosa kenapa” as Matt-led diagnosis, and filters those generic words from metadata-only overlap.
- Frontend skill files, availability, rights metadata, and explicit frontend triggers are unchanged. A real landing-page/visual-design request still routes `aec-uiux-browser` and `design-taste-frontend`; the unrelated Graphify diagnosis request no longer routes either.
- The failed Graphify gate query was traced to broad/high-degree seeds, not retry growth: the source-qualified `query_parent_first()` seed had degree 28 and stayed over Graphify's native output budget through the maximum three retries. A degree-10 `_query_shard_with_recovery()` seed returned grounded `READY` with no retry. These are measurements from this graph snapshot, not fixed limits; GSFI-02 will measure the scale envelope.

## Flow

```mermaid
flowchart TD
    REQUEST[User task] --> GRAPH[Coordinator queries selected-root Graphify first]
    GRAPH -->|blocked or incomplete| HOLD[Keep PARTIAL/BLOCKED; record blocker]
    GRAPH -->|ready| CONTEXT[Read canonical project context and frame intent]
    CONTEXT --> ROOT{Root cause unclear or repeated failures?}
    ROOT -->|yes| MATT[Matt leads diagnosis and evidence probes]
    ROOT -->|no| UI{Explicit UI or visual-design intent?}
    UI -->|yes| FRONTEND[Keep applicable frontend guidance eligible]
    UI -->|no| CHANGE{Smallest complete code change requested?}
    FRONTEND --> CHANGE
    MATT --> CHANGE
    CHANGE -->|yes| PONY[Ponytail leads minimal scope and touched-file review]
    CHANGE -->|no| WORK[Perform scoped task work]
    PONY --> IMPL[aec-implementation applies the accepted change]
    IMPL --> QA[Coordinator runs task-close quality assurance]
    WORK --> QA
    QA -->|fail| ROOT
    QA -->|pass| REFRESH[Refresh affected Graphify sources and run focused query]
    REFRESH --> CURRENT{Current and source-checked?}
    CURRENT -->|no| HOLD
    CURRENT -->|yes| RECORD[Record passing evidence and mark VERIFIED]
    RECORD --> NEXT[Prepare the dependent successor]
```

The diagram describes coordinator guidance. It does not claim that the active client loaded a skill body. Routing output carries component and rights metadata; the third-party skill payloads are not copied into AEC.

The active `linkedin-profile-editor` entry is still marked `not_reviewed_by_aec`; the new rule only fixes routing coverage. The coordinator must review that skill's rights evidence before opening its instructions. Matt Pocock and Ponytail report `upstream_license_retained`; their external files and notices remain outside AEC.

## Verification

The focused skill-router suite passed **62/62** in **8.612 seconds** (AEC run `dd6391c40f1544f7819ce9864d32b38a`, exit 0, cleanup complete). It covers every router rule name with positive/negative English prompts and positive/negative Indonesian prompts, plus an unrelated negative control. Phase tests cover Matt, Ponytail, QA closeout, aliases, and a negated code request. The full AEC suite passed **621/621** in **95.907 seconds** (AEC run `94963ffa4e0f4e9f9f7e7f0b2193392d`, exit 0, cleanup complete).

### Follow-up regression closeout

A later live route probe found a missing natural diagnostic phrase and an irrelevant frontend recommendation from two generic metadata terms. The GSFI-01 task was reopened, and regression cases first failed for English “Diagnose why … exhausts three retries” and Indonesian “Diagnosa kenapa … tetap gagal.” The router now sends both to Matt first and excludes generic “gate/only” overlaps from metadata matching. The frontend skill and its triggers were not changed: a landing-page design request still returns `aec-uiux-browser` and `design-taste-frontend`, while the Graphify diagnosis request returns Matt and Graphify only.

After the correction, the skill-router suite passed **62/62** in **8.603 seconds** (AEC run `c6674c2f531c4fb39f69ada812bcc938`, exit 0, cleanup complete). The full AEC suite passed **621/621** in **97.626 seconds** (AEC run `8257b583f1b24dea9ff01b2b07abdd2c`, exit 0, cleanup complete). `git diff --check` passed. Final post-documentation Graphify hash and focused query are recorded in the [GSFI-01 verification entry](../VERIFICATION_RECORD.md).

The Graphify root-cause probe used native defaults: a broad source-file seed and then a degree-28 `query_parent_first()` seed exceeded the native output budget after the maximum **3** retries. The degree-10 `_query_shard_with_recovery()` seed returned grounded `READY` without retry. This confirms seed breadth drove the failure; the retry guard stopped as designed. Degrees are observed values for this host snapshot, not fixed thresholds. GSFI-02 will measure query degree, output size, timing, and memory under synthetic scale fixtures.

The final full-suite result, Graphify hash/query, source checks, task-store state, and storage evidence are recorded in the [GSFI-01 verification entry](../VERIFICATION_RECORD.md). No commit, push, or merge was performed.

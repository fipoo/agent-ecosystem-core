# AEC rules and architecture update lifecycle

**State:** AEC-RULES-01 through 05 are verified. Task 06's full local AEC suite passed; current Hosted CI remains `NOT RUN` for this uncommitted worktree.
**Scope:** AEC repository only.
**Branch/ref:** `testing-ai` at `d35967c003874a3aeed48d814c13525624c71cdb`, with uncommitted local changes. `main` and `origin/main` remain at `b7eb27c6625e85efcbc026fd147cfd303f7f5125`.
**Parent:** [AEC architecture](../../ARCHITECTURE.md) · [update index](INDEX.md)

## Accepted task checkpoints

| Task | Outcome and focused test | Graphify evidence | Mermaid delta | Rights |
|---|---|---|---|---|
| AEC-RULES-01 | VERIFIED; branch/ref, stash parity, and registered-root identity checked | `READY/CURRENT`, SHA `1f25837c7f1ae05e763f688c688f6df4a1d26b018cf3da5bc907274084ddfb8e`; focused pre-main query `READY`, 5/5 | No flow change; branch and graph state capture only | `NO_NEW_COMPONENTS` |
| AEC-RULES-02 | VERIFIED; 7 retry, budget, depth fallback, and retry-cap tests passed in AEC run `5d06b4f8279a4559a8ef39c809c044fd` | Broad unseeded query stayed `BLOCKED` after 3 retries while freshness stayed current; exact scoped seed recovered `READY` | No flow change; validated separate shard freshness and query completion states | `NO_NEW_COMPONENTS` |
| AEC-RULES-03 | VERIFIED; AEC-only branch and documentation policy regression passed 1/1 in AEC run `d93b23d32a0a492f80d345754305aba9` | `READY/CURRENT`, SHA `a93495553cfb616f74d49a2134039e64fae037aa870bc83311477e718d86e8a4`, zero pending; focused policy seed `READY`, 5/5 | No runtime flow change; adds repository-scoped governance | `NO_NEW_COMPONENTS` |
| AEC-RULES-04 | VERIFIED; parent, index, record, README links, AEC-only Graphify include fix, active-shard cache capture, and new-source discovery fixes added; Graphify registry suite passed 104/104 and template/docs suite passed 30/30 ([evidence](../../docs/VERIFICATION_RECORD.md#2026-12-29-aec-rules-04-graphify-closeout)) | `READY/CURRENT`; exact SHA and focused query evidence are recorded in the linked verification entry | Adds the lifecycle diagram below and links it to the parent | `NO_NEW_COMPONENTS` |
| AEC-RULES-05 | `VERIFIED/PASS`; template and routing suite passed 89/89; live activation not claimed | Focused Graphify query is `READY`; exact evidence is in the [verification entry](../../docs/VERIFICATION_RECORD.md#aec-rules-05-skill-evidence-handoff-2026-12-29) | No runtime-flow change; the existing parent lifecycle diagram remains current | `NO_NEW_COMPONENTS` |
| AEC-RULES-06 | `VERIFIED/PASS`; Task 05 dependency accepted and full local AEC suite passed 571/571 in 227.362 seconds | Final Graphify refresh/query and exact evidence are in the [verification entry](../../docs/VERIFICATION_RECORD.md#aec-rules-06-final-local-acceptance-2026-12-29); Hosted CI for this uncommitted worktree is `NOT RUN` | No flow change; successor gate remains in the parent diagram | `NO_NEW_COMPONENTS` |

## Mermaid delta

Task 05 changes skill guidance without changing runtime routing. The existing flow is in the [parent architecture lifecycle diagram](../../ARCHITECTURE.md#aec-change-test-and-documentation-lifecycle); its Mermaid remains current. Docs are updated before the final Graphify refresh so the query can verify the same candidate that the task accepts:

```mermaid
flowchart LR
    T["AEC task"] --> I["Implement on testing-ai"]
    I --> F["Focused tests"]
    F --> D["Parent, index, Mermaid record and README"]
    D --> G["Affected Graphify refresh"]
    G --> Q["Focused query and source check"]
    Q --> A["Verify task; then prepare successor"]
```

## Publication and verification state

- **Hosted CI:** `NOT RUN` for these uncommitted changes. Historical Hosted CI run #14 tested commit `d35967c`; it does not include this local diff. It is not evidence for the current candidate.
- **Main boundary:** no commit, push, merge, or `main` change is part of this update. Any future main action needs separate user authorization.
- **Capability evidence:** VS Code remote control is active and the focused VS Code window is visible; no permission dialog is present. `ai.delegate` is `READY` only from caller-reported session fields (`CALLER_REPORTED_NOT_INDEPENDENTLY_VERIFIED`). Effective worker model/effort and live skill activation remain unverified; no provider or model was changed.
- **Task 05:** `aec-architecture` and `aec-quality-assurance` now carry AEC-specific evidence handoffs while deferring shared order to `core/ENGINEERING_RULES.md`. Focused template/routing tests passed 89/89; routing passed direct AEC-change, QA-review, and unrelated negative-control cases. `aec skill check` is `HEALTHY`; live skill activation remains `NOT CHECKED` and is not claimed.
- **Task 06:** The coordinator-owned full AEC suite passed 571/571 in 227.362 seconds, exit 0, cleanup complete. Local Linux evidence does not replace Hosted CI for the current uncommitted worktree.
- **Graphify review:** AEC Graphify is `READY/CURRENT`, with no pending indexed sources or semantic documents. The final Task 06 focused query is `READY` at depth 1 / budget 1,800 with no truncation or budget overflow; exact final hash/query is in the linked verification entry.
- **Next action:** Task 05 and Task 06 are verified locally; Hosted CI is `NOT RUN` for the current uncommitted worktree. No commit, push, merge, or `main` action was performed.

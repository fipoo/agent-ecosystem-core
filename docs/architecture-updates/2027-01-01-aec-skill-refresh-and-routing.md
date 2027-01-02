# Managed Skill Refresh and Diagnosis Routing — 2027-01-01

- **Task:** `AEC-SKILL-02` / `atm_7005fe281f974748` — refresh the currently managed skill set and verify AEC routing and integrity.
- **Branch:** `testing-ai`; no commit or push was made.
- **Historical catalog checkpoint:** The 38-entry health report below predates the five Writing Pro Max additions. Current totals are 43 entries; see the [current README and skill-map audit](2027-01-01-aec-readme-mermaid-overview.md).
- **Scope:** Refresh lifecycle-managed skills from their saved sources, improve diagnosis routing for recurring test failures, and document the operational boundary between managed additions and AEC-owned skills.

## Update behavior

`aec skill update-all --dry-run` completed its source and conflict preflight, followed by `aec skill update-all` with `UPDATED_ALL` for all 20 lifecycle-managed entries. The operation followed saved source references and revisions; it did not advance upstream pins. Third-party skill payloads stayed in the external user skill store. The 16 AEC-owned skill sources remained in the AEC tree and were format-checked rather than replaced from third-party sources.

The updated managed entries were `aec-desktop-bridge`, `antislop`, `brainstorming`, `design-taste-frontend`, `diagnosing-superpowers`, `dispatching-parallel-agents`, `executing-plans`, `finishing-a-development-branch`, `mattpocock-diagnosing-bugs`, `ponytail`, `receiving-code-review`, `requesting-code-review`, `subagent-driven-development`, `systematic-debugging`, `test-driven-development`, `using-git-worktrees`, `using-superpowers`, `verification-before-completion`, `writing-plans`, and `writing-skills`.

## Routing change

The route regression showed that a casual report of an intermittently failing test selected QA without first recommending the configured root-cause skill. The router now gives Matt Pocock primary priority for recurring or intermittent test failures in English and Indonesian. Routine requests to run tests still route to QA without activating Matt. QA stays eligible for final acceptance after diagnosis and repair.

```mermaid
flowchart TD
    U[User request] --> G[Coordinator queries current Graphify and reads project context]
    G --> R{What kind of test request?}
    R -->|Routine test run or acceptance| Q[AEC QA owns verification]
    R -->|Intermittent or recurring failure| M[Matt Pocock leads root-cause diagnosis]
    M --> I[AEC implementation applies the scoped fix]
    I --> Q
    Q --> C[Coordinator records evidence and refreshes affected Graphify sources]
    C --> V{Tests and graph current?}
    V -->|Yes| D[Mark task verified]
    V -->|No| H[Keep task partial or blocked with a reason]
```

## Verification

- `aec skill check`: **HEALTHY**, 38/38 format checks passed, 20/20 lifecycle-managed integrity checks clean, zero drift, and zero disabled routes. No AEC bundle distribution blocker was reported. Live activation remains unchecked because it requires a fresh supported client session.
- Focused English/Indonesian intermittent-test route and routine-test control: **1/1 passed**.
- Full AEC suite: **690/690 passed**; exact-run evidence and final Graphify query are in the [verification record](../VERIFICATION_RECORD.md).
- The README and core skill guide now explain saved-source updates, integrity checks, native-skill update ownership, and the live-activation boundary.

## Rights and publication boundary

No third-party skill body was added to the AEC checkout. No source pin was advanced. Hosted CI was not run for this uncommitted working tree; no commit, push, or merge was performed.

# Easier AEC README and full-scope PR summaries

**Scope:** AEC repository only. This does not change the workflow rules for selected external projects.
**Branch and base:** Local work is on `testing-ai` at `0c99589`; PR #2 was merged into `main` as `995bc5388b9711d599bafbd569be9be32a9291d5`.
**Parent:** [AEC architecture](../../ARCHITECTURE.md) · [update index](INDEX.md)

## Changes

- Reorganized the README around a plain-language explanation, capability table, quick start, request flow, control boundaries, common commands, and links to detailed guides.
- Added an AEC engineering rule requiring each pull request title to summarize the entire diff and each body to describe every included feature and fix, relevant evidence, rights/provenance, refs, and blockers.
- Added the same review checklist to the GitHub publication record and connected the title/body handoff to the parent lifecycle diagram.
- Added regression coverage for complete PR metadata and the README's opening orientation and quick-start links.

## Mermaid update

The parent flow now includes the PR-summary handoff after task verification and before any separately authorized main action:

```mermaid
flowchart LR
    U["AEC request"] --> G["Selected-root Graphify"]
    G --> S["Relevant skills and bounded task"]
    S --> V["Coordinator verifies focused work"]
    V --> D["Update README, parent and record"]
    D --> R["Refresh affected Graphify and query"]
    R --> P["Title and body cover the full diff"]
    P --> A{"Separate user authorization for a main action?"}
    A -->|No| H["Keep the candidate on testing-ai"]
    A -->|Yes| M["Perform only that authorized action"]
```

## Acceptance evidence

- **Tests:** The focused template/documentation suite passed **34/34** and the full local suite passed **573/573**. The first focused run exposed three README contract assertions; the named architecture links, skill rerouting note, and concise test-log limits were restored before the passing reruns. Exact commands, run IDs, and timings are in the linked [verification entry](../../docs/VERIFICATION_RECORD.md#aec-readme-orientation-and-pr-metadata-2026-12-30).
- **Graphify:** Final native refresh and focused query are the closeout gate. Exact final status, graph hash, focused query, and source pointers are in that verification entry. The AEC shard must be `READY/CURRENT` with no pending indexed or semantic sources.
- **Hosted CI:** `NOT RUN` for this local README/rules update. Runs #19 and #20 passed 9/9 jobs on the earlier PR #2 head; they do not cover this update.
- **Rights:** `NO_NEW_COMPONENTS`; no dependency, third-party payload, AEC license, or rights-clearance claim was added.
- **Next action:** Run Hosted CI on the exact future PR head and update this record before reporting it ready for `main`.

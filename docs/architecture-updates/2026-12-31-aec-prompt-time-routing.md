# Prompt-time Graphify and skill routing (GSFI-06)

- **Date:** 2026-12-31
- **Branch:** `testing-ai`
- **Scope:** AEC prompt-time Graphify preflight and skill recommendation only.
- **Intent:** Keep Graphify work scoped to the selected root, preserve the user's intended skill lead, avoid false frontend matches, and make task-close QA visible within a bounded prompt context.
- **Rights/provenance:** `NO_NEW_COMPONENTS`. Matt Pocock and Ponytail remain third-party skills in the external user-data store with their upstream MIT terms. No third-party payload was copied into AEC.

## Verified behavior

- AEC's prompt hook issues one depth-1 query against the selected root with `max_shards=1`; it delegates budget/recovery behavior to the native Graphify query and does not add a retry after truncated output. Synthetic 1/4/16/64-root registry tests observe the same single selected-root query.
- A named skill explicitly assigned the primary or lead role stays primary even when another candidate gets a larger implementation score. A general “make a fix for Graphify” phrase no longer looks like a request to use the Graphify skill.
- Statements that retain frontend skills for projects that may need UI work do not trigger UI advice. Concrete responsive, accessibility, layout, or browser work still routes the applicable frontend skill.
- When QA is eligible, the router reserves it under the default five-skill cap when a non-explicit slot is available. The hook places QA in its three-skill context when it is among the recommendations.
- Hook context remains metadata-only, omits the raw user prompt and skill bodies, and stays bounded at 120 words / 6,000 characters.

## Prompt-time flow

```mermaid
flowchart TD
    U[User prompt] --> R[Resolve one selected project root]
    R --> P[Build compact intent packet and focused English query]
    P --> G[Query selected external Graphify shard at depth 1]
    G -->|READY and grounded| S[Route only relevant skills]
    G -->|Repairable stale or missing shard| L[One selected-root local repair, then one fresh query]
    L --> G
    G -->|Truncated, incomplete, or unresolved| B[Keep grounding BLOCKED; do not add an outer retry]
    S --> D{Explicit primary skill role?}
    D -->|Yes| M[Keep the named lead primary]
    D -->|No| W[Order applicable recommendations by task phase]
    M --> F{Frontend policy mention or actual UI task?}
    W --> F
    F -->|Availability policy only| N[Do not route a frontend skill]
    F -->|Actual UI work| UI[Keep applicable frontend skills eligible]
    F -->|Other work| Q[Select relevant skills]
    N --> Q
    UI --> Q
    Q --> C[Cap shortlist at five; preserve eligible QA]
    C --> H[Render QA within the first three hook recommendations]
    H --> X[Return bounded rights metadata; never inject skill bodies]
```

## QA evidence

- TDD red run: `8abcc56f30fb4a13b4197e3812bd92a9` exposed the frontend-policy false positive; the focused Matt/QA/frontend regressions now pass.
- Skill-router suite: **65/65 passed**, AEC run `92fe29db69f042edaa6d869817f2c7cd`.
- Prompt-hook suite: **61/61 passed**, AEC run `0adc2b1fb2ea424e85c59cd1868d881b`.
- Live `aec skill route` check kept Matt Pocock primary, Ponytail supporting, and QA visible for diagnosis/fix/verification; a separate actual-UI prompt routed `aec-uiux-browser`. Both were under the 300 ms local target. Client skill activation is not claimed.
- Exact final Graphify state, source-verified query, and storage evidence are recorded in the [GSFI-06 verification entry](../VERIFICATION_RECORD.md#gsfi-06-prompt-time-graphify-and-skill-routing-2026-12-31).
- Hosted CI is `NOT RUN` for this uncommitted worktree. No commit, push, merge, or publication occurred.

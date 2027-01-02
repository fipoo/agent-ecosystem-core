# Individual Mermaid Map for the Installed AEC Skills — 2027-01-01

- **Task:** `AEC-SKILL-MAP-01` / `atm_c9e2fbf399a3441a` — continuation of the skill routing map.
- **Branch:** `testing-ai`. No commit, push, or merge was performed.
- **Historical catalog checkpoint:** This record captures the 38-entry inventory before five Writing Pro Max skills were added. The current inventory is 43 entries; see the [current README and skill-map follow-up](2027-01-01-aec-readme-mermaid-overview.md).
- **Scope:** Give every enabled skill a distinct Mermaid node, explain its current trigger, and preserve the boundary between AEC-owned and external skill content. Fix a detailed-map routing gap found with the user's exact request.

## Inventory and route detail

At this checkpoint, `aec skill list` reported 38 enabled entries: **16 AEC source-tree skills, 19 AEC-managed external skills, and 3 client-external skills**. The map at that revision had one named Mermaid node and trigger summary for each entry. All **22 external skills** were individually shown and connected to a matching task phase. Full bodies and third-party payloads remain outside this document and the AEC source/release payload.

The map distinguishes two Graphify concepts: the selected-root Graphify **CLI gate** is required by AEC before project analysis; the external `graphify` **skill** is an optional candidate for direct Graphify/codebase-knowledge requests. It also keeps client-controlled activation, coordinator-owned acceptance, conditional frontend routing, and user authorization for Git actions visible.

## Prompt routing correction

The detailed Indonesian prompt initially returned `ASK_CLIENT` even though an earlier, broader map prompt worked. A test-first regression reproduced the miss. The AEC architecture trigger list now includes installed-catalog and per-external-skill map requests in English and Indonesian. The exact detailed request routes to `aec-architecture` as primary; the neighboring review-accuracy request remains QA-first, and unrelated input stays unrouted.

## Mermaid flow delta

The complete workflow and 38-node skill-phase diagram are in the [installed skill map](../SKILL_ROUTING_MAP.md). The process remains:

```mermaid
flowchart LR
    G["Selected-root Graphify CLI gate"] --> I["Compact verified intent"]
    I --> R["Intent and task-phase routing"]
    R --> S["Individually mapped skill candidates"]
    S --> C["Ranked shortlist: at most five"]
    C --> A["Client-controlled activation"]
    A --> Q["Coordinator-owned acceptance"]
    Q --> X["Refresh affected Graphify sources and record evidence"]
```

Each skill node is conditional. A Mermaid edge does not claim the skill is always invoked or that the client activated it. The usage bands in the routing map are qualitative; AEC has no prompt-to-skill activation telemetry, so no probability is claimed.

## Verification

- **Catalog/map coverage:** 38 enabled catalog entries and 38 distinct Mermaid skill nodes; every node has a phase edge and matching ownership style. All 22 external entries have individual nodes. `aec skill check` returned `HEALTHY` (38/38 format, 20/20 lifecycle integrity, zero drift).
- **Router:** Exact detailed-map request routes to `aec-architecture`. The prior task's QA and unrelated negative controls remain separate.
- **Tests:** Full AEC suite passed **691/691** in **202.601 seconds** (run `bae5d9930c414104871b21dcb6556e9e`); documentation/template suite passed **34/34** (run `440ebae3ba244a86bdbf7cdd76ddc56b`). The 186-case matrix passed **97/97** positive, **0/82** negative false activations, **0/16** forbidden activations, **6/6** unavailable, **1/1** no-route, and all 11 primary/order assertions.
- **Graphify:** Exact post-refresh AEC shard and parent hashes, focused query result, and source verification are stored in the AEC-SKILL-MAP-01 task evidence. The query is `Installed AEC skill inventory, one-to-one Mermaid routing map, external skill phases, and router triggers; verify Graphify CLI gate differs from graphify skill.`
- **Rights impact:** `NO_NEW_COMPONENTS`. This update changes routing triggers and AEC-authored summaries only; it adds no third-party body, pin, or payload.
- **Publication:** Hosted CI `NOT RUN` for this uncommitted worktree. No commit, push, or merge.

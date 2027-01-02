# README Mermaid map splitting — 2027-01-02

- **Task:** `AEC-DIAGRAM-03`, split the small-screen README diagrams into compact, readable panels and retain complete skill routing coverage.
- **Branch/ref:** local candidate on `preview-ai`, based on `bbb589e`.
- **Scope:** README, Mermaid regression tests, architecture parent, update index, this record, and local status. No AEC runtime or skill routing behavior changed.

## Mermaid delta

The former three large diagrams are now 12 smaller panels. Panels 1–5 show the before/after comparison and the sequential Graphify, intent/skill, work-mode, and QA/closeout flows. Panels 6–12 group skills by task area. Each skill panel points to `SHARED_SHORTLIST`, the same router stage shown in panel 3.

```mermaid
flowchart LR
    BEFORE["3 large diagrams"] --> AFTER["5 connected flow panels"]
    AFTER --> MAPS["7 conditional skill panels"]
    MAPS --> SHORTLIST["SHARED_SHORTLIST in panel 3"]
```

The map retains 16 AEC-owned skills, 24 AEC-managed external skills, and 3 client-external skills. A skill node remains a conditional candidate; the client still controls loading and activation. External skill payloads and upstream terms remain outside the AEC checkout.

## Verification

- **README size and map integrity:** 14,326 characters; 5,995 prose characters; 12 panels. Regression coverage requires each panel to stay within 14 nodes and 1,100 source characters, all 43 skill names exactly once, and parser-stable semicolon-terminated style declarations.
- **Focused QA:** 4/4 README, architecture-link, and Graphify-gate tests passed.
- **Full local QA:** AEC suite passed **695/695** in **175.938 seconds**; `git diff --check` passed.
- **Mermaid parsing:** local Mermaid core parsed **12/12** graph/style structures after display labels, subgraph titles, and branch labels were normalized for headless Node. The parser retains and checks style declarations and graph edges. Rich-label browser rendering is not claimed because the local headless bundle lacks its DOMPurify browser hook.
- **Graphify state/hash/query:** the first AEC-only refresh returned `READY/CURRENT`, Graphify `0.9.126`, SHA-256 `e2412770a5a412e02524b398ec3a7518890ba1f6b22ebeeaedcac7eaa17c261f`, **2,641 nodes / 6,420 edges**, coverage **133 files / 225,742 words** at `2027-01-02T08:46:41Z`, and zero pending indexed or semantic sources. Parent membership was `CURRENT` across **46 registered roots**. A depth-1, native-budget query seeded at this record returned grounded `READY`, no truncation, and source findings for this record's `Mermaid delta` and `Verification` headings. The record is included in the required final refresh; the latest post-record-refresh hash and query are kept in the local `STATUS.md` checkpoint to avoid embedding this record's own digest in the graph source.
- **Hosted CI:** `NOT RUN`; `preview-ai` is excluded from push CI. No commit, push, or PR was requested or performed.
- **Rights:** `NO_NEW_COMPONENTS`; no third-party payload or license text was added.
- **Next action:** finish the post-record AEC Graphify refresh and focused query, then mark this task verified only if the graph is current and evidence agrees with the source.

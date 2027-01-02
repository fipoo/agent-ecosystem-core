# README Mermaid readability — 2027-01-02

- **Task:** `AEC-DIAGRAM-01`, improve the three README Mermaid views for easier reading.
- **Branch:** `preview-ai`, local only. No commit, push, PR update, or Hosted CI run.
- **Scope:** README diagrams and their AEC architecture, update-index, verification, and local task records. Runtime behavior and skill routing are unchanged.

## Mermaid delta

- **Before:** Mermaid's default text size; skill maps flowed left-to-right and stretched horizontally.
- **After:** Each of the three diagrams sets 18px text. The request flow stays top-to-bottom; both skill maps flow top-to-bottom. A restrained palette distinguishes Graphify context, AEC and external skill candidates, client control, decisions, QA, and blocked paths. Shared phase IDs and `SHARED_SHORTLIST` still connect all 43 candidates across the maps.
- **Readability trade-off:** Vertical maps are easier to scan at the larger font and may require more scrolling. Skill edges still mean conditional candidates, not automatic activation.

```mermaid
flowchart LR
    BEFORE["Default-size, horizontal skill maps"] --> AFTER["18px text, vertical maps, category colors"]
    AFTER --> CHECK["All 43 skill candidates and shared phase IDs retained"]
    CHECK --> LIMIT["Local preview only; runtime unchanged"]
```

## Verification

- Focused README structure checks: **2/2 PASS**; docs suite: **35/35 PASS**; full local suite: **694/694 PASS**, AEC run `ddcdd299c0bd4988b1202dd8e80a6137` (233.420 seconds, exit 0, cleanup complete). `git diff --check` passed.
- Final README stays within both structural character limits. Final Graphify state/hash/query are recorded in local AEC `STATUS.md` so the indexed record does not make its own Graphify revision stale.
- Mermaid CLI rendering was not available locally; Mermaid syntax has not been verified by a local renderer. Hosted CI is `NOT RUN` by request.
- **Rights:** `NO_NEW_COMPONENTS`; no external skill payload or license material changed.
- **Next action:** Review the local `preview-ai` diff. Commit, push, merge, and Hosted CI remain separate actions.

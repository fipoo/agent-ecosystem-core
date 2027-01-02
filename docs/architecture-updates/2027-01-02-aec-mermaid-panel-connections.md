# README Mermaid panel connections and colors — 2027-01-02

- **Task:** `AEC-DIAGRAM-04` (`atm_0b159dbbd04144b1`), connect the flow and skill maps and fix their rendered colors.
- **Branch/ref:** candidate on `preview-ai`, based on `d5a070a41107e28c2d3706607a4c8212ce23f56b`.
- **Scope:** README Mermaid panels, regression tests, architecture parent, update index, and this record. Runtime behavior and installed skills are unchanged.

## Root cause

A screenshot of the published README showed the previous grouped directives such as `style B1,B2,B3 ...` as extra visible nodes instead of applying their styles. GitHub's Mermaid renderer therefore left nodes in its default color. The panel arrows existed, but there was no overview connecting the separate panels. This update uses a supported `classDef` followed by `class` assignments, each on its own terminated line, and adds a dedicated connection map.

## Mermaid delta

Panel 2 shows the runtime path `P3 --> P4 --> P5 --> P6` and directs every skill-map panel `P7` through `P13` into the shared shortlist in panel 4. Dark slate arrows are 2.5px. Light category fills use dark outlines and default dark text: blue for phases, teal for Graphify, purple for AEC/work, pink for managed skills, orange for client skills, amber for decisions, green for QA, red for blockers, and gray for the former flow.

```mermaid
flowchart TB
P1["1 Before/after context"] -.-> P3["3 Graphify gate"]
P3 --> P4["4 Intent and SHARED_SHORTLIST"] --> P5["5 Work mode"] --> P6["6 QA and Graphify closeout"]
P7["7 AEC discovery/design"] --> P4
P8["8 AEC build/verify/UI"] --> P4
P9["9 AEC platform/specialist"] --> P4
P10["10 Managed planning"] --> P4
P11["11 Managed debugging/QA"] --> P4
P12["12 Managed UI/docs"] --> P4
P13["13 Client-external skills"] --> P4
```

The README retains 13 panels, 43 skill candidates, 18px diagram labels, the 14-node panel ceiling, the 1,100-character panel ceiling, and the README size bounds. Its measured size is 15,859 characters (5,954 prose characters); the largest Mermaid source is 1,059 characters. The palette's default `#333333` text contrast is at least 4.5:1 on every fill, and each category outline is at least 3:1 against its fill.

## Verification

- **Focused QA:** template/README suite passed **35/35** (AEC run `20882fb48c684771b9a0cd26378ab513`, exit 0, cleanup complete).
- **Full local QA:** AEC suite passed **695/695** in **159.097 seconds** (AEC run `333dd9c9614d44dda0ecd1dde664a2b5`, exit 0, cleanup complete); `git diff --check` passed.
- **Mermaid parsing/rendering:** Mermaid core structurally parsed **13/13** panels after headless label/subgraph normalization. The local bundle cannot sanitize rich labels because its DOMPurify hook is unavailable; published GitHub rendering remains to be checked after the requested push.
- **Graphify state/hash/query:** first post-documentation refresh returned AEC `READY/CURRENT`, Graphify `0.9.126`, SHA-256 `908281a019035e753103a501d1a14a78b573bcc7dcff0baea9ade938cd969af3`, **2,647 nodes / 6,424 edges**, coverage **134 files / 226,672 words** at `2027-01-02T11:28:11Z`, with zero pending indexed or semantic sources. Parent membership was `CURRENT` across **52 roots**, membership SHA-256 `c23e4f0a252899efad5d2c1dedd70d9a5a1ef31ab4b167eb50a5bd010ac6de54`. The depth-1 native-budget query `What caused the README Mermaid colors to fail, and which arrows connect the flow panels and skill maps?`, seeded at this record's `Root cause` and `Mermaid delta`, returned grounded `READY`, three nodes, and no truncation. Local structure fallback handled four changed documents without an external provider. The final post-record refresh/hash/query will be recorded in `STATUS.md` to avoid a self-referential digest.
- **Hosted CI:** `NOT RUN`; pushes to `preview-ai` are excluded from push CI.
- **Rights:** `NO_NEW_COMPONENTS`; no third-party payload, license text, or skill was added.
- **Next action:** complete the final post-record Graphify refresh/query and exact-diff review; then obtain commit confirmation and push only to `preview-ai` as requested.

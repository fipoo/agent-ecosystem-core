# README Mermaid style parser fix — 2027-01-02

- **Task:** `AEC-DIAGRAM-02`, fix a reported Mermaid rich-display parse error in the three README diagrams.
- **Branch/ref:** local follow-up on `preview-ai`, based on pushed commit `b925917`.
- **Scope:** README diagrams, Mermaid regression coverage, architecture parent, update index, and prior Mermaid/CI update records. AEC runtime and skill routing are unchanged.

## Cause and fix

- **Before:** Three diagrams used multiple consecutive `classDef` declarations. The reported renderer error stopped at the next class definition (`classDef graph`) after reading the previous color.
- **Reproduction:** The bundled Mermaid core reproduced the same parse error for consecutive `classDef` declarations. A single `style` statement and multiple grouped `style node1,node2 ...;` statements passed.
- **After:** All three diagrams use explicit, semicolon-terminated `style` statements with comma-separated node IDs. The palette, 18px text, flow layout, and 43 skill candidates are unchanged.

```text
Before: classDef old fill:#F1F5F9,stroke:#64748B,color:#0F172A
        classDef graph fill:#CCFBF1,stroke:#0F766E,color:#134E4A
After:  style B1,B2,B3,B4 fill:#F1F5F9,stroke:#64748B,color:#0F172A;
        style G,REFRESH,Q,REFRESH2,QUERY fill:#CCFBF1,stroke:#0F766E,color:#134E4A;
```

## Verification

- Mermaid core parsed all three extracted diagram graph/style structures after display-only labels and subgraph titles were normalized to avoid the headless Node bundle's missing DOMPurify browser hook. The grouped style statements passed for all three diagrams: 7/46, 5/30, and 8/47 style declarations/nodes. The source regression rejects `classDef`/`class` styling and requires semicolon-terminated `style` declarations.
- Documentation tests passed **35/35**; the full AEC suite passed **695/695**. `git diff --check` passed.
- **Render boundary:** The local Mermaid bundle cannot sanitize the complete rich labels in headless Node because its DOMPurify browser hook is unavailable. The style syntax that caused the reported error was reproduced and now parses; a screenshot from GitHub's rich renderer is not claimed.
- **Hosted CI:** `NOT RUN`; this candidate is on `preview-ai`, excluded from push CI. No PR was created.
- **Rights:** `NO_NEW_COMPONENTS`; no external skill payload or license material changed.
- **Next action:** Review the exact follow-up diff and verify/publish it only after the required commit confirmation. Do not open a PR or run Hosted CI without a separate request.

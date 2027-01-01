# Guided Native and Core Skill Setup — 2027-01-01

- **Task:** `AEC-SKILL-01` / `atm_fa25f107039b47f8` — offer Native AEC, Core Developer Trio, and exact-name Core Skills setup profiles.
- **Branch:** `testing-ai`, starting at `c6df8cf`.
- **Affected components:** `scripts/aec`, `scripts/setup_profiles.py`, `scripts/skill_manager.py`, `manifest.json`, setup tests, README, installation/core-skill guides, provenance audit, architecture, and AEC engineering rules.

## Current behavior

Interactive `aec setup` prompts for exactly three choices. Noninteractive setup with no mode remains Native AEC for compatibility. `--mode core-developer-trio` selects the registered Matt Pocock, Ponytail, and `verification-before-completion` sources; `--mode core-skills` accepts repeated exact registered names. Selection itself starts setup without a second confirmation. Every mode retains current client integration paths; no client is preferred.

Selected third-party names are preflighted before native setup writes for manifest registration, full pinned source revision, upstream license/rights metadata, the external store location, and client-path conflicts. Dry-run does not fetch. For an applied opt-in profile, native AEC setup runs first, then selected upstreams are staged and installed outside the AEC checkout. License files/notices are retained and the external registry tracks pins, rights, AEC-authored metadata overrides, and installed hashes. `aec-quality-assurance` remains the AEC-owned closeout owner, and frontend skills remain available conditionally.

## Mermaid delta

`ARCHITECTURE.md` now includes the setup-selection sequence: terminal prompt or noninteractive native default → one of three profiles → exact-name and rights preflight → optional pinned fetch → external storage → existing client links. Invalid selections and conflicts stop before setup writes; fetch/install failures report `PARTIAL` and completed skill names. The task flow changed, so the parent Mermaid was updated.

```mermaid
flowchart TD
    U["aec setup"] --> M{"mode supplied?"}
    M -->|terminal without mode| P["prompt 1-3"]
    M -->|noninteractive without mode| N["Native AEC"]
    M -->|native| N
    P -->|1| N
    P -->|2| T["Core Developer Trio"]
    P -->|3| S["Exact registered Core Skills"]
    M -->|core-developer-trio| T
    M -->|core-skills| S
    T --> V["Preflight names, pins, rights, paths"]
    S --> V
    V -->|invalid or conflict| X["Stop before writes"]
    V -->|valid opt-in| A["Run native AEC setup"]
    N --> A
    A -->|external selection| E["Fetch and store licensed payload outside AEC"]
    E --> L["Link current clients; report evidence or PARTIAL"]
```

## Evidence

- **Focused tests:** The earlier setup-focused AEC suite passed **19/19** in run `6d7281003a734e59bcf9c7985c3b47cc`. The final skill-source suite passed **19/19** in run `6e046e327fc548148bfde6113e4a494f`; selected setup success, offline failure/native fallback, and idempotence passed **3/3** in run `9792ea6c335e492e8928b6573c0e17bd`; root-license extraction passed **1/1** in run `482481109f164a0ca3f0edcf021578af`. The final full AEC suite passed **689/689** in run `94149507bd664dd8b0dd4a7e4e4c0c06` (180.833 seconds, exit 0, cleanup complete). The final documentation suite passed **34/34** in run `22358e376fd14751bd77bde264a8abf0`, exit 0, cleanup complete. README tests enforce the requested concise section order, and test-log retention detail lives in the installation guide.
- **Graphify closeout:** This indexed record is refreshed only after its content is final. The exact final AEC/parent hash and focused English query are recorded in the non-indexed [verification record](../VERIFICATION_RECORD.md) and the AEC task store. This avoids putting a self-referential graph hash into an indexed source.
- **Hosted CI:** `NOT RUN`; no candidate commit exists yet.
- **Rights/provenance:** No third-party skill payload or source-text excerpt is added to the repository or AEC release. The change adds source/rights metadata and minimal AEC-authored metadata field overrides; selected external payloads retain their upstream licenses outside AEC. No broad rights clearance is claimed.
- **Next action:** Finish final Graphify and task-store acceptance, then request the configured commit confirmation. Push only `testing-ai`, verify Hosted CI on the exact candidate SHA, and open a detailed PR to `main` without merging.

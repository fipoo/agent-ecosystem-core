# AEC Graphify autonomous maintenance plan

- **Status:** GFAR-00 through GFAR-07 are verified. The local AEC suite passed 611/611; final Graphify evidence is in the GFAR-07 verification record. No scheduler is installed.
- **Date:** 2026-12-30
- **Scope:** AEC coordinator, CLI, hooks, local Graphify storage, and explicitly registered project roots.
- **Owner:** AEC coordinator.
- **Rights:** `NO_NEW_COMPONENTS` for this plan. Third-party skill bodies and their licenses remain outside AEC.

## Goal

AEC should check and repair its Graphify graph locally, without an AI model or semantic API, for every explicitly registered and currently resolvable root. Every project task requires an available Graphify CLI and a selected-root query before project-flow analysis; if the CLI is missing, AEC blocks the task and does not install it automatically. Local recovery and safe same-root serialization come before any AI-assisted troubleshooting. A root is current only for the source hashes and coverage observed at its last successful check. AEC must check the selected root before project reasoning, support an explicit all-root sweep, and offer an opt-in portable schedule for periodic sweeps. It must never claim that an unregistered, unavailable, incomplete, or unchecked root is ready.

“Self-running” means AEC's deterministic CLI and locally configured triggers can do the work. It does not mean an always-on daemon, unrestricted filesystem crawl, automatic root registration, or bypass of host/client permissions. No trigger may invoke a model or provider.

## Verified baseline

- `aec graph status` is read-only; `aec graph sync` sequentially refreshes only registered roots and reconciles the parent membership index.
- The refresh stages Graphify output externally, strips semantic-provider credentials from child environments, uses Graphify's local code update and AEC's bounded deterministic document fallback, validates manifest and coverage, and clusters with `--no-label` before atomic publication.
- The current registry contains four roots: AEC, `telegram_bots`, `interview_helper`, and `learning_project`. At this plan's start all four report `READY/CURRENT`, with zero pending indexed sources and zero pending semantic documents. The parent index is `CURRENT`; it has membership links only and zero cross-shard semantic links. Aggregate allocation is 1,702,039,552 / 8,589,934,592 bytes.
- The all-root Graphify query for this plan returned `READY`, grounded `READY`, freshness `CURRENT`, depth 1 / budget 3,000, and no truncation or budget overflow. It surfaced `sync_registered_graphs()` and the registered-root-only refresh contract; source checks confirmed the implementation.
- The external AEC Graphify include list intentionally selects only two existing decision records; this new planning record is outside that allowlist. Do not widen source indexing just to index a roadmap. Final grounding checks query the current implementation and architecture sources, while the plan is checked directly as a local document.
- Known gaps: callers must run `aec graph sync` for a complete sweep; `aec graph refresh ROOT` already exists but no hook invokes it automatically for a stale selected root; a registered root with a missing shard requires explicit recovery; one parent-index or link-validation exception can escape the per-root result summary; there is no opt-in portable scheduler; and the current fallback intentionally covers only bounded supported text formats.
- Graphify `READY/CURRENT` means the index matches observed sources and coverage; it does not certify that the selected application's tests, build, service, or user journey work. For example, historical `PARTIAL` notes in `interview_helper/STATUS.md` are project content, not a stale Graphify shard.

## Operating contract

1. The registry is the authority. AEC handles only roots explicitly registered by the user or `aec setup`; it never crawls home directories or infers an unregistered project.
2. Each root owns a separate external Graphify shard. Project-specific Graphify configuration stays authoritative. Source roots may be read-only; Graphify storage stays outside them and independently writable.
3. Verify the Graphify CLI and check one selected root before project work; if the CLI is missing, stop without auto-install. `aec graph sync` checks every registered root sequentially. An optional scheduler is disabled until explicitly installed and can be removed without touching project files.
4. Run Graphify's local code update, deterministic local document extraction, cache validation, coverage validation, and `--no-label` clustering only. Never call a model/provider or silently install a skill/dependency.
5. Stage, verify, and publish atomically. Preserve the active graph and verified rollback snapshots on any failure. Do not delete unrecognized or user data to make quota checks pass.
6. Give every root a separate observed state and reason. Continue checking independent roots after one fails. Overall readiness is `READY` only when every registered root, the parent index, and every declared provenance link are current and the sweep completed within its limits. A zero-link registry is valid; it means membership-only linkage.
7. Keep query retries and root-refresh attempts separate. Graphify query recovery permits at most three retries after the initial query; test retry two and the three-retry diagnostic. Each root refresh runs once per sweep, since repeating a costly graph build after timeout or lock contention can grow runtime without evidence. Classify transient failures and name the next action; do not retry a failed root until a fresh sync. Missing/unmounted roots, permission denial, invalid registry, unsupported input, symlink escape, and quota refusal are not transient.
8. Bound native refresh work to 30 minutes per root and root processing to two hours per all-root sync. Pass the earlier deadline into every Graphify child process. Still reconcile the compact parent after the root deadline; list every unattempted root as `BLOCKED` and never return `READY` for an unfinished sweep. Check source hashes and semantic-pending state again immediately before an atomic publish.
9. On a later refresh or rollback, remove stale staging only when the exact AEC owner, project ID, and stage ID match and its owner marker is at least one hour old. Preserve recent, malformed, symlinked, and mismatched staging; report it. Refresh and rollback use the same per-root lock so a concurrent operation cannot be mistaken for an orphan.

## Proposed flow

```mermaid
flowchart TD
    U[Selected project request or explicit all-root sweep] --> R[Resolve selected root and authoritative registry]
    R --> V{Registry and external storage valid?}
    V -->|no| D[Return bounded blocker; preserve all graph data]
    V -->|yes| S{Selected root or registered roots}
    S --> C[Check source hash, shard manifest, coverage and quota]
    C -->|all current| Q[Return current state; no rebuild]
    C -->|registered and repairable| B[Run bounded local Graphify update and local semantic extraction]
    C -->|missing, inaccessible or unsafe| E[Record root-level blocker; continue independent roots]
    B --> T{Cache, manifest, coverage and resource checks pass?}
    T -->|no| F[Keep last known-good graph; clean only owned stage; emit reason]
    T -->|yes| P[Atomically publish candidate with verified rollback]
    P --> N[Reconcile parent membership index]
    Q --> N
    E --> N
    F --> N
    N --> A{Every registered root and parent current?}
    A -->|yes| READY[Report READY at observed timestamp]
    A -->|no| PARTIAL[Report per-root state and bounded next action]
```

## Root-state and recovery matrix

| Observed condition | AEC action | Readiness result |
|---|---|---|
| Registered root and shard hashes/coverage are current | Return current without unnecessary writes | Root `READY/CURRENT` |
| Registered, resolvable root has changed source files | Run native incremental refresh; use deterministic local semantic cache fallback; validate before publish | Ready only after complete validation |
| Registered, resolvable root has no shard | Build an isolated external candidate from the registered root; publish only after full validation | `READY` after verified build; otherwise `BLOCKED` |
| Shard is stale or externally changed | Verify a matching rollback snapshot; if none exists, stage a local rebuild while preserving/quarantining the observed shard | Never overwrite the only recoverable copy; block if rebuild is incomplete |
| Parent index is missing/stale | Rebuild membership from the registry only; do not copy child nodes or invent semantic links | Overall blocked until parent is current |
| Root is unmounted, missing, renamed, or unreadable | Record exact root-level reason; continue with other registered roots; do not guess a replacement path | Root blocked; overall blocked |
| Root is not registered | Do not scan or index it. Explain the explicit `aec graph register` step | Outside all-root readiness scope |
| Registry or graph metadata is malformed, symlinked, or hash-mismatched | Preserve files, return a bounded diagnostic, and require a verified snapshot or explicit rebuild path | Blocked; never repair by trusting invalid metadata |
| Graphify CLI/runtime is missing or incompatible | Report the exact tool/version problem; do not install tools during repair | Blocked |
| Semantic cache is missing for a supported text format | Extract bounded visible structure locally, save/check the Graphify cache, and validate exact source hashes | Ready only after manifest and coverage checks pass |
| Format is unsupported, unreadable, encrypted, heading-free, too large, or exceeds document/node limits | Keep it pending with the source path and precise limit; allow only an explicit project-owned exclusion or a verified local adapter | Blocked; do not silently omit or mark current |
| Source changes during detection/extraction or before publish | Discard the isolated candidate after a final manifest and semantic-pending check; preserve the active graph | Blocked; next sync retries only after the source settles |
| Same-root lock is held by another process | Coalesce or report `BUSY`; never run concurrent publication for one root | Not ready until a later check succeeds |
| Graphify process fails or times out | Capture bounded redacted diagnostics, clean only owned staging, preserve active output, classify transient vs permanent | Blocked after bounded recovery |
| Per-root/aggregate quota or free-space reserve would be breached | Stop before staging; report measured and allowed bytes; never auto-delete project data or unknown snapshots | Blocked until capacity or scope is resolved |
| Stage write, atomic replace, or rollback fails | Preserve/quarantine outputs and report the exact recovery state; no success status | Blocked |
| Process interruption or power loss leaves staging data | On the next locked refresh or rollback, clean only a one-hour-old stage with matching AEC owner, project ID, and stage ID; preserve and report ambiguous data | Continue only when quota and source readiness still validate |
| Cross-shard link is stale or lacks provenance | Keep each shard's own status separate; do not synthesize link provenance | Overall linked-query readiness blocked until revalidated |
| Source root is remote/virtual and not locally accessible | Use only a supported client-owned filesystem adapter if exposed and authorized; otherwise report unavailable | Blocked; no path or permission bypass |
| Sources change after a successful check | Next gate observes changed hashes and repairs again; never promise permanent freshness | Ready only at the recorded observation point |

## Worst-condition acceptance

- A corrupt registry, graph, manifest, lock, or snapshot cannot crash the whole sweep without a per-root/parent summary and preserved evidence.
- A missing HDD mount, read-only source, full graph volume, or revoked permission never triggers remounting, elevation, deletion, or a write inside the source project.
- One failure cannot prevent independent roots from being checked, but it prevents the aggregate from reporting `READY`.
- Duplicate hook/scheduler/manual triggers cannot publish concurrently or create unbounded retries, repeated full scans, token use, logs, or storage growth.
- Partial detection, unsupported documents, stale semantic caches, or unverified links remain visible; no false freshness stamp is written.
- Interrupts, timeouts, and failures preserve the last known-good graph or a verified rollback copy. Automatic cleanup is limited to exact-owner AEC staging older than one hour; unrecognized data is preserved.
- Provider/API environment is removed before every Graphify child process; tests must prove no model/provider call path is used. AEC skill routing may recommend advice, but is not part of runtime repair and never imports third-party skill bodies.
- Root refresh and all-root root-processing work have explicit **30-minute per-root** and **two-hour per-sweep** deadlines, in addition to source-count, source-byte, document, node, log, and storage bounds. Native child processes receive the remaining deadline. An unfinished sweep reports each remaining root as blocked and cannot be `READY`; the mandatory local parent reconciliation still runs and is reported separately.

## AEC skill review

All 16 AEC-owned `skills/*/SKILL.md` files were opened and reviewed for this task. The routing short list was `graphify`, `systematic-debugging` (third-party advice only), `aec-implementation`, and `aec-quality-assurance`; task sequencing also uses AEC architecture and governance. The external Graphify and debugging skills remain outside AEC and are not copied, rewritten, or bundled.

| AEC-owned skill | Decision for this work |
|---|---|
| `aec-architecture` | Apply failure/state/rollback design; update only if the approved implementation changes architecture. |
| `aec-career-profile` | No change; outside Graphify scope. |
| `aec-context-efficiency` | Apply bounds and avoid running a full sweep on every prompt. |
| `aec-desktop-bridge` | No change; client capability and OS interaction are not graph repair. |
| `aec-dev-environment` | Apply only for reproducible CLI/runtime/platform differences. |
| `aec-engineering-governance` | Apply task IDs, dependencies, acceptance gates, and handoff. |
| `aec-image-generation` | No change; outside scope. |
| `aec-implementation` | Apply source-first, root-cause, regression-test workflow. |
| `aec-linux-diagnostics` | Apply only if Linux mount, service, or storage evidence is needed. |
| `aec-product-requirements` | No new PRD; outcomes and acceptance are defined in this plan. |
| `aec-project-discovery` | Primary AEC guidance to resolve root, query Graphify, and distinguish registered roots. |
| `aec-quality-assurance` | Primary evidence, failure-injection, and negative acceptance workflow. |
| `aec-release-readiness` | Final completeness and no-false-ready gate. |
| `aec-security-performance` | Apply secret/network isolation, symlink, resource, quota, privacy, and performance checks. |
| `aec-skill-gap` | Do not add a new skill unless routing tests demonstrate a distinct uncovered workflow after existing skill updates. |
| `aec-uiux-browser` | No change; no user-facing UI is currently in scope. |

The algorithm belongs in the shared registry/CLI and global/project-discovery rules, with focused updates to the relevant existing skills. Do not duplicate the same detailed algorithm in all 16 skill files or load all skills for routine prompts.

## Task breakdown and gates

Each task owner is the AEC coordinator. Work is serial and each task gets a focused test, evidence, and Graphify closeout before its successor is prepared. Future items below are proposed roadmap entries; only the immediate successor is prepared in the task store at a time.

| Task | Depends on | Output | Focused acceptance test |
|---|---|---|---|
| **GFAR-00 — Audit skills, current graph behavior, and write this plan** | None | This verified plan, baseline, skill-scope map, and failure matrix | Fresh AEC Graphify query is `READY`; all-root status is recorded; all 16 AEC skill bodies are accounted for; document links/diagram and `git diff --check` pass. |
| **GFAR-01 — Harden root and aggregate readiness reporting** | GFAR-00 | Stable per-root/parent result contract for existing `graph refresh ROOT` and all-root `graph sync`; no redundant one-root alias | Unit tests prove each root result survives sibling and parent/link failures; a partial sweep cannot report `READY`; invalid/unregistered roots stay outside scope. |
| **GFAR-02 — Implement local no-provider recovery for registered roots** | GFAR-01 | Bounded per-root ensure/rebuild plus safe missing/stale/corrupt-shard recovery | Fake Graphify tests verify provider variables are removed, no network/provider call occurs, supported caches validate, and old graph/snapshot survives failed candidate publication. |
| **GFAR-03 — Add bounded automatic triggers** | GFAR-02 | Selected-root preflight repair plus opt-in portable all-root scheduling and status/remove controls | Hook tests prove one scoped repair then query, no full registry sweep per prompt, no repeated retries, disabled-by-default scheduling, and clean removal without project writes. Adapter tests cover Linux systemd, macOS launchd, and Windows Task Scheduler without installing a live schedule. |
| **GFAR-04 — Harden worst-case and recovery behavior** | GFAR-03 | Per-root/total-sweep budgets, transient classification, idempotence/coalescing, crash/stage recovery, redacted diagnostics | Fault-injection tests cover every worst-condition row, specifically retry 2, retry cap 3, timeout, source race, lock contention, quota refusal, interruption, and parent failure. |
| **GFAR-05 — Prove portability and every-root integration** | GFAR-04 | Linux plus supported macOS/Windows CLI and scheduler evidence, with explicit platform limits | Fresh/continuing fixtures, all registered roots, unregistered root, missing mount, custom storage root, read-only source, and cross-platform CI matrix match the contract. |
| **GFAR-06 — Finalize docs and AEC acceptance** | GFAR-05 | Updated architecture, rules, relevant skills, README, status, Mermaid, and verification evidence | Full local suite passes; all registered roots and parent are `READY/CURRENT`; focused Graphify query is grounded `READY`; zero pending sources; rights recorded; Hosted CI accurately marked. |
| **GFAR-07 — Enforce Graphify CLI preflight and local-first escalation** | GFAR-06 | Core rules, project-discovery guidance, README, architecture, and Mermaid require the installed CLI, fail closed when missing, and resolve safe Graphify conflicts locally before AI assistance | Contract tests verify no auto-install guidance; the missing-CLI refresh test proves no Graphify process starts; focused and full local suites pass; AEC Graphify is refreshed and the final focused query is grounded `READY`. |

GFAR-00 (`atm_159105ba58a74611`) through GFAR-07 are `VERIFIED/PASS`. GFAR-01 confirmed that `aec graph refresh ROOT` is already the one-root entry point, so it strengthened failure reporting instead of adding an alias. GFAR-02 added bounded offline rebuild for missing shards and stale shards without a verified rollback, preserving untrusted output in quarantine. GFAR-03 adds one-attempt selected-root hook repair and an explicit user-level scheduler; its focused suite passed 67/67 and no schedule is installed. GFAR-04 adds 30-minute per-root and two-hour all-root root-processing deadlines, final source checks before publication, failure classification, shared refresh/rollback locking, and one-hour exact-owner stale-stage recovery; its focused suite passed 124/124. GFAR-05 passed 153/153 focused portability/lifecycle tests, added the existing scheduler module to the exact release manifest, and verified all four roots and parent current. GFAR-06 passed the complete local suite 610/610 and two focused documentation regressions 2/2, then refreshed and queried all registered Graphify roots. GFAR-07 confirms the Graphify CLI, not a client skill, is the project-task prerequisite; it blocks without auto-install when the CLI is missing and puts safe local recovery before bounded active-session AI diagnostics. Its focused tests passed 3/3 and final docs/CLI regressions passed 36/36; the full suite passed 611/611, and the final focused Graphify query is grounded `READY`. Hash, root states, query/retry details, storage, and remaining client/Hosted CI limits are in the GFAR-07 verification record. Hosted CI remains `NOT RUN` for this uncommitted candidate.

## Out of scope and publish boundary

- This plan does not edit any external project source, register unknown projects, create semantic cross-project links, or claim continuous readiness between checks.
- No third-party skill body, skill dependency, API key, provider, or runtime service is added to AEC.
- No scheduler is enabled by this plan. Any future scheduler setup/removal is explicit and user-level.
- No commit, push, merge, publication, license change, Graphify snapshot deletion, or broad cleanup is authorized by this task.
- Hosted CI and non-Linux platform support remain unverified until they run on the exact future candidate.

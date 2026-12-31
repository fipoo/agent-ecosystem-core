# Skill routing, phase order, and context benchmarks (SRB-00–05)

- **Date:** 2026-12-31
- **Branch/ref:** testing-ai at 57fb1b21750db2641c2420936343f3514e9d4a1a; local candidate is uncommitted.
- **Scope:** Skill inventory and rights boundaries, routing accuracy, phase-aware hook output, context and latency measurement, synthetic subsystem workloads, and task-level QA.
- **Final Graphify hash and source-checked query:** recorded in the linked verification entry so this indexed update does not contain a self-referential graph hash.

## Design and behavior

AEC checks the selected root's external Graphify graph before task analysis. With a current graph, it builds a compact intent packet, scans bounded skill metadata, and matches user intent with domain boundaries and task phase. It returns up to five recommendations with component and rights-review metadata. The prompt hook renders no more than three recommendations and stays within 120 words and 6,000 characters. The active client controls whether a body loads and whether a tool or permission is active. Unavailable skills and client-owned capabilities remain ASK_CLIENT.

The routing boundaries now distinguish:
- Explicit root-cause investigation, where Matt Pocock leads, from routine Linux host or build-toolchain diagnostics.
- Reviewing code from preparing a request for another reviewer.
- Frontend source work from opening a browser or operating a desktop application.
- The smallest complete code fix, where Ponytail leads, from broader implementation.
- Task implementation from the AEC QA close that verifies every acceptance item.

The local metadata index remains a bounded cold scan. The measured 38-skill and synthetic 256-skill catalogs stay below the 300 ms route target; a cache or side index would add invalidation and storage work without evidence that it is needed. The hook is advice only. A route result is not evidence that a client loaded the skill.

~~~mermaid
flowchart TD
    U[User request] --> G[Coordinator queries selected-root Graphify]
    G -->|READY CURRENT| I[Build compact intent packet]
    G -->|Repairable stale graph| L[Run bounded local refresh and query again]
    L --> G
    G -->|Still blocked or incomplete| B[Keep grounding blocked and record the cause]
    I --> M[Read bounded skill metadata]
    M --> D[Match intent and resolve domain exclusions]
    D --> P[Order by explicit role and task phase]
    P --> R[Return at most five scoped recommendations]
    R --> H[Render at most three within hook limits]
    R --> A[Unavailable skill or capability: ASK_CLIENT]
    H --> C[Active client controls body loading and tool activation]
    C --> V[Coordinator checks canonical sources and scope]
    V --> W[Perform requested work]
    W --> Q[Run focused QA for every task]
    Q -->|Fail| W
    Q -->|Pass| F[Refresh affected Graphify sources]
    F --> X[Focused query and primary-source check]
    X -->|READY CURRENT| S[Record task, tests, graph, and next action]
    X -->|Incomplete| B
~~~

## Inventory and routing matrix

The developer-workspace catalog snapshot at this benchmark checkpoint contained 38 discoverable skills: 16 AEC-owned and 22 external. A clean source checkout does not include the external skill bodies and may expose a smaller catalog. The full skill and manifest-component inventory, routing examples, phase, rights scope, neighbor boundaries, body sizes, and existing test mapping are in AEC_SKILL_COVERAGE_LEDGER.md. It records metadata and structural counts only; external skill text is not copied into AEC.

The frozen synthetic corpus has 185 prompts:
- 96 positive cases: all 96 routed to an available expected skill.
- 82 negative cases: zero false activations.
- 16 explicit forbidden-skill checks: zero forbidden activations.
- 6 unavailable requests: all 6 returned ASK_CLIENT.
- 1 no-route prompt: returned ASK_CLIENT without recommendations.
- 9 expected-primary checks and 1 expected-order check: all passed.
- All 40 registered router-rule names are represented; the fixture also includes bilingual prompts, holdouts, and explicit cross-domain boundaries.

## Latency and rendered context

Three paired benchmark runs used 30 interleaved baseline/candidate pairs per scenario, five warmups per version, and 2,000 paired bootstrap iterations. All three used the same candidate fingerprint: fbc16a03a5119b43f4461de158fc65dd0ff50ad0c332031fad60d79b14cc9705.

| Paired run | Median p95 route latency improvement across 8 scenarios | Per-scenario range |
|---:|---:|---:|
| 1 | 30.30% | 20.84%–40.23% |
| 2 | 25.46% | 19.91%–32.89% |
| 3 | 29.54% | 21.36%–39.74% |

The primary warm-route p95 target is met on the median of scenarios in all three runs. One individual scenario fell just below 20% in run 2. Confidence intervals and every scenario's paired samples remain in the external artifact files listed below.

For paired rendered-context medians across the eight scenarios, baseline median was 1,092.5 bytes and candidate median was 855 bytes, a 21.74% decrease. Five scenarios shrank; three grew because current advice includes a missing domain skill, QA, phase or rights metadata that the baseline omitted. The mean across the eight scenario medians fell 11.78%, so the median result does not imply that every prompt is smaller.

| Scenario | Baseline bytes | Candidate bytes | Change |
|---|---:|---:|---:|
| Code review | 572 | 855 | +49.48% |
| Frontend work | 1,029 | 848 | −17.59% |
| Linux storage | 572 | 861 | +50.52% |
| Minimal fix | 1,497 | 1,599 | +6.81% |
| Mixed Indonesian | 1,322 | 855 | −35.33% |
| Frontend negative control | 1,428 | 846 | −40.76% |
| Root-cause diagnosis | 1,149 | 872 | −24.11% |
| Task close | 1,036 | 855 | −17.47% |

A separate 100-sample full run measured warm route, cold CLI, and hook stages. Cold CLI p95 was 223.33–240.50 ms across the eight prompts; its p99 maximum was 258.30 ms. The hook p95 was 50.72–55.66 ms and p99 was 52.04–57.17 ms. The hook fixture supplied a synthetic READY/CURRENT Graphify preflight; this excludes the native Graphify subprocess. Rendered hook output ranged from 76 to 118 words and 846 to 1,599 bytes, below the 120-word and 6,000-character limits.

Catalog discovery p95 on the 38-skill developer-workspace snapshot was 8.07 ms, and 57.42 ms for a synthetic 256-skill catalog. Selected-root routing ran 100 samples with one catalog opened per route at 1 root and 6,400 samples at 64 isolated roots; p95 was 8.74 ms and 8.63 ms respectively, with zero cross-root recommendations.

## Synthetic AEC-sector workloads

Each sector used 100 isolated synthetic samples. No user transcript or project source was read and no provider API was called.

| Sector | Result |
|---|---|
| Chat import, resume, backup, restore | 200 synthetic transcripts completed at 241.65 transcripts/second; p95 import 5.68 ms, resume 5.63 ms, backup 15.97 ms, restore 12.92 ms. Median store size 5,679 B; median backup 4,284 B. |
| Task-store contention | 100 two-client races: 100 successful updates, 100 revision conflicts, zero lost updates; p95 pair latency 1.62 ms; 200 reads and 100 writes. |
| Parent membership reconciliation | 1-root p95 1.96 ms and 64-root p95 19.20 ms; parent index 2,159 B and 87,705 B; 100 writes per case, zero source-root writes, zero unregistered-root scans. |
| Skill metadata edit, rename, delete | p95 rescan 0.39 ms, 0.32 ms, and 0.07 ms respectively; zero stale catalog observations; no side index used. |
| Capability negotiation | 100 synthetic local resolutions; p95 0.12 ms; zero provider API calls. This does not prove active-client capability or skill activation. |

The sectors ran sequentially in one benchmark process in 6.44 seconds; combined process peak RSS was 41,332,736 bytes. The task-store case measures two concurrent clients. Cross-sector concurrent load and per-client native token telemetry were not simulated. These limits are retained rather than inferred from the aggregate.

The first full-suite pass exposed two ResourceWarnings from temporary directories used to load HEAD baseline modules. A regression test captured both warnings. The paired benchmark now cleans those directories in a finally block; the focused test passes with no warning.

The selected-root and catalog measurements do not justify a cache. Keeping direct metadata scans avoids stale results after skill edits, disable, rename, removal, or catalog changes. No router cache or extra index was added.

## Rights, Graphify, and release boundary

- The router, benchmark, fixture, and AEC documentation are authored for AEC with no new third-party payload or dependency. The component manifest records the benchmark source as having no license grant.
- Third-party skill files and licenses stay in their external locations. The ledger records only route metadata, provenance, rights class, and structural counts.
- Native billed tokens and causal token savings are UNMEASURED. Byte counts are a text-size proxy. Live client skill loading, provider, model, effort, and worker activation remain client facts and are not inferred from configuration.
- The final local Linux full-suite result, Graphify READY/CURRENT state, parent state, focused query and task-store closeout are in docs/VERIFICATION_RECORD.md.
- Hosted CI is NOT RUN for this uncommitted candidate. No commit, push, merge, or publication occurred.
- Exact JSON samples are stored outside the checkout to avoid repository growth:
  - /home/iqbal/.local/share/ai-engineering/benchmarks/aec-srb/srb-final-final-20261231.json
  - /home/iqbal/.local/share/ai-engineering/benchmarks/aec-srb/srb-paired-final-1-20261231.json
  - /home/iqbal/.local/share/ai-engineering/benchmarks/aec-srb/srb-paired-final-2-20261231.json
  - /home/iqbal/.local/share/ai-engineering/benchmarks/aec-srb/srb-paired-final-3-20261231.json

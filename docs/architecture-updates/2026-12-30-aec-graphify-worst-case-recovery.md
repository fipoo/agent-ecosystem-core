# Graphify time bounds and interrupted-refresh recovery

- **Task:** GFAR-04 (`atm_2233789824a6465a`), depends on verified GFAR-03.
- **Ref:** `testing-ai` at `57fb1b21750db2641c2420936343f3514e9d4a1a`, with uncommitted changes; no commit or push.
- **Status:** Implementation and focused tests are complete. Final Graphify state, hash, and query are linked from the verification record.
- **Rights:** `NO_NEW_COMPONENTS`. No third-party skill, model, provider, dependency, or license material was added.
- **Hosted CI:** `NOT RUN` for this uncommitted candidate.

## Change

Every root refresh gets a 30-minute deadline and each all-root sync gets a two-hour root-processing budget. The earlier deadline is passed into native Graphify child processes. A timed-out root is classified and keeps its previous graph; sync continues other roots and records remaining roots as `BLOCKED`. Parent membership reconciliation still runs after the root budget expires. The sync reports transient versus permanent failure classes and the next action, but does not repeat an expensive root refresh inside the same sweep. The existing Graphify query recovery remains capped at three retries after the initial query.

Both incremental refresh and local rebuild recheck indexed source hashes and semantic pending state immediately before publication. A source race leaves the candidate isolated and preserves the active graph. Refresh and snapshot rollback now share the same per-root lock. A later refresh or rollback removes a staging directory only after one hour and only when its AEC owner, project ID, and stage ID match the directory name. Recent or ambiguous directories remain intact and are reported.

## Flow

```mermaid
flowchart TD
    A[Refresh one registered root or start bounded all-root sync] --> L[Acquire the root refresh lock]
    L -->|not acquired| B[Classify lock contention; preserve current graph]
    L -->|acquired| O[Remove only matching AEC staging older than one hour]
    O --> D[Run refresh within 30 minutes per root and two hours per sweep]
    D --> S[Build candidate in external Graphify storage]
    S --> V[Verify coverage, quota, manifest, and semantic state]
    V --> H[Recheck source hashes immediately before publication]
    H -->|changed, incomplete, timeout, or quota| F[Keep last known-good graph; report failure and next action]
    H -->|current| P[Atomically publish with verified rollback]
    P --> N{More registered roots within the sweep budget?}
    N -->|yes| L
    N -->|no| R[Reconcile parent membership and report any unattempted roots as BLOCKED]
```

## Verification and scope

- `tests.test_graphify_registry`: **124/124 passed** through `aec test run` (AEC run `adc3a60f85d44d4fa2897149be8c3609`, 8.920 seconds, exit 0, cleanup complete).
- Fault injection covers query retry two and retry cap three, total-sweep exhaustion, expired root deadlines, Graphify timeout, Python interruption, source mutation just before publication, exact-owner stale stage recovery, ambiguous-stage preservation, lock contention, quota refusal, independent-root continuation, parent failure, and redacted diagnostics.
- `git diff --check` and Python compilation passed.
- Final all-root Graphify status and the source-checked focused query are recorded in [the verification record](../VERIFICATION_RECORD.md#gfar-04-graphify-time-bounds-and-interrupted-refresh-recovery).
- **Next:** GFAR-05, portable CLI/scheduler fixtures and every-root integration.

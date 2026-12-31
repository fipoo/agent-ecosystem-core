# GSFI-02: Synthetic Graphify scale baseline

- **State:** Benchmark and local QA passed; the final AEC Graphify refresh/query and task-store acceptance are recorded in the verification record.
- **Branch/ref:** `testing-ai` at `57fb1b21750db2641c2420936343f3514e9d4a1a`; worktree remains uncommitted.
- **Scope:** Added a reproducible synthetic benchmark, a report-summary regression, and exact manifest entries. It creates only temporary source roots and a separate temporary Graphify store; no registered user project is scanned or changed.
- **Rights/provenance:** The benchmark script is recorded as `assistant_generated` / `generated_output_no_license_grant` in `manifest.json`. No third-party skill, source, dependency, or payload was added.

## Measured result

Graphify `0.9.126`, Linux x86_64, Python `3.14.4`; one 128-file synthetic shard with 536,205 source bytes. Each query and sync series has three samples, so p50 is reported and p95 is omitted. All selected-root queries were grounded `READY` in 3/3 samples with retry counts `[0, 0, 0]` at every scale.

| Roots | Query p50 | Unchanged full sync p50 | One-file-change full sync p50 | Aggregate allocated bytes | Peak RSS |
|---:|---:|---:|---:|---:|---:|
| 1 | 0.431 s | 1.002 s | 1.606 s | 2,158,592 | 69,640,192 B |
| 4 | 0.419 s | 3.683 s | 4.478 s | 2,871,296 | 68,272,128 B |
| 16 | 0.434 s | 15.273 s | 16.252 s | 4,612,096 | 68,530,176 B |
| 64 | 0.465 s | 76.727 s | 78.323 s | 10,711,040 | 68,284,416 B |

The 64-root initial full sync took 82.351 s. All 64 roots were `CURRENT` after the last unchanged and changed samples; the registry contained zero unrelated roots and every storage check passed. The largest fixture exercised on this host is 64 synthetic roots. This is a measured Linux synthetic envelope, not a fixed AEC limit, a production-project guarantee, or evidence for other operating systems or concurrent workloads.

Reproduce with:

```sh
python3 scripts/graphify_scale_benchmark.py
```

The full run used `aec test run --cwd . --timeout 14400 -- python3 -B scripts/graphify_scale_benchmark.py`, AEC run `135052e8b48245f79be80d1bd58057de` (exit 0, cleanup complete, stderr empty). Focused benchmark tests passed **5/5** in AEC run `59a80037505e4e3caa3e08d7507abff4`; AEC setup/update regressions passed **111/111** in run `27fcf0bb0c134607a66b8fd8df8ba9a0`. The first full-suite attempt exposed the missing exact manifest registration for the new script; after adding its inventory and provenance entry, the final suite passed **626/626** in **97.830 seconds**, AEC run `1e3418a82f7d49cfbe5307c004ec0e35` (exit 0, cleanup complete). Documentation/template regressions passed **34/34** in run `7ff86b4ce92846a6b1ab75f6bc7b6651`. Final Graphify refresh/query and task-store acceptance are recorded in [the verification record](../VERIFICATION_RECORD.md#gsfi-02-synthetic-graphify-scale-baseline-2026-12-30).

```mermaid
flowchart LR
    G[Graphify 0.9.126] --> F[Create synthetic 1/4/16/64-root fixtures]
    F --> X[Register roots in temporary external storage]
    X --> Q[Measure selected-root query x3]
    X --> U[Measure unchanged full sync x3]
    X --> C[Change one synthetic file; measure full sync x3]
    Q --> V[Verify grounded READY, retries, registry isolation, and storage]
    U --> V
    C --> V
    V --> R[Report p50, peak RSS, allocated bytes, and host envelope]
```

The final AEC Graphify status, graph hash, and focused query are linked from the verification record. This update record is itself indexed, so putting its post-refresh graph hash here would change the indexed source and immediately stale that hash.

Hosted CI is `NOT RUN`. No commit, push, merge, or publication occurred.

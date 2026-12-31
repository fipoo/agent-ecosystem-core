# Hosted CI portability and test harness repair

- **Date:** 2026-12-31
- **Branch and starting ref:** `testing-ai`, starting at `2fe66564ecf6db1bee24d1d2922f1e7f3311f218`. This follow-up is a local worktree change until its commit is approved.
- **Task:** Repair every failure exposed by the exact-head Hosted CI runs before the existing PR #3 is updated.
- **Rights:** `NO_NEW_COMPONENTS`. Git is installed only inside ephemeral Linux CI containers as a benchmark test prerequisite. Third-party skill and Graphify payloads remain external.

## Root cause and changes

Push run [#26](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52932190325) and pull-request run [#27](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52932197463) tested `2fe66564ecf6db1bee24d1d2922f1e7f3311f218`. Each run passed the two Ubuntu jobs and failed the other seven.

- Debian 13, Fedora 45, and Arch containers installed Python without Git. Three benchmark tests invoke Git to fingerprint the candidate and load the committed baseline. The workflow now installs Git with Python in each Linux container, and a workflow contract test locks that dependency and step order.
- macOS resolves temporary paths under `/var` to `/private/var`. Two cross-platform assertions compared unresolved input strings to the canonical paths correctly emitted by AEC. Expected paths now use the same canonical filesystem representation, including systemd escaping and Windows task arguments.
- Scheduler writes called `os.fchmod`, which does not exist on Windows. `tempfile.mkstemp` already supplies private POSIX file permissions; Windows uses the containing user's ACL. A regression test verifies the writer does not depend on `fchmod` and retains mode `0600` where POSIX modes are supported.
- Graphify rebuild tests passed POSIX shebang fixtures directly as Windows executables. Windows test fixtures now use `.cmd` launchers around the same Python scripts, matching the existing CLI fixture pattern. The incompatible-CLI fixture uses the same portable launcher.

The AEC runtime flow is unchanged. These changes repair CI provisioning and test portability while preserving Graphify rebuild and scheduler behavior.

```mermaid
flowchart TD
    M[Hosted portability matrix] --> L{Runner type}
    L -->|Debian, Fedora, Arch containers| D[Install Git and Python]
    L -->|Ubuntu, macOS, Windows runners| N[Use runner Git and selected Python]
    D --> T[Run the full unit and portability suite]
    N --> T
    T --> B[Benchmark reads committed baseline]
    T --> P[Portable path, scheduler, and Graphify fixtures]
    B --> A{All nine jobs pass on this exact SHA?}
    P --> A
    A -->|No| R[Keep PR candidate unready and fix the observed cause]
    R --> M
    A -->|Yes| U[Update PR #3 title and full feature summary]
```

## Local verification

- The new Linux dependency contract first failed against the old workflow in AEC run `e6564718f9f04020a70cf4c6fbf261c6` (three expected missing-package assertions), then the focused CI, scheduler, and path checks passed **19/19** in run `daaf85b753a54d3c85a7f2f1a1f76f62`.
- The focused Graphify-registry tests for an incompatible CLI, missing-shard rebuild, stale-shard recovery, and unknown-file quarantine passed **4/4** in run `6c488b56dc814ba1ad8a44ecc0928747`.
- The complete local AEC suite passed **680/680** in **163.439 seconds**, exit 0, cleanup complete (AEC run `91cdb84620604f91998817cb73d4ca66`).
- Documentation/template checks passed **34/34** after the README, architecture parent, index, and dated record were updated (AEC runs `cd21b3a41f9c4b898bf2e13e6ccdd4bc` and `984f24a3600546459ac0fa5339bb42bc`, with the latter after the final index edit). `python3 -m compileall -q scripts tests` and `git diff --check` passed.
- **Graphify:** Final affected-source refresh and focused query are recorded in the linked [verification entry](../VERIFICATION_RECORD.md); the pre-change graph is not used as final acceptance evidence.
- **Hosted CI:** Runs #26 and #27 are failed predecessor evidence. Exact-head push and PR reruns for this fix are pending a confirmed follow-up commit and push. No CI pass is claimed here.

## Review boundary

The complete candidate remains in the existing PR #3 from `testing-ai` to `main`; no merge or `main` action is part of this task. This work adds no skill payload or application dependency. The requested `MIT OR Apache-2.0` license remains a separate rights-review task.

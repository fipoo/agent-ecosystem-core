# Hosted CI portability and test harness repair

- **Date:** 2026-12-31
- **Branch lineage:** `testing-ai`; Linux checkout-order correction `6906eaf9766711ca09874ea00c255f19549f626a`, following cross-platform repair `7db1c1ea28aed5633ac50be9e034ec54ab478f1c` and skill-inventory repair `2fe66564ecf6db1bee24d1d2922f1e7f3311f218`. This record tracks the exact workspace Git-trust correction discovered by runs #30 and #31.
- **Task:** Repair every failure exposed by the exact-head Hosted CI runs before the existing PR #3 is updated.
- **Rights:** `NO_NEW_COMPONENTS`. Git is installed only inside ephemeral Linux CI containers as a benchmark test prerequisite. Third-party skill and Graphify payloads remain external.

## Root cause and changes

Push run [#26](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52932190325) and pull-request run [#27](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52932197463) tested `2fe66564ecf6db1bee24d1d2922f1e7f3311f218`. Each run passed the two Ubuntu jobs and failed the other seven.

- Runs #28 and #29 showed the first Linux fix still failed. Although Git and Python were installed in the containers, `actions/checkout` ran first, found no Git, and downloaded the source as a REST archive. The later benchmark tests could run Git but had no `.git` directory, so three tests failed at `git rev-parse HEAD` in Debian, Fedora, and Arch. The workflow now installs Git and Python before checkout; the contract test verifies package dependencies and this ordering.
- Runs #30 and #31 confirmed checkout now sees Git and creates `.git`, but the benchmark still failed at `git rev-parse HEAD` in all three Linux distributions. `actions/checkout` logs that it temporarily overrides `HOME` while adding `safe.directory`; later test steps run with the container's regular `HOME`, so the benchmark's separate Git process lacks that trust entry. The next correction adds the exact `$GITHUB_WORKSPACE` path to the test user's global safe-directory list after checkout, then runs the benchmark. The contract test locks this order.
- macOS resolves temporary paths under `/var` to `/private/var`. Two cross-platform assertions compared unresolved input strings to the canonical paths correctly emitted by AEC. Expected paths now use the same canonical filesystem representation, including systemd escaping and Windows task arguments.
- Scheduler writes called `os.fchmod`, which does not exist on Windows. `tempfile.mkstemp` already supplies private POSIX file permissions; Windows uses the containing user's ACL. A regression test verifies the writer does not depend on `fchmod` and retains mode `0600` where POSIX modes are supported.
- Graphify rebuild tests passed POSIX shebang fixtures directly as Windows executables. Windows test fixtures now use `.cmd` launchers around the same Python scripts, matching the existing CLI fixture pattern. The incompatible-CLI fixture uses the same portable launcher.

The AEC runtime flow is unchanged. These changes repair CI provisioning and test portability while preserving Graphify rebuild and scheduler behavior.

```mermaid
flowchart TD
    M[Hosted portability matrix] --> L{Runner type}
    L -->|Debian, Fedora, Arch containers| D[Install Git and Python]
    L -->|Ubuntu, macOS, Windows runners| N[Use runner Git and selected Python]
    D --> C[Checkout with Git history]
    N --> T[Run the full unit and portability suite]
    C --> S[Trust exact workspace for benchmark Git reads]
    S --> T
    T --> B[Benchmark reads committed baseline]
    T --> P[Portable path, scheduler, and Graphify fixtures]
    B --> A{All nine jobs pass on this exact SHA?}
    P --> A
    A -->|No| R[Keep PR candidate unready and fix the observed cause]
    R --> M
    A -->|Yes| U[Update PR #3 title and full feature summary]
```

## Local verification

- The Linux workflow contract first failed against the old workflow in AEC run `e6564718f9f04020a70cf4c6fbf261c6` (missing-package assertions). The current regression verifies Git/Python installation, checkout, then exact workspace trust; it passed **1/1**. The complete suite passed **680/680**, and docs/templates passed **34/34** after the final architecture update. `python3 -m compileall -q scripts tests` and `git diff --check` passed. The latest run IDs and timing are in the linked [verification entry](../VERIFICATION_RECORD.md).
- The focused Graphify-registry tests for an incompatible CLI, missing-shard rebuild, stale-shard recovery, and unknown-file quarantine passed **4/4** in run `6c488b56dc814ba1ad8a44ecc0928747`.
- The complete local AEC suite passed **680/680** in **163.439 seconds**, exit 0, cleanup complete (AEC run `91cdb84620604f91998817cb73d4ca66`).
- Documentation/template checks passed **34/34** after the README, architecture parent, index, and dated record were updated (AEC runs `cd21b3a41f9c4b898bf2e13e6ccdd4bc` and `984f24a3600546459ac0fa5339bb42bc`, with the latter after the final index edit). `python3 -m compileall -q scripts tests` and `git diff --check` passed.
- **Graphify:** Native `aec graph refresh /home/iqbal/.config/ai-engineering` published the AEC shard as `READY/CURRENT`, with **2,584 nodes / 6,451 edges**, **120 files / 216,089 words**, and zero pending indexed or semantic sources. All **4/4** registered roots and the parent index are `READY/CURRENT`; cross-shard link count is 0. Focused query `Git safe directory trust step order in Linux distribution workflow benchmark test`, seeded at `tests_test_ci_workflow_hostedciworkflowtests_test_linux_distribution_images_install_git_for_repository_benchmarks`, returned `READY` / grounded `READY`, depth 1, no truncation or budget overflow; source verification is in the linked [verification entry](../VERIFICATION_RECORD.md). The optional semantic-cache snapshot lacked exact-current entries; deterministic `aec-local-structure-v1` fallback merged the changed architecture record and the published shard remained `READY/CURRENT`. Exact final graph, parent, membership hashes, and storage accounting are recorded in the linked verification entry to avoid a self-referential hash inside this indexed source. All owner-marked rollback snapshots and the unrecognized `.aec-staging-test` remain preserved.
- **Hosted CI:** Runs [#28](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52938245410) and [#29](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52938251691) tested `7db1c1ea28aed5633ac50be9e034ec54ab478f1c`; both completed **6/9 success, 3/9 failure**. Runs [#30](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52940939843) and [#31](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52940946616) tested `6906eaf9766711ca09874ea00c255f19549f626a`; #30 completed with **5 success, 3 failure, 1 cancelled** (macOS 15), and #31 completed **6/9 success, 3/9 failure**. Both failed on Debian, Fedora, and Arch because `actions/checkout` wrote `safe.directory` under a temporary `HOME`; the later test process used the regular container `HOME`. The correction trusts only `$GITHUB_WORKSPACE` after checkout and before tests. Push run [#32](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52946761989) and PR run [#33](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52946766976) tested exact head `a6edcfe2edca5501bdd429a1358414227c8c5762`; both completed **9/9 jobs successfully**, including Debian, Fedora, Arch, macOS, Windows, and Ubuntu. PR #3 merged as `b36b4d2493986683fdd2b50b71af67852d529309`; at this record’s pre-push checkpoint, the five-file docs follow-up was outside that merge and awaiting separate exact-head checks. The full job matrices and exact refs are in the linked verification entry.

## Review boundary

The complete candidate remains in the existing PR #3 from `testing-ai` to `main`; no merge or `main` action is part of this task. This work adds no skill payload or application dependency. The requested `MIT OR Apache-2.0` license remains a separate rights-review task.

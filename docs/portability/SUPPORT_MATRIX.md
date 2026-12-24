# AEC portability support matrix

**Last reviewed 2026-12-21.** AEC remains a development preview. Support labels below apply to the exact operating system, Python version, client surface, and source revision stated in each row.

## Status meanings

- **PASS** means the current working tree passed the named check on that exact surface.
- **PARTIAL** means useful evidence exists, but the current tree or a required workflow has not been verified there.
- **FAIL** means the cited run failed. A later local fix does not change that result until the failed surface is rerun.
- **BLOCKED** means a required client or permission is unavailable for the check.
- **NOT RUN** means no execution evidence is available.

## Operating systems and Python

| Surface | Evidence | Current status |
| --- | --- | --- |
| Pop!_OS 26.04 LTS, x86_64, Python 3.14.4 | Current working tree. Final AEC run `2a4e8952eb9e44178b32c77f44f36870` passed the complete **417-test** suite in 144.581 seconds with `cleanup=complete`. This includes path, lifecycle, process cleanup, Graphify, capability, and the Windows CMD launcher source-contract test. The earlier isolated source-copy setup/uninstall smoke is recorded in run `2c83fc287db44732a535ecc53b1a3d08`. | **PASS**, scoped to these Linux checks |
| Ubuntu 22.04, Python 3.11 | Hosted CI run `48957205448` at base commit `3cb4ca9` passed. The current uncommitted tree was not run on this runner. | **PARTIAL** |
| Ubuntu 24.04, Python 3.14 | Hosted CI run `48957205448` at base commit `3cb4ca9` passed. The current uncommitted tree was not run on this runner. | **PARTIAL** |
| macOS 15, Python 3.11 | Hosted CI run `48957205448` at base commit `3cb4ca9` passed. Native setup smoke and the current uncommitted tree were not run on macOS. | **PARTIAL** |
| macOS 15 Intel, Python 3.14 | Hosted CI run `48957205448` at base commit `3cb4ca9` passed. Native setup smoke and the current uncommitted tree were not run on macOS. | **PARTIAL** |
| Windows Server 2022, Python 3.11 | Hosted CI run `48957205448` at base commit `3cb4ca9` passed, including the then-current PowerShell launcher check. The current uncommitted tree, native setup smoke, and Windows skill-link behavior were not run on Windows. The current workflow adds success and failure-exit checks for both PowerShell and CMD launchers; that workflow has not run yet. | **PARTIAL** |
| Windows Server 2025, Python 3.14 | Hosted CI run `48957205448` at base commit `3cb4ca9` passed, including the then-current PowerShell launcher check. The current uncommitted tree, native setup smoke, and Windows skill-link behavior were not run on Windows. The current workflow adds success and failure-exit checks for both PowerShell and CMD launchers; that workflow has not run yet. | **PARTIAL** |
| Debian 13 container | Hosted CI run `48957205448` at base commit `3cb4ca9` failed three process-cleanup tests. The current Linux tree includes zombie-aware process-group inspection and the regression passes locally, but this container was not rerun with that change. | **FAIL on cited revision; rerun pending** |
| Fedora 45 container | Hosted CI run `48957205448` at base commit `3cb4ca9` failed the same three process-cleanup tests. The current Linux tree includes zombie-aware process-group inspection and the regression passes locally, but this container was not rerun with that change. | **FAIL on cited revision; rerun pending** |
| Arch Linux container | Hosted CI run `48957205448` at base commit `3cb4ca9` failed the same three process-cleanup tests. The current Linux tree includes zombie-aware process-group inspection and the regression passes locally, but this container was not rerun with that change. | **FAIL on cited revision; rerun pending** |

The current Linux regression checks `/proc/<pid>/stat` for live process-group members and ignores `Z` and `X` states. If process state cannot be inspected, the result stays unknown and cleanup does not claim success. The fix is covered by the latest 417-test Linux run. The hosted distro failures remain open until those exact jobs pass on the changed source.

## Client surfaces

| Client surface | Evidence | Current status |
| --- | --- | --- |
| Codex CLI `0.179.0-alpha.5.1` on Linux | A bounded coordinator/worker/reconciliation sequence was observed in the prior Task 11 session. The latest review leaves the effective worker model and effort **UNVERIFIED**. This Task 13.11 run tested local lifecycle behavior, not fresh-session activation. | **PARTIAL** |
| VS Code Codex `0.178.0-alpha.5` on Linux | One bounded read-only worker was spawned in the prior session. Effective worker model and effort remain **UNVERIFIED**, and the full current coordinator sequence was not independently reproduced. A read-only desktop inventory found other project workspaces open, with no AEC workspace. The accessibility view exposed window chrome only, so no effective model or effort value was visible. | **PARTIAL** |
| Stable Codex CLI `0.178.0` | Native worker dispatch has not been demonstrated. AEC's local CLI setup and lifecycle tests do not prove Codex dispatch. | **BLOCKED for native worker dispatch** |
| Claude Code CLI on Linux | Claude CLI is absent from the tested profile. Static profile and path tests do not establish live activation. | **BLOCKED** |
| Codex or Claude surfaces on macOS and Windows | No fresh-session native client checks were run on those operating systems. | **NOT RUN** |
| Other clients | No AEC adapter and acceptance evidence are declared. | **NOT SUPPORTED / NOT RUN** |

AEC's source CLI can be set up independently of a live AI client. Client activation, model resolution, account access, permissions, and worker dispatch remain client-owned and require separate evidence.

## Graphify evidence for this review

- The read-only `aec graph status --json` check on 2026-12-21 reported the AEC shard `CURRENT` at SHA-256 `d381533cdf1c1fb8af41c3459a1b39fb9a5a30dc4f67f44058e4c210a669690b`, with 1,872 nodes, 4,487 edges, 75 files, and 140,405 words (coverage observed 2026-12-21T01:56:41Z). README semantic coverage is current, with no pending semantic documents.
- The parent membership index was `CURRENT` with three registered roots, SHA-256 `6e8b00c673f1a081196fe01b04ddf2d43f5d73279a74822db4fd93a18d970e9e`, and zero semantic cross-shard links. A focused coordinator-first query seeded with the three updated README concepts returned grounded `READY` at depth 1 and budget 1,400 with no truncation.
- Allocated storage was **281,800,704 B** for the AEC root (2 GiB per-root limit) and **831,139,840 B** across all three roots (8 GiB aggregate limit). The filesystem reserve was intact. A checksum-verified rollback snapshot `20261221T015548Z-d8ae39bc` was retained; no prior snapshot or source data was removed.
- No Gemini or Google API key was configured during this review. README semantic extraction used the active local agent session; no source content was sent to an external semantic provider.

## Lifecycle coverage and remaining limits

- `aec setup` is the install operation. AEC does not currently ship as a `.dmg`, `.msi`, `.deb`, or `.rpm` package.
- The current Linux tree passed setup, path override, spaces and Unicode path, update conflict, backup and rollback, skill lifecycle, and uninstall-preservation checks in the linked verification run.
- A Windows CMD launcher defect was fixed on 2026-12-20: the launcher no longer reads `%errorlevel%` inside a parenthesized `if` block. A source-contract regression passes on Linux, and the Windows CI workflow now checks successful and failing commands through both `.cmd` and `.ps1`. Native Windows execution of those new checks is still pending.
- A real AEC release upgrade was not applied. The current bundle has unresolved distribution-rights records, so `aec update` correctly refuses distribution until those records are resolved. Synthetic fixtures test the successful and rolled-back update paths.
- Restricted-permission behavior and native macOS/Windows file-system behavior were not exercised in this run.
- The core AEC CLI is documented as standard-library-only and has no dependency lockfile or requirements manifest. `pip-audit`, `safety`, and `bandit` are unavailable on this host, so no database-backed dependency scan or separate static security scan was performed. Optional renderers use host-provided dependencies.
- The latest hosted workflow is tied to base commit `3cb4ca9`, not the current dirty working tree. No CI run was triggered against unpublished local edits.

## Reproducible evidence

- [Task 13.11 verification record](../VERIFICATION_RECORD.md#task-1311-portable-support-matrix-and-linux-lifecycle-verification-2026-12-19)
- [Focused portability tests](../../tests/test_paths.py), [Windows launcher contract test](../../tests/test_windows_launchers.py), [AEC lifecycle tests](../../tests/test_aec.py), [process cleanup tests](../../tests/test_test_runner.py), and [Graphify registry tests](../../tests/test_graphify_registry.py)
- [Declared hosted CI matrix](../../.github/workflows/ci.yml)
- [Historical hosted run 48957205448](https://github.com/fipoo/agent-ecosystem-core/actions/runs/48957205448)
- [macOS isolated smoke procedure](MACOS_SMOKE_TEST.md)
- [Task 13 plan and acceptance criteria](../superpowers/plans/2026-12-18-aec-portable-cross-platform-bridge.md)

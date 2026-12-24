# AEC portability support matrix

**Last reviewed 2026-12-24.** AEC remains a development preview. Support labels below apply to the exact operating system, Python version, client surface, and source revision stated in each row.

## Status meanings

- **PASS** means the current working tree passed the named check on that exact surface.
- **PARTIAL** means useful evidence exists, but the current tree or a required workflow has not been verified there.
- **FAIL** means the cited run failed. A later local fix does not change that result until the failed surface is rerun.
- **BLOCKED** means a required client or permission is unavailable for the check.
- **NOT RUN** means no execution evidence is available.

## Operating systems and Python

| Surface | Evidence | Current status |
| --- | --- | --- |
| Pop!_OS 26.04 LTS, x86_64, Python 3.14.4 | AEC run `535197eda6da4c8282e65997b82f2e8c` passed **438/438** tests in 88.883 seconds with `cleanup=complete` from a clean Git archive with the current local patch applied. This avoids ignored local skill files. It is Linux evidence for the unpublished patch, not hosted matrix evidence. | **PASS**, scoped to this clean-source Linux run |
| Ubuntu 22.04, Python 3.11 | Hosted CI run [#9](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342), commit `df41aeaf41c8d8ed463cb4eaf93902fc204af3b1`, ran 436 tests and failed with 34 failures and 47 errors. The current patch fixes the observed missing skill-root iteration path locally; this Python 3.11 job has not rerun. | **FAIL on cited revision; current patch not rerun** |
| Ubuntu 24.04, Python 3.14 | Hosted CI run [#9](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342), same commit, ran 436 tests and failed with two failures and three errors. The clean-source local patch passed 438 tests on Pop!_OS / Python 3.14.4. | **FAIL on cited revision; current patch not rerun** |
| macOS 15, Python 3.11 | Hosted CI run [#9](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342), same commit, was cancelled before test steps. | **PARTIAL** |
| macOS 15 Intel, Python 3.14 | Hosted CI run [#9](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342), same commit, ran 436 tests and failed with 22 failures and eight errors. Current path-fixture corrections have only been checked on Linux. | **FAIL on cited revision; current patch not rerun** |
| Windows Server 2022, Python 3.11 | Hosted CI run [#9](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342), same commit, ran 436 tests and failed with 68 failures and 47 errors. The test step failed, so launcher checks were skipped. Current path-fixture corrections have only been checked on Linux. | **FAIL on cited revision; current patch not rerun** |
| Windows Server 2025, Python 3.14 | Hosted CI run [#9](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342), same commit, ran 436 tests and failed with 37 failures and nine errors. The test step failed, so launcher checks were skipped. Current path-fixture corrections have only been checked on Linux. | **FAIL on cited revision; current patch not rerun** |
| Debian 13 container | Hosted CI run [#9](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342), same commit, ran 436 tests and failed with two failures and five errors. The process probe test now uses `/proc` when available instead of requiring `ps`; the container has not rerun with this patch. | **FAIL on cited revision; current patch not rerun** |
| Fedora 45 container | Hosted CI run [#9](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342), same commit, ran 436 tests and failed with two failures and five errors. The container has not rerun with this patch. | **FAIL on cited revision; current patch not rerun** |
| Arch Linux container | Hosted CI run [#9](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342), same commit, ran 436 tests and failed with two failures and three errors. The container has not rerun with this patch. | **FAIL on cited revision; current patch not rerun** |

The test process probe reads `/proc/<pid>/stat` where available and falls back to `ps` on systems without `/proc`; it ignores zombie/dead states. The latest clean-source Linux run passed all 438 tests. Hosted run #9 remains red on its exact pushed revision; the unpublished patch needs a new hosted matrix before its macOS, Windows, and Linux-distribution claims can be promoted.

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

- The `aec graph status --json` check on 2026-12-24 reported the AEC shard `READY` and `CURRENT` at SHA-256 `816b621ffce8d5c6262ee883e43c356ade3956c153582a6bdeb62f2dd259161c`, with 1,849 nodes, 4,472 edges, 75 files, and 142,433 words. README semantic coverage is current, with no pending semantic documents.
- The parent membership index was `CURRENT` with three registered roots and zero semantic cross-shard links. A focused coordinator-first query seeded with the hosted-run, clean-source-test, and CI-gate README concepts returned grounded `READY` at depth 1 and budget 900, with 4 nodes and 3 edges and no truncation.
- Allocated storage was **330,420,224 B** for the AEC root (2 GiB per-root limit) and **922,603,520 B** across all three roots (8 GiB aggregate limit). The 10 GiB filesystem reserve was intact. Checksum-verified rollback snapshot `20261224T061021Z-874b463f` was retained; deduplication reclaimed 79,884,288 B without deleting logical graph files.
- README semantic extraction used the active local agent session; no source content was sent to an external semantic provider.

## Lifecycle coverage and remaining limits

- `aec setup` is the install operation. AEC does not currently ship as a `.dmg`, `.msi`, `.deb`, or `.rpm` package.
- The current Linux tree passed setup, path override, spaces and Unicode path, update conflict, backup and rollback, skill lifecycle, and uninstall-preservation checks in the linked verification run.
- A Windows CMD launcher defect was fixed on 2026-12-20: the launcher no longer reads `%errorlevel%` inside a parenthesized `if` block. A source-contract regression passes on Linux, and the Windows CI workflow now checks successful and failing commands through both `.cmd` and `.ps1`. Native Windows execution of those new checks is still pending.
- A real AEC release upgrade was not applied. The current bundle has unresolved distribution-rights records, so `aec update` correctly refuses distribution until those records are resolved. Synthetic fixtures test the successful and rolled-back update paths.
- Restricted-permission behavior and native macOS/Windows file-system behavior were not exercised in this run.
- The core AEC CLI is documented as standard-library-only and has no dependency lockfile or requirements manifest. `pip-audit`, `safety`, and `bandit` are unavailable on this host, so no database-backed dependency scan or separate static security scan was performed. Optional renderers use host-provided dependencies.
- Hosted run #9 is tied to pushed commit `df41aeaf41c8d8ed463cb4eaf93902fc204af3b1`; eight jobs failed and one macOS job was cancelled. The current patch is local and has no hosted result yet.

## Reproducible evidence

- [Task 13.11 verification record](../VERIFICATION_RECORD.md#task-1311-portable-support-matrix-and-linux-lifecycle-verification-2026-12-19)
- [Focused portability tests](../../tests/test_paths.py), [Windows launcher contract test](../../tests/test_windows_launchers.py), [AEC lifecycle tests](../../tests/test_aec.py), [process cleanup tests](../../tests/test_test_runner.py), and [Graphify registry tests](../../tests/test_graphify_registry.py)
- [Declared hosted CI matrix](../../.github/workflows/ci.yml)
- [Hosted run #9 for pushed main](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342)
- [Historical hosted run 48957205448](https://github.com/fipoo/agent-ecosystem-core/actions/runs/48957205448)
- [macOS isolated smoke procedure](MACOS_SMOKE_TEST.md)
- [Task 13 plan and acceptance criteria](../superpowers/plans/2026-12-18-aec-portable-cross-platform-bridge.md)

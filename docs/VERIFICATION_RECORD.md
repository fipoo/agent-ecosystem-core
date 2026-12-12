# AEC development and third-party verification record

This record keeps AEC-authored development evidence separate from checks on third-party skills. Update both sections when a release changes either group. A passing AEC test suite is not proof of third-party provenance, upstream behavior, or license clearance.

## Verification cycle: 2026-12-11 — README skill recommendations

Environment: Linux, Python 3.14.4. Scope: a README recommendation profile based on the existing local inventory and provenance audit; no skill payload or installer behavior changed.

### AEC development verification

- README now separates confirmed AEC first-party skills, optional traceable third-party groups, external CLI/Graphify skills, and the 11 unresolved AEC-named entries. It clarifies that recommendations do not auto-install, and that `aec setup` currently links all bundled `SKILL.md` folders.
- Recommendation names and source/pin caveats were checked against `docs/skill-provenance-audit.md` and the local `aec skill list` inventory. No additional upstream provenance or license research was performed in this cycle.
- Markdown relative-link test — **PASS**, 1 test. `git diff --check` — **PASS**.
- No skill was installed or updated. Graphify was **NOT RUN** because this was a Markdown-only change and its AEC graph is code-only.

### Third-party verification

- No third-party content was fetched or modified. Upstream revision/license status was **NOT RUN** beyond the already recorded audit; the README points readers to that audit and keeps unresolved items out of its recommended profile.

## Verification cycle: 2026-12-11 — recommended Mac skill batch

Environment: Linux, Python 3.14.4. Scope: add a reproducible builder and Mac instructions for an optional 19-skill third-party bundle. The bundle is generated outside the AEC repository when the user runs it on macOS.

### AEC development verification

- Added `scripts/build_recommended_skill_bundle.py` to fetch the 5 audited upstream repositories into temporary checkouts, assemble the 19 selected skill folders into a stable user-selected bundle, retain/copy upstream license notices, record requested refs and resolved commits, and preserve the previous generated bundle on refresh.
- Added the exact macOS builder, `skill add-all --dry-run`, apply, check, and refresh/update commands to README and `docs/INSTALLATION.md`.
- Python compilation, helper `--help`, AEC `skill add-all --help`, and `git diff --check` — **PASS**. No installation or source-fetch run was performed in this environment.
- External Graphify code-only incremental extraction and recluster — **PASS**, 428 nodes, 849 edges, 14 communities. It skipped 23 Markdown files by configuration. A focused query found `build()` in the new helper and `manage_all()` in AEC; both claims were checked against source. Graph output remains in external AEC storage.

### Third-party verification

- The bundle source list and audited pins were checked against `docs/skill-provenance-audit.md`. Upstream repos were **NOT FETCHED** and the assembled Mac bundle was **NOT RUN** here; successful network access, current upstream refs, notices, and Mac installation remain unverified until the documented Mac commands are run. The two mutable `main` refs resolve dynamically and are recorded by the builder at build time.

## Verification cycle: 2026-12-11 — Linux recommended bundle handoff

Environment: active Linux master at `/home/iqbal/.config/ai-engineering`, branch `main`, starting commit `ff950b3c1dec30881f633c1b34190cf3ab2ca43f`, Linux `7.2.15-76070215-generic-x86_64`, Python 3.14.4. The Mac checkout/diff was not available in this Linux session; the source-comparison changes in this cycle were implemented from the user's detailed requirements, not from a line-by-line Mac checkout diff. No commit was made.

### AEC development verification

- Before edits, `git status --short` and the six-file `git diff` were clean; only local `main`/`origin/main` at `ff950b3` was present. The Mac source revision remains unavailable for direct comparison.
- Added explicit Matt Pocock alias handling (`diagnosing-bugs` → `mattpocock-diagnosing-bugs`), strict one-name frontmatter validation, missing-H1 insertion after frontmatter, and structured `name`/`h1` adaptation records in the bundle JSON and `SOURCES.md`. The builder retains skill-level license/NOTICE files or copies missing repository-root notices. Added regression coverage for alias acceptance, unexpected/duplicate names, H1 insertion/workflow preservation/idempotence, existing H1 preservation, and license/NOTICE handling.
- Linux tests: focused builder regressions — **PASS**, 6 tests, exit 0. Final `python3 -m unittest discover -s tests -p 'test_*.py' -q` — **PASS**, 102 tests, exit 0, 109.115 seconds.
- Profile was already set up. `python3 scripts/aec doctor` — **PASS**, exit 0, `problems: []`, 32 AEC skill links. Setup was not rerun.
- `python3 scripts/aec skill list` — **PASS**, exit 0, 34 entries; all 19 recommended names were already present in the Linux profile. `python3 scripts/aec skill check` — **PASS**, exit 0, `HEALTHY`, 34/34 format checks, 32/32 managed integrity checks clean, zero issues; activation remains unchecked by that command.
- `git diff --check` — **PASS**, exit 0. No skill payload was installed or overwritten; all six recommended name/path collisions were already managed, so a new `add-all` apply was not appropriate.
- Fresh-session activation — **NOT RUN**: `codex exec --ephemeral --sandbox read-only ...` and the workspace-write retry both exited 1 during app-server initialization with `Read-only file system`. This environment did not provide a usable new Codex session.
- External AEC Graphify code-only incremental refresh/recluster — **PASS**, graph stored outside the repo at `~/.local/share/ai-engineering/graphs/6931ddd7c90872592882a1adec27a559f7505cfba7b5f96e6cf975e16da2553e/graphify-out`, 440 nodes, 876 edges, 26 communities. It skipped 23 Markdown documents per its code-only scope. A focused query surfaced `adapt_skill_markdown()`, `copy_upstream_notices()`, `_frontmatter_name_line()`, and their regression tests; claims were checked against source.

### Third-party verification

- The Linux builder fetch command exited 2 before creating the bundle: Git could not resolve `github.com` while cloning `obra/superpowers` (`Could not resolve host`). The user-provided anti-slop and taste-skill SHAs are now pinned in the builder, but no Linux fetch resolved/verified their payloads; no `SOURCES.md` was generated.
- `python3 scripts/aec skill add-all "$HOME/.local/share/ai-engineering/skill-sources/recommended-profile" --dry-run` exited 2 because that bundle directory does not exist. No add or update was applied. The currently installed Linux copies pass local integrity/format checks; this does not verify upstream equivalence, semantic behavior, resolved commits for old mutable refs, or license clearance.

## Verification cycle: 2026-12-11 — skill lifecycle guide

Environment: Linux, Python 3.14.4. Scope: documented commands and recovery steps for adding, updating, batch updating, and removing skills.

### AEC development verification

- `docs/INSTALLATION.md` now documents local/GitHub source requirements, dry-runs, `add-all`, saved-source `update` and `update-all`, built-in skill release updates, immediate remove behavior, local-edit `--force` boundaries, backups, batch failure statuses, and post-operation checks.
- Compared each documented command and status against `scripts/aec`, `scripts/skill_manager.py`, and `scripts/skill_sources.py`; CLI help for `skill`, `add`, `update`, `add-all`, `update-all`, and `remove` — **PASS**.
- Markdown relative-link test — **PASS**, 1 test. `git diff --check` — **PASS**.
- No skill was installed, updated, or removed from the active user profile while preparing this documentation.
- Graphify — **NOT RUN**; the existing graph is code-only and excludes Markdown documentation.

### Third-party verification

- No third-party skill content was fetched, changed, removed, or behavior-tested. Provenance and license verification were **NOT RUN**; the new guide explicitly directs readers to the provenance audit rather than treating installation as license clearance.

## Verification cycle: 2026-12-11 — installation and failure guide

Environment: Linux, Python 3.14.4. Scope: source-based install/setup instructions and failure triage in `docs/INSTALLATION.md` and README.

### AEC development verification

- README now distinguishes the passing hosted CI matrix from release readiness and links to a full installation guide.
- Manually checked platform commands, setup side effects, path defaults, error conditions, and exit behavior against `scripts/aec`, `scripts/paths.py`, the tested launchers, and the current CI workflow.
- Isolated `aec setup --dry-run` with temporary state/client paths — **PASS**; printed the expected paths and `dry_run: true`. No test-profile directories or normal user profile paths were written.
- CLI help and setup help — **PASS**.
- `python3 -m unittest -q tests.test_templates.TemplateTests.test_markdown_relative_links_resolve` — **PASS**, 1 test. `git diff --check` — **PASS**.
- Graphify was **NOT RUN**: its existing AEC graph is code-only and excludes the Markdown files changed in this documentation-only cycle.

### Third-party verification

- No third-party skill contents or source/license records changed. Third-party behavior and licensing checks were **NOT RUN**; the guide explicitly leaves those claims to the provenance audit and separate verification record.

## Verification cycle: 2026-12-11 — hosted cross-platform rerun

Environment: GitHub Actions run `48734804532`, commit `a368116baa850f22f11c6d1d820e382a8f914905`. Scope: the cross-platform portability correction.

### AEC development verification

- Hosted matrix — **PASS**, 9/9 jobs. Ubuntu 22.04/Python 3.11; Ubuntu 24.04/Python 3.14; macOS 15/Python 3.11; macOS 15 Intel/Python 3.14; Windows 2022/Python 3.11; Windows 2025/Python 3.14; Debian 13; Fedora 45; and Arch Linux.
- Every job completed the unit/portability suite, Python compilation, and CLI version check. Both Windows jobs also passed the PowerShell launcher check.
- This verifies the committed test/setup flows in the listed GitHub runner environments. It does not cover every Linux distribution, every machine configuration, or a user's existing client profile and permissions.

### Third-party verification

- No third-party skill contents, upstream sources, or licenses were changed or separately audited in this CI run. Third-party provenance and redistribution status remain governed by the [provenance audit](skill-provenance-audit.md) and earlier verification entries.

## Verification cycle: 2026-12-11 — cross-platform path and archive fixes

Environment: Linux, Python 3.14.4 for local checks. CI evidence came from GitHub Actions run `48731720040` on commit `780b261`. Scope: failures on macOS 15, macOS Intel, Windows 2022, and Windows 2025.

### AEC development verification

**Root causes from hosted logs:** macOS exposed `/var` versus `/private/var` path aliases; Windows exposed long versus 8.3 short path names. Tests compared these spellings as raw strings even though AEC resolves paths. Windows also wrote backslash-separated managed-file keys, while skill inventory parsed only `/`, and rapid uninstall runs could collide because archive names had one-second precision. Quality fixture hashes used un-resolved paths, so they did not match AEC's resolved evidence paths on macOS/Windows.

**Changes:** tests compare canonical resolved paths; managed-file baselines are written with portable `/` separators and readers normalize legacy `\` keys; uninstall archive names include a sub-second suffix.

**Evidence:**

- GitHub Actions run `48731720040` at `780b261` — all 5 Linux jobs **PASS**; both macOS jobs and both Windows jobs **FAIL** before this correction. The complete logs for each failing job were reviewed.
- Focused local regression checks after the final patch — **PASS**, 4 tests covering legacy manifest reads, update migration, skill integrity, and quality evidence.
- `python3 -m unittest discover -s tests -p 'test_*.py' -q` — **PASS**, 96 tests, exit 0 (93.225 seconds, Linux/Python 3.14.4).
- `python3 -m compileall -q scripts tests`, `python3 scripts/aec version`, and `git diff --check` — **PASS**; CLI reports AEC 1.0.0.
- External code-only Graphify incremental refresh — **PASS**, 422 nodes and 845 edges. Focused query located manifest creation/update and path-related test sources; claims were checked against the source.
- At this entry's time, the hosted rerun was **NOT RUN**; the subsequent verification cycle above records the successful rerun on commit `a368116`.

### Third-party verification

- No third-party skill files, sources, or license records changed. Third-party checks were **NOT RUN** because this change concerns AEC path handling, test fixtures, and archive naming.

## Verification cycle: 2026-12-11 — generated architecture renders excluded

Environment: Linux. Scope: repository tracking policy for `images-render/`; the user reported that the generated visuals had already reached `origin/main`.

### AEC development verification

**Changed repository behavior:** rendered PNG/GIF/SVG architecture visuals are local review outputs. The renderer scripts and source documentation remain in Git; `/images-render/` is ignored, and architecture documentation no longer depends on those local outputs being present in a fresh clone.

**Evidence:**

- Before cleanup, commit `cb49c45` tracked 30 files in `images-render/` totaling 14,091,592 bytes.
- `git rm --cached -r images-render` — **PASS**, stages removal from the next commit while retaining local render files.
- `.gitignore` and `git check-ignore` — **PASS**, generated render directory is excluded from future untracked additions.
- `AGENTS.md`, `ARCHITECTURE.md`, and `docs/GITHUB_REPOSITORY.md` — **PASS**, instructions and GitHub preview guidance now match the local-only render policy.
- Unit tests — **NOT RUN**, this change only affects Git tracking and documentation. `git diff --check` is the final whitespace check.
- The old pushed commit remains in Git history. This cleanup does not rewrite history or remove the earlier objects from GitHub.

### Third-party verification

- No third-party skills, sources, or license records changed. Third-party checks were **NOT RUN** because the change concerns generated AEC visuals and repository documentation only.

## Verification cycle: 2026-12-11 — clean-checkout skill test

Environment: Linux, Python 3.14.4. Scope: GitHub Actions failure in `tests/test_templates.py`; no application or third-party skill behavior changed.

### AEC development verification

**Changed test behavior:** `test_bundled_skill_manifests_have_required_format_and_scope_fields` checks that AEC-named skills declared in `manifest.json` match the bundled `skills/aec-*/SKILL.md` files. It no longer reads `installation/skills.json`, which is ignored per-user installation state, or requires optional third-party skill files to exist in a clean source checkout.

**Evidence:**

- `python3 -m unittest discover -s tests -p 'test_templates.py' -v` — **PASS**, 15 tests.
- Full test suite from a clean `git archive HEAD` snapshot, with the modified test copied in — **PASS**, 95 tests, exit 0 (36.126 seconds). The snapshot did not contain `installation/skills.json`.
- Python source compilation and `python3 scripts/aec version` — **PASS**, CLI reports AEC 1.0.0.
- `git diff --check` — **PASS**.
- External code-only Graphify incremental update — **PASS**, 420 nodes and 843 edges. A focused query located the updated test at `tests/test_templates.py`; the graph remains outside the repository.
- Hosted GitHub Actions rerun and native Python 3.11 verification — **NOT RUN** after this local change. The screenshot showed the Python 3.11 job failing on the missing local-state file before the correction.

### Third-party verification

- No third-party skill files, sources, or license records changed. The regression test deliberately does not require optional third-party additions or their per-user installation registry to be present in the source checkout.
- Third-party provenance, licenses, and runtime behavior were **NOT RUN** in this test-fix cycle; see the existing [provenance audit](skill-provenance-audit.md).

## Verification cycle: 2026-12-11

Environment: Linux, Python 3.14.4. Scope: `rights_handling` classification in the skill inventory/catalog, its regression coverage, and current skill installation checks.

### AEC development verification

**Changed AEC behavior:** `scripts/skill_manager.py` labels only `aec-career-profile` and `aec-context-efficiency` as `aec_first_party_focus`; all other listed skills default to `third_party_handling`. The generated skill catalog displays this separate from operational origin/lifecycle fields.

**Evidence:**

- `python3 -m unittest discover -s tests -p 'test_*.py' -q` — **PASS**, 95 tests, exit 0. Includes a regression check that the two named skills alone are in the first-party focus set, plus checks for AEC-managed additions, generated catalog output, and discovered external skills.
- `python3 scripts/aec doctor` — **PASS**, `problems: []`; 32 central skills and 32/32 client links reported.
- `python3 scripts/aec skill check` — **PASS**, `HEALTHY`, 34/34 format checks, 32/32 AEC-managed integrity checks clean, zero drift, zero issues.
- `python3 scripts/aec skill list` — **PASS**, 34 total: 2 `aec_first_party_focus`, 30 third-party-handled skills managed in AEC, and 2 third-party-handled skills discovered externally.
- Generated `reports/SKILLS_CATALOG.md` — **PASS**, 34 rows with the `Rights handling` column and a 2/32 first-party/third-party split.
- External code-only Graphify update — **PASS**, 420 nodes and 843 edges. Focused query found `inventory()`, `_rights_handling()`, and the classification regression test; graph findings were checked against those source files. Markdown policy and license records are outside this code-only graph.
- Verification-record consistency — **PASS**, separate development and third-party sections and README link resolved; a fresh `doctor`, `skill check`, and `skill list` matched the recorded status and 2/30/2 operational split.

**Limits:** The 95 tests are AEC project tests, not a proof that every AEC workflow skill is semantically effective. The two AEC focus skills were not edited in this cycle. Native macOS/Windows execution and fresh-session skill activation were not checked in this cycle.

### Third-party verification

**Handling inventory:** 32 skills are classified for third-party handling: 21 have traceable upstream sources and 11 have unresolved author/source provenance. Of these, 19 traceable and 11 unresolved skills are centrally managed by AEC; two traceable skills (`cli-hub-meta-skill` and `graphify`) are discovered externally and are not managed by AEC.

**Evidence and limits:**

- The AEC skill-format check passed for the third-party skills in the 34-skill inventory. The local managed-file integrity check covered **30 centrally managed third-party skills** and reported them clean. It confirms the local copy against AEC's baseline; it does not prove equivalence to upstream or license compliance.
- The two externally discovered third-party skills are format-checked but have no AEC-managed integrity baseline. Their contents remain outside AEC's update/remove lifecycle.
- Upstream and repository-level license/source evidence for the 21 traceable skills is listed in [the provenance audit](skill-provenance-audit.md). Mutable branch sources and repository-level license declarations still require review at the exact revision and included file level before redistribution.
- The 11 unresolved skills remain **not cleared for publication** until provenance and license are evidenced. Their third-party label is the user's conservative management rule, not a verified claim about their actual author.
- No isolated semantic or fresh-client activation test was run for each third-party skill. Do not report third-party behavior or release rights as fully verified.

## Recording rule for future cycles

For every AEC change, record AEC development tests and outcomes under the first section. Separately record third-party source/revision checks, notices/licenses, local integrity, behavioral checks, and unresolved items under the second section. Mark each check `PASS`, `FAIL`, `BLOCKED`, or `NOT RUN`; state the exact scope. Do not combine these into one green status when one class is incomplete.

## Verification cycle: 2026-12-12 — recommended third-party source additions

Environment: Linux, Python 3.14.4. Scope: optional bundle source definitions and their recommendation, installation, and provenance documentation. The 34-entry installed/discovered inventory snapshot was not changed.

### AEC development verification

- Static builder-definition check — **PASS**: the source list resolves to 21 unique skill names across seven unique repositories; each newly added skill path and pinned revision is present.
- Python syntax compilation and `git diff --check` — **PASS**.
- Bundle build, download, and installation — **NOT RUN**. The GitHub source fetch required by the builder was not attempted in this cycle; the environment's GitHub DNS/network restriction was observed in the previous bundle-build attempt. No client profile was changed.

### Third-party verification

- Added pinned source references for `morluto/rea` (`a0c65f23dec85c1091c374f54ffb051d892b02a2`) and `nextlevelbuilder/ui-ux-pro-max-skill` (`a3cceff753ff78e86908584bf1c36e4fbfb4365b`) to the optional bundle. Source and license metadata were taken from the previously reviewed upstream records documented in the provenance audit; this cycle did not refetch upstream files.
- UI/UX Pro Max's upstream license and included font/icon metadata are preserved/documented as provenance; this is **not** a legal review of every record or use. REA instructions do not install its MCP server or analysis engines.
- Fresh upstream equivalence, skill behavior, installation, and license clearance — **NOT RUN** in this cycle. No third-party skill payload was fetched or copied into the source tree.

## Verification cycle: 2026-12-12 — `aec test run` cross-platform coverage

Environment: Linux, Python 3.14.4. Scope: runner cleanup behavior and platform-specific regression coverage.

### AEC development verification

- `python3 -m unittest tests.test_test_runner tests.test_skill_sources -v`, launched through `aec test run` with isolated AEC state — **PASS**, 26 tests. This includes runner cleanup tests (9/9), the Windows Job Object descendant-cleanup path in the shared regression, and the QA/browser lifecycle policy checks.
- `python3 -m unittest discover -s tests -p 'test_*.py' -q`, launched through `aec test run` with the suite's own state isolation preserved — **PASS**, 113 tests.
- Cleanup evidence from the outer test runs — **PASS**; both run records reported `cleanup=complete`.
- Updated descendant checks to avoid Linux-only `/proc` assumptions: POSIX checks use `ps`, and Windows checks use `OpenProcess`/`WaitForSingleObject`. **Native macOS and Windows runs for this uncommitted feature remain NOT RUN.** The existing GitHub Actions matrix covers macOS and Windows, but it has not run against this local source state. Do not claim cross-platform release readiness until those native matrix jobs pass.
- `git diff --check` and `python3 -m compileall -q scripts tests` — **PASS** after the cross-platform test edit.

### Third-party verification

- No third-party skill payload or upstream source was changed in this verification cycle. Third-party behavior and license checks — **NOT RUN**; see the [provenance audit](skill-provenance-audit.md).

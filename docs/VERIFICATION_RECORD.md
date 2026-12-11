# AEC development and third-party verification record

This record keeps AEC-authored development evidence separate from checks on third-party skills. Update both sections when a release changes either group. A passing AEC test suite is not proof of third-party provenance, upstream behavior, or license clearance.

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
- Hosted macOS/Windows rerun after this correction — **NOT RUN**. Native cross-platform green status is not claimed yet.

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

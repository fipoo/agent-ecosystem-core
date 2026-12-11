# AEC development and third-party verification record

This record keeps AEC-authored development evidence separate from checks on third-party skills. Update both sections when a release changes either group. A passing AEC test suite is not proof of third-party provenance, upstream behavior, or license clearance.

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

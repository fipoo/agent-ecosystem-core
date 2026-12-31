# AEC third-party skill isolation — 2026-12-30

## Outcome

AEC no longer stores third-party skill payloads under its source checkout. The 19 `local_external` payloads live in the platform user-data location `ai-engineering/third-party-skills`; the migration preserved 1,736 files / 37,125,600 bytes. All 57 `.agents`, Codex, and Claude skill links resolve to those external copies. The saved migration evidence is `/home/iqbal/.local/state/ai-engineering/third-party-skills-migration.json`.

`manifest.json` retains only third-party provenance and rights metadata. It does not contain the referenced skill bodies, and external payloads stay outside AEC release/update inventories. `aec setup` sources only AEC-owned bundle and local-only skills. `aec skill add/update/remove` stores separately managed payloads and backups in external user data, while client profiles link to those copies. The external storage override rejects paths inside the AEC checkout.

## Mermaid delta

The system context diagram now shows third-party skill bodies and their upstream licenses in an external per-user data boundary. The skill lifecycle diagram writes and backs up managed skill copies outside the checkout; client profile links point to that external location. The coordinator's Graphify-first routing flow is unchanged.

## Evidence

- **Focused tests:** 11/11 passed, exit 0, AEC run `a6e95e534da14ed5b59a6dc4ea0b39cf`, cleanup complete. Coverage includes setup and release exclusion, source-tree rejection, external add/routing, client links, and batch rollback/recovery.
- **Live inventory:** 19/19 external payloads present; zero matching payload directories inside the AEC checkout; 1,736 files / 37,125,600 bytes; all 57 client links resolve to the external store. `aec skill check` returned `HEALTHY`, zero issues, and zero third-party payloads in the AEC tree. Focused route selected `antislop` from `/home/iqbal/.local/state/ai-engineering/third-party-skills/antislop/SKILL.md` with `component_scope=local_external`, `rights_scope=third_party`, and `upstream_license_retained`.
- **Full local suite:** `python3 scripts/aec test run --cwd /home/iqbal/.config/ai-engineering --timeout 900 -- python3 -B -m unittest discover -s tests -p 'test_*.py' -q` passed **578/578** in **118.430 seconds**, exit 0, cleanup complete (AEC run `31cd9c0883f64d1899def706f5c91523`).
- **Failure repaired:** The first full run exposed that external-managed inventory rows did not surface a symlinked AEC `skills/` parent. `aec skill check` now marks those rows `unsafe_symlink`; the regression test confirms add/update/remove still refuse operations and the external copy remains intact. Focused reproduction passed 1/1, AEC run `9de5193adc1249b1807b120cdc74f94f`.
- **Graphify:** The selected AEC shard is `READY/CURRENT` with zero pending indexed sources or semantic documents. The focused English query is `READY` / grounded `READY`, depth 1, budget 10,000, with explicit isolation and regression-test seeds and no truncation or budget overflow. Exact seeds and final graph SHA-256 are in the [verification record](../VERIFICATION_RECORD.md#third-party-skill-isolation-and-aec-graphify-closeout-2026-12-30).
- **Hosted CI:** `NOT RUN` for this uncommitted worktree. No commit, push, or merge was made.
- **Rights/provenance:** `NO_NEW_COMPONENTS`. Third-party payloads retain their upstream licenses and notices outside the AEC license boundary. The user's root-license target is dual MIT or Apache-2.0; no root license is applied by this update.

## Changed areas

External skill path resolution and safeguards, setup/link selection, skill add/update/remove and rollback storage, router rights context, regression tests, architecture diagrams, README, licensing boundary, provenance audit, and AEC verification/update records.

## Next action

Review this uncommitted `testing-ai` diff. Hosted CI is `NOT RUN` because no candidate commit or push was created; run it only on an explicitly authorized exact candidate ref.

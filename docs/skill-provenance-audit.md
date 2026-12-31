# Skill provenance and license audit

Audit date: 2026-12-16. The counts below describe the active Linux profile at audit time; each machine can have a different inventory. Inventory source: `aec skill list`, `manifest.json`, and `installation/skills.json`. AEC origin labels describe packaging/management; they do not prove authorship.

## Historical disposition — 2026-12-24 (superseded 2026-12-30)

- The 21 assistant-generated AEC components now use `generated_output_no_license_grant`: the user chose no outbound license grant. The 13 AEC skills remain `aec_local_only`; the other generated components stay under the repository's default no-license state. This state does not claim an AEC root copyright or grant public reuse rights.
- Forty-seven AEC repository-source components use `source_attribution_not_asserted` with `rights_scope: unresolved`. No origin, owner, or license is claimed for these entries. This records the absence of a per-component attribution claim; it is not a pending skill-bundle check. With the user's explicit no-license source-publication direction, this does not block source-only repository hosting, but it does not establish rights clearance or permit third-party payloads.
- `aec skill check` counts only unverified `aec_bundle` skill entries in `rights_review.pending`. Local-only, client-external, and other non-bundle entries appear under `out_of_distribution_scope`; they do not block the AEC skill update payload. The current profile reports zero pending bundle entries.
- All 201 unique manifest file entries exist, and all 88 modified or new candidate paths are covered by component inventories. The current source candidate passed its local Linux suite. Hosted CI is configured to run on `push`, `pull_request`, or manual dispatch after a candidate ref exists; it is not a pre-ref gate. This does not claim broad reuse permission or whole-repository rights clearance.

The dated 2026-12-16 tables below preserve the status recorded at that time. Their `*_pending` labels and the 2026-12-24 no-grant decision are historical; the user's later requested MIT-or-Apache root-license target is documented below. No root license is applied yet.

## Current disposition — 2026-12-30

- The 19 third-party skill payloads are physically outside the AEC checkout at the platform user-data location `ai-engineering/third-party-skills`. The migration preserved **1,736 files / 37,125,600 bytes** across **19** skill directories; saved migration evidence records per-directory SHA-256 values. The 57 Codex, Agents, and Claude skill-profile symlinks now target the external store.
- A source-tree check found no `local_external` skill body under AEC. `aec skill check` reports `HEALTHY` with zero operational issues. The `native` setup profile sources AEC-owned skills only. The optional Core Developer Trio and exact-name Core Skills profiles install selected, pinned `local_external` payloads and retained notices in external user data; `aec skill add/update/remove` uses the same boundary. Regression tests cover the source-tree boundary and external routing.
- AEC retains third-party provenance/rights metadata in `manifest.json`; the metadata is not a skill body and does not put the referenced payload into an AEC package or license grant. Each external skill keeps its own upstream license and notices.
- The requested AEC root-license target is dual licensing under MIT or Apache-2.0. Neither root license file has been added; exact grant scope and whole-repository provenance acceptance remain a separate release task. This audit does not claim license clearance.

## Mac post-batch profile note

Mac-specific snapshot reported for the post-batch setup: **32 locally integrated skills**, made up of 13 AEC-local-only skills plus 19 separate local external components. The component manifest now labels these scopes independently; external payloads are not part of AEC update/release files. `cli-hub-meta-skill` and `graphify` remain outside that integrated profile as optional/client-external skills. This is a Mac profile report, not evidence from the active Linux profile; verify each machine separately with `aec skill list`.

## Historical summary — Linux profile snapshot from 2026-12-16

| Evidence class | Count | Current handling |
|---|---:|---|
| Current project-created origins | 0 | The two prior project-created labels were corrected after the user's 2026-12-16 origin clarification; both are now assistant-generated. |
| Upstream license evidence recorded | 19 | Each local LICENSE blob matches the recorded upstream file at its exact pinned revision; this verifies the listed files, not broad license compliance or legal clearance. |
| License present, source evidence incomplete | 0 | All 19 local-external records now have pinned source revisions and matching LICENSE blobs. |
| Client-external source/license evidence recorded | 2 | The active Graphify profile copy is pinned to `graphifyy` 0.9.126; the active CLI-Anything copy is pinned to commit `34f519533bc175d2fe287ab8316b0dd99bb9cc43`. Both have local Apache-2.0 license evidence; the profile records are outside AEC package files. |
| Assistant-generated output license state | 14 | At that snapshot, the user had chosen no outbound grant. The later MIT-or-Apache root-license target is recorded in the 2026-12-30 current disposition above; it is not yet applied. |
| Client-external generated-output license state | 1 | `linkedin-profile-editor` is assistant-generated and user-confirmed as containing no third-party material; it remains client-managed outside the AEC manifest/package, with no outbound license/notice selected. |
| **No outbound license grant at snapshot time** | **14** | 14 assistant-generated outputs: 13 in AEC-local-only scope and 1 client-profile copy. |
| **Total in this Linux profile** | **35** | 13 are AEC-local-only skills, 19 are local external components, and 3 are client-external. This is not whole-repository license clearance. |

## Rights-only recheck and separation (2026-12-16)

This recheck reviewed the source-controlled manifest, each affected skill folder for `LICENSE`/`NOTICE`/`COPYING`/`PROVENANCE` files and rights/source markers, the local LinkedIn provenance note, repository attribution records, and the applicable official OpenAI terms. The user then explicitly confirmed all 14 entries were generated by the assistant without third-party material. The two manifest origins and LinkedIn provenance record were corrected to reflect that confirmation; skill bodies were not changed, no tests were run, and no license was granted. The result is a per-entry rights disposition, distinct from package scope:

| Skill | Recorded origin / rights class | Evidence found | Rights disposition and separation |
|---|---|---|---|
| `aec-architecture` | assistant-generated / generated output | User-confirmed origin; no per-skill license or notice file. OpenAI terms may assign OpenAI's interest in applicable Output to the service user, but this component is not linked to a specific account/workspace terms record. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-desktop-bridge` | assistant-generated / generated output | Same evidence class; no per-skill license or notice file. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-engineering-governance` | assistant-generated / generated output | Same evidence class; no per-skill license or notice file. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-image-generation` | assistant-generated / generated output | Same evidence class; no per-skill license or notice file. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-implementation` | assistant-generated / generated output | Same evidence class; no per-skill license or notice file. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-product-requirements` | assistant-generated / generated output | Same evidence class; no per-skill license or notice file. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-project-discovery` | assistant-generated / generated output | Same evidence class; no per-skill license or notice file. Its external links identify referenced project documentation, not a license grant for the skill. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-quality-assurance` | assistant-generated / generated output | Same evidence class; no per-skill license or notice file. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-release-readiness` | assistant-generated / generated output | Same evidence class; no per-skill license or notice file. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-security-performance` | assistant-generated / generated output | Same evidence class; no per-skill license or notice file. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-uiux-browser` | assistant-generated / generated output | Same evidence class; no per-skill license or notice file. | Holder/license not verified for distribution; `aec_local_only`. |
| `aec-career-profile` | assistant-generated / generated output | User confirmed on 2026-12-16 that the assistant created it without third-party material; no per-skill license/notice file. | `generated_output_license_pending`; `aec_local_only`. |
| `aec-context-efficiency` | assistant-generated / generated output | Same user confirmation; no per-skill license/notice file. | `generated_output_license_pending`; `aec_local_only`. |
| `linkedin-profile-editor` | assistant-generated / generated output | User confirmed on 2026-12-16 that the assistant created it without third-party material. No exact file or 12-word phrase match was found in the bounded local external-skill comparison; no license/notice file. | `generated_output_license_pending`; remains client-managed outside the AEC manifest/package. |

**Count:** 14 reviewed; the user confirms assistant origin and no third-party material for all 14. The bounded local scan compared 17 output files (13 AEC skill bodies, 2 AEC supporting files, and LinkedIn `SKILL.md` plus `PROVENANCE.md`) against 1,747 files from the 19 local-external skill folders plus the active Graphify and CLI-Anything client copies; **0 exact file matches** and **0 exact shared 12-word phrases** were found across 1,577 readable non-license text files. No per-skill `LICENSE`, `NOTICE`, or `COPYING` file was found for these outputs. This is a bounded local comparison, not a search of every public source or non-verbatim adaptation. OpenAI's individual Terms of Use effective 2026-01-01 and business Services Agreement state that the user/customer owns applicable Output as between the parties, to the extent permitted by law; those terms do not supply a selected outbound skill license/notice or named holder record. Therefore all 14 remain `generated_output_license_pending`: 13 AEC entries are `aec_local_only`, and LinkedIn remains client-managed outside the AEC manifest/package. The 19 pinned third-party licenses/notices remain separate and unchanged.

The read-only `aec skill check` after the manifest correction reports `rights_review.blocker_count=0`, `pending_count=14`: 13 AEC `generated_output_license_pending` entries plus `linkedin-profile-editor` as `authorship_unresolved`. That last generic runtime label persists because the client-profile copy is outside the AEC manifest and the checker does not ingest its `PROVENANCE.md`; the updated local provenance record now reflects the user's assistant-origin/no-third-party confirmation. It is not evidence that the skill is third-party.

## Previous project-created labels superseded

The manifest previously labelled `aec-career-profile` and `aec-context-efficiency` `project_created_for_aec`. On 2026-12-16, the user explicitly corrected both origins: the assistant generated them without third-party material. The manifest now records `assistant_generated` / `generated_output` / `generated_output_license_pending`, while retaining `aec_local_only` distribution scope.

## Historical assistant-generated output status (2026-12-16)

The user initially clarified that eleven AEC-named skills were assistant-generated. On 2026-12-16, the user confirmed the two formerly project-created skills and LinkedIn profile skill were also generated by the assistant without third-party material. The 13 manifest entries record `assistant_generated`, `generated_output`, and `generated_output_license_pending`; the LinkedIn client-profile copy has the same origin in its local provenance record. OpenAI terms provide contractual context for ownership of applicable Output, subject to law, but no downstream license/notice or named rights-holder field has been recorded. The 13 AEC entries remain `aec_local_only`; LinkedIn remains client-managed. All stay outside AEC packages.

- `aec-architecture`
- `aec-desktop-bridge`
- `aec-engineering-governance`
- `aec-image-generation`
- `aec-implementation`
- `aec-product-requirements`
- `aec-project-discovery`
- `aec-quality-assurance`
- `aec-release-readiness`
- `aec-security-performance`
- `aec-uiux-browser`
- `aec-career-profile`
- `aec-context-efficiency`

## Traceable third-party sources

The two final rows below are pinned sources newly added to the optional recommended bundle. They are not part of the 2026-12-11 installed/discovered inventory counts above until installed and inventoried on a machine.

| Source/license group | Skills | License evidence and pin status |
|---|---|---|
| [obra/superpowers](https://github.com/obra/superpowers) | `brainstorming`, `diagnosing-superpowers`, `dispatching-parallel-agents`, `executing-plans`, `finishing-a-development-branch`, `receiving-code-review`, `requesting-code-review`, `subagent-driven-development`, `systematic-debugging`, `test-driven-development`, `using-git-worktrees`, `using-superpowers`, `verification-before-completion`, `writing-plans`, `writing-skills` | Repository declares MIT. AEC registry pins these to commit `22f0b463e7a5e579904dd6211a520321035526f7`. |
| [miqdadbadjuber/anti-slop](https://github.com/miqdadbadjuber/anti-slop) | `antislop` | Repository declares MIT. The audited registry pointed to mutable `main`; the recommended-bundle builder now pins `aff9f88931fd0b168d4d350e6a94c17cd9682c7e`. |
| [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) | `design-taste-frontend` | Repository declares MIT. The audited registry pointed to mutable `main`; the recommended-bundle builder now pins `952435f63acece7d2fcb4b4d3c1786c1c43603e0`. |
| [mattpocock/skills](https://github.com/mattpocock/skills) | `mattpocock-diagnosing-bugs` | Repository declares MIT. AEC registry pins commit `3744ea927a04433bce380acf70dcb4e7aa18c217`. |
| [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | `ponytail` | Repository declares MIT. AEC registry pins tag `v5.3.3`. |
| [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything) | `cli-hub-meta-skill` | Active install lock pins commit `34f519533bc175d2fe287ab8316b0dd99bb9cc43`. The local SKILL.md is byte-identical to the [pinned upstream file](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/cli-hub-meta-skill/SKILL.md); its folder-tree hash matches the directory object in the [pinned GitHub tree](https://github.com/HKUDS/CLI-Anything/tree/34f519533bc175d2fe287ab8316b0dd99bb9cc43). The root [Apache-2.0 LICENSE](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/LICENSE), copyright `HKUDS CLI-Anything Team`, is retained under ignored AEC state and matches the upstream Git blob. The pinned root tree contains no NOTICE/COPYING entry. Local discovery path is `~/.agents/skills/cli-hub-meta-skill`; it remains client-external. |
| [Graphify-Labs/graphify](https://github.com/Graphify-Labs/graphify) | `graphify` | The active profile copy matches the Codex skill and references in the installed `graphifyy` 0.9.126 distribution. PyPI records Apache-2.0 and an attested source commit; see the profile-specific evidence below. |
| [morluto/rea](https://github.com/morluto/rea) | `reverse-engineer-anything` | Upstream skill pinned to commit `a0c65f23dec85c1091c374f54ffb051d892b02a2`; repository declares MIT, and the builder preserves the skill-level license or copies the root notice. The REA MCP server and analysis engines are separate from the skill bundle. |
| [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | `ui-ux-pro-max` | Upstream skill pinned to commit `a3cceff753ff78e86908584bf1c36e4fbfb4365b`; repository declares MIT, and the builder copies its root license. The bundle also retains provenance data and per-family license metadata for 1,934 Google Fonts (1,894 OFL, 35 Apache-2.0, 5 UFL; 8 excluded) and metadata for the 1,512-icon Phosphor catalog (upstream package 2.1.1). This is source/provenance evidence, not a legal review of every data record or downstream usage. |

## Client-external Graphify profile evidence (2026-12-16)

The active `~/.codex/skills/graphify` copy has `.graphify_version` `0.9.126`. Its `SKILL.md` and all eight Markdown reference files match byte-for-byte the corresponding files in the installed `graphifyy` 0.9.126 distribution; the local `SKILL.md` SHA-256 is `7511352c4cf6da3647462516de41e99a4be53d9ea106fd2e6fadf0bafb9740b0`. The marker is installer metadata and is recorded separately from the nine package-sourced files.

The local distribution metadata declares Apache-2.0. PyPI records the same license expression for [graphifyy 0.9.126](https://pypi.org/project/graphifyy/0.9.126/) and a verified publishing attestation tying the source distribution to Graphify-Labs commit `32836e2b92d7e5e65f709f6d920e4c13af5e59f6`. The pinned source entry is [the Codex skill-generation file at that commit](https://github.com/Graphify-Labs/graphify/tree/32836e2b92d7e5e65f709f6d920e4c13af5e59f6/tools/skillgen/expected/graphify__skill-codex.md). The installed distribution includes its Apache `LICENSE` (SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`), supplemental `LICENSE-MIT` (`36ecff6bbb97aca1be64e95f42538cf796adde5864edac583e620643c096931a`), and `NOTICE` (`3448ea175bba09f6fed8a743000139fb4c7112de83f164355b5540b158576621`). Those exact files are retained under the ignored local state path `installation/client-external-rights/graphify/`; the matching file hashes and pinned source are recorded in ignored `installation/skills.json`.

AEC checks the full current client skill file inventory and all required retained license/notice files against each local record before reporting `upstream_license_retained`. The final 2026-12-16 AEC inventory and route smoke returned `client_external`, `third_party`, and `upstream_license_retained` for the active Linux Graphify copy. The source skill directory itself was not changed. This evidence covers only the active Linux profile's exact 0.9.126 copy; it does not add Graphify to AEC's package/update payload, establish broad legal clearance, or cover another installation.

The active CLI-Anything lock pins `cli-hub-meta-skill` to `34f519533bc175d2fe287ab8316b0dd99bb9cc43`. Its local 4,447-byte `SKILL.md` exactly matches the pinned source (SHA-256 `50c3cd3c839aff628a028f0d15931f2dcb91a8cf784ab5da3088351299cd3dd1`); the install lock's folder hash `c4b24a0e5dc06198c943b9e2c87dd5e9866edd98` matches the pinned Git tree's skill-directory object. The pinned repository root has a single applicable license entry, `LICENSE`, with Git blob `ee86799f79a1dd41bd82923f4dbf40cfb336684d`; no root NOTICE/COPYING entry was present. Its Apache-2.0 license bytes (SHA-256 `0cff1a8ac2a381870a2c57cbe9b25f95bea0925b39b7fbf6a04ec23df7c77760`) are retained at `installation/client-external-rights/cli-hub-meta-skill/LICENSE`, and the local registry records the full skill/license hash inventories. The CLI skill body itself was not modified. This closes the local source/license evidence gap for this exact copy only; the external skill remains outside AEC package/update files.

`linkedin-profile-editor` has a `PROVENANCE.md` in the active client skill folder. The user confirmed on 2026-12-16 that the assistant generated it without third-party material, superseding the earlier note that called the workflow user-authored. The 17 output files had no exact file or 12-word phrase matches in the bounded local external-skill comparison. It remains client-managed outside AEC's manifest/package; its outbound license and notice are not recorded, so distribution remains pending. The 14 generated-output license entries are the 13 AEC-local-only skills plus this client-profile copy.

## Local third-party license-file check

The 19 third-party skill directories listed in this audit were moved on 2026-12-30 from the ignored local `skills/` area to external per-user application data. Each retains its MIT license text and copyright notice. The 2026-12-15 source audit pinned all 19 local external skills to exact upstream commits and matched every local LICENSE Git blob to GitHub. All 19 SKILL.md blobs also match their pins: 17 are byte-identical and two become exact after replaying their recorded, narrow local patches. Their payloads remain `local_external` and excluded from AEC release/update output. The CLI-Anything skill is client-external and its exact pinned source/license evidence is recorded above; it is not an AEC bundle. The Graphify license/source evidence above applies only to the active profile's exact copy. Optional REA and UI/UX Pro Max bundle sources are separate and are generated outside the AEC repository; the builder records and copies upstream license material.

The former `skills/graphify-out/` directory held generated Graphify index/report/query data, not a skill package. It was moved on 2026-12-15 to external AEC graph storage keyed to the canonical `skills/` root, with all 1,726,764 bytes preserved. A separate 1,394,983-byte root-project Graphify cache was moved to a dated external recovery folder. Neither is AEC-authored or third-party skill source, and no Graphify output remains inside the repository.

### Pinned source comparison (2026-12-15)

The comparison used GitHub's file API at each full 40-character commit and local `git hash-object` blob IDs. The local license files match upstream exactly for all 19 skills:

| Upstream source | Local skills | Upstream LICENSE blob | SKILL.md comparison |
|---|---:|---|---|
| [obra/superpowers](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/LICENSE) at `22f0b463e7a5e579904dd6211a520321035526f7` | 15 | `abf0390320aa14406af7a520b9b0739fdda9bf08` | 14 byte-identical; `using-superpowers` matches after its recorded title insertion. |
| [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail/blob/7801d061243d7b753bad0e0b3c057cd250b11755/LICENSE) at `7801d061243d7b753bad0e0b3c057cd250b11755` | 1 | `715d483338cea4365f0d91a27799cf61226d6bcf` | Byte-identical. |
| [miqdadbadjuber/anti-slop](https://github.com/miqdadbadjuber/anti-slop/blob/aff9f88931fd0b168d4d350e6a94c17cd9682c7e/LICENSE) at `aff9f88931fd0b168d4d350e6a94c17cd9682c7e` | 1 | `5fdb95f1efdbd865b9e8958d6ec5f20a06bcb951` | Byte-identical. |
| [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill/blob/952435f63acece7d2fcb4b4d3c1786c1c43603e0/LICENSE) at `952435f63acece7d2fcb4b4d3c1786c1c43603e0` | 1 | `48a2f6640b81ff8eca9ce7f6a96337692713ef5b` | Byte-identical. |
| [mattpocock/skills](https://github.com/mattpocock/skills/blob/3744ea927a04433bce380acf70dcb4e7aa18c217/LICENSE) at `3744ea927a04433bce380acf70dcb4e7aa18c217` | 1 | `f1dd2c09108dde1a5f56097cee8461b3ea834499` | Matches after recorded name/frontmatter/title changes; its `agents/openai.yaml` display-label patch also matches. |

All 19 external manifest rows now preserve the pinned source URL and revision with the copyright holder read from the corresponding license notice. The local superpowers, `using-superpowers`, and Matt Pocock adaptations remain outside AEC source/package content and are recorded in the active per-skill registry. This is file-level provenance evidence, not a review of every non-SKILL asset or a legal ownership opinion.

### Unmanifested UI/UX cache found during the 2026-12-15 audit

An earlier scan missed three local `.pyc` files in `skills/ui-ux-pro-max/scripts/__pycache__` because it inspected skill inventory entries and `SKILL.md` folders, not every working-tree file. They were ignored by `.gitignore` and **were not tracked or present in `HEAD`**, but they sat inside the AEC checkout without a skill manifest or local license. Their code objects matched the upstream `core.py`, `design_system.py`, and `reasoning_contract.py` at commit `a3cceff753ff78e86908584bf1c36e4fbfb4365b`; their original bytecode also embedded `<HOME>` in `co_filename`. The cache was moved outside the AEC tree, and no UI/UX Pro Max files remain in the checkout. The supported optional bundle still fetches the source separately and retains the upstream license. This finding exposed a gap in the audit: a file can be absent from Git and the skill manifest while still be present locally. Future release review must inspect ignored and untracked files too.

## License boundary

AEC is the Agent Ecosystem Core orchestrator: it discovers skills, recommends task-scoped combinations, and manages supported local copies. The active client controls activation and execution. This role does not transfer ownership or grant AEC permission to relicense a skill. If a skill is user-authored, its rights remain with the user; if it is third-party, that owner's license and notices continue to govern it. The inventory reports management scope separately from rights evidence; an upstream license is marked retained only when its HTTPS GitHub tree URL names the same full commit SHA as `source_revision`, a license is declared, and the local license-file hash matches the registry record. This is a local evidence check, not upstream source equivalence or legal clearance. A component with unresolved source or rights stays out of AEC release/update payloads and cannot be described as rights-cleared. The user requested a root-level dual MIT-or-Apache-2.0 license; it has not been added. Third-party payloads remain outside the checkout and AEC release scope. This audit does not certify the complete AEC repository, all embedded assets, or every copied skill file as rights-cleared.

## Inventory integrity

At audit time AEC reported 35 skills and all 35 passed the format check. Of 32 entries in AEC's source tree, 29 had clean local integrity records and 3 had existing local edits (`aec-desktop-bridge`, `aec-quality-assurance`, and `aec-uiux-browser`); the active check returned `ATTENTION` and those edits were preserved. Three skills were client-external and had no AEC-managed hash baseline. These checks compare local copies with recorded local hashes; they do not prove authorship, upstream equality, a source commit for mutable branches, or license compliance. `aec_builtin` is an inventory origin label, not authorship evidence. The added `rights_review` in `aec skill check` lists unresolved component records separately from operational health; it still cannot certify the complete repository.

## Scope and AI-assisted authorship caveat

This is a skill-inventory audit, not a whole-repository rights clearance. The user confirms all 14 reviewed outputs were generated by the assistant without third-party material. OpenAI terms describe ownership of applicable Output by the user/customer as between the parties and subject to law; a named holder and per-skill outbound license/notice are still not recorded. AEC bridge rights remain unselected. The code, core policies, templates, docs, diagrams, images, and dependencies have not each been traced to a human author/source license. Do not claim the complete AEC repository is owned by one party or MIT-clean on the basis of this audit.

The user's 2026-12-16 clarification supersedes the earlier project-created labels and confirms assistant origin/no third-party material for the 14 listed outputs. OpenAI's current [Terms of Use](https://openai.com/policies/terms-of-use/) and [Services Agreement](https://openai.com/policies/services-agreement/) describe output ownership between the parties, subject to applicable law, and note that output may not be unique. These service terms do not apply the requested AEC root license. Keep generated-output inclusion pending until the exact release scope, rights-holder authority, and file inventory are accepted.

The MIT License grants broad permission for software and accompanying files while requiring the copyright and permission notices to accompany all copies or substantial portions. It does not establish that the distributor owns or is authorized to license every included component. Keep applicable upstream notices and licenses, or exclude components whose provenance/terms are unresolved. See the [Open Source Initiative's MIT License text](https://opensource.org/license/mit).

Verification results are tracked separately by class in the [AEC verification record](VERIFICATION_RECORD.md). Do not read project-suite passes as third-party license or behavioral clearance.

## Explicit rights-scope follow-up (2026-12-15)

Every one of the 32 manifest skill components declares a recognized `rights_scope`: 19 `local_external` skills are explicitly `third_party`; 11 AEC-local-only skills are recorded as assistant-generated `generated_output`; and the two AEC project-creation skills remain rights/license pending and `aec_local_only`. The shared validator rejects missing, unknown, or contradictory scopes. Local Git history shows all 13 AEC `SKILL.md` paths first added in commit `cb49c45` under the repository's configured author account; commit metadata proves repository attribution only, not who holds the rights. The user clarified the assistant-generated origin of eleven; that does not assign ownership or license. The tracked manifest now records a pinned source URL, full commit SHA, copyright holder from the retained license notice, declared license, and `upstream_license_retained` status for all 19 `local_external` skills. On 2026-12-15, all five unique upstream repositories were fetched at their exact full commits. Every local LICENSE Git blob matched its upstream blob; 17 skill bodies matched byte-for-byte, and the two remaining bodies exactly matched after their recorded local patches were replayed. This verifies the listed license and skill files at those pins; it does not inspect every asset/dependency or establish legal clearance.

The local update path refuses to distribute an `aec_bundle` skill until its rights scope has a matching verified status, rights holder and license are named, and a per-skill license file appears in the exact file inventory. `--force` cannot bypass this check. All 13 AEC-local-only skills remain usable from this local checkout but are excluded from `aec update` distribution; all 13 are now recorded as assistant-generated outputs. LinkedIn is a fourteenth assistant-generated client-profile copy outside the AEC manifest. Their output license/notice records remain pending. This gate is a metadata/evidence check and does not replace a human provenance review.

A scoped exact-copy scan compared SHA-256 hashes for the current 168 candidate release files against 1,736 files under the 19 installed external-skill directories and found no byte-identical file contents. This does not establish authorship, rule out adapted or derived material, or cover sources that are not installed in this workspace. The ignored paths outside declared release roots also remain a separate, unreviewed whole-tree audit scope.

## Release metadata text separation (2026-12-15)

An expanded exact 12-word scan of all 168 release-candidate files against 1,736 installed third-party files found that the manifest's `purpose` strings for `antislop` and `mattpocock-diagnosing-bugs` exactly matched their local skill descriptions. The manifest copied these short upstream descriptions even though the skill payloads themselves were excluded. The renderer's three remaining match pairs were standard SVG namespace/size/`viewBox` scaffolding, confirmed at the candidate and external source lines; no effect algorithm or component implementation was present in those matches.

Removed the `purpose` field from all 19 `local_external` manifest entries and added a regression preventing third-party purpose prose from entering AEC release metadata. The isolated skill files, license notices, and local source records were not modified; skill routing continues to read each installed skill's bounded frontmatter and carries its own component/rights labels. The final scan covered 22 installed external roots (19 `local_external` plus 3 client-external): among 168 release-candidate files and 1,749 external files it found zero byte-identical pairs and no manifest-to-skill purpose overlap. Its only 3 pairs at the exact 12-word threshold were standard SVG namespace/size/`viewBox` scaffolding. This is a verbatim-text detector, not a derivation or ownership review; the eleven generated-output licenses, other unresolved source/license states, and ignored-file contents remain on publication hold.

## Ignored working-tree census (2026-12-15)

A final post-test, path-only Git census on 2026-12-15 found 3,193 ignored file paths. At that time 1,736 were under the local `skills/` tree. Those 19 third-party skill payloads were physically moved outside the checkout on 2026-12-30. The remaining 1,434-path and bytecode counts are historical and need a fresh whole-tree publication audit; backup, report, runtime, browser-test, and rendered-image contents were not opened in that earlier pass. Do not describe the working tree as publication-cleared on the basis of that path-only review.

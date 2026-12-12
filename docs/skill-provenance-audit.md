# Skill provenance and license audit

Audit date: 2026-12-11. Inventory source: `aec skill list`, `manifest.json`, and `installation/skills.json`. AEC origin labels describe packaging/management; they do not prove authorship.

## Mac post-batch profile note

Mac-specific snapshot reported for the post-batch setup: **32 AEC-managed skills**, made up of 13 bundled skills plus the 19-skill recommended addition. `cli-hub-meta-skill` and `graphify` remain outside that managed profile as optional/external skills. This is a Mac profile report, not evidence from the active Linux profile; verify each machine separately with `aec skill list`.

## Summary

| Classification | Count | Publication handling |
|---|---:|---|
| Confirmed created for AEC in this collaboration | 2 | AEC first-party focus set; still subject to whole-repo and legal review. |
| Third-party handling class; upstream traceable | 21 | Manage as third-party; preserve applicable notices/licenses and source pins. |
| Third-party handling class; provenance unresolved | 11 | Manage as third-party; exclude from publication until source and license are resolved. |
| **Third-party handling total** | **32** | Operational/publication classification per user's instruction; not a claim that all 32 have proven external authorship. |
| **Total installed/discovered** | **34** | No claim that the skill corpus is license-free. |

## Confirmed authored in this collaboration

| Skill | Evidence |
|---|---|
| `aec-career-profile` | Created and recorded in AEC `STATUS.md` during this collaboration. |
| `aec-context-efficiency` | Created and recorded in AEC `STATUS.md` during this collaboration. |

## Third-party handling: provenance unresolved

These ten skills are packaged as AEC built-ins in `manifest.json`, but have no per-skill author/source reference there. The local repository currently has no commit history to establish who authored them. `aec-desktop-bridge` has an AEC-specific name and a local managed source path, but the registry contains no upstream URL or author evidence. At the user's direction, all eleven are now marked **third-party for AEC's management and publication handling**. This conservative classification does not assert a verified upstream author; resolve provenance and license before bundling or licensing them.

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

## Third-party handling: upstream traceable

The two final rows below are pinned sources newly added to the optional recommended bundle. They are not part of the 2026-12-11 installed/discovered inventory counts above until installed and inventoried on a machine.

| Source/license group | Skills | License evidence and pin status |
|---|---|---|
| [obra/superpowers](https://github.com/obra/superpowers) | `brainstorming`, `diagnosing-superpowers`, `dispatching-parallel-agents`, `executing-plans`, `finishing-a-development-branch`, `receiving-code-review`, `requesting-code-review`, `subagent-driven-development`, `systematic-debugging`, `test-driven-development`, `using-git-worktrees`, `using-superpowers`, `verification-before-completion`, `writing-plans`, `writing-skills` | Repository declares MIT. AEC registry pins these to commit `22f0b463e7a5e579904dd6211a520321035526f7`. |
| [miqdadbadjuber/anti-slop](https://github.com/miqdadbadjuber/anti-slop) | `antislop` | Repository declares MIT. The audited registry pointed to mutable `main`; the recommended-bundle builder now pins `aff9f88931fd0b168d4d350e6a94c17cd9682c7e`. |
| [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) | `design-taste-frontend` | Repository declares MIT. The audited registry pointed to mutable `main`; the recommended-bundle builder now pins `952435f63acece7d2fcb4b4d3c1786c1c43603e0`. |
| [mattpocock/skills](https://github.com/mattpocock/skills) | `mattpocock-diagnosing-bugs` | Repository declares MIT. AEC registry pins commit `3744ea927a04433bce380acf70dcb4e7aa18c217`. |
| [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | `ponytail` | Repository declares MIT. AEC registry pins tag `v5.3.3`. |
| [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything) | `cli-hub-meta-skill` | Upstream README identifies this exact skill name; repository license is Apache-2.0. Local discovery path is `~/.agents/skills/cli-hub-meta-skill`; it is not AEC-managed. |
| [Graphify-Labs/graphify](https://github.com/Graphify-Labs/graphify) | `graphify` | Discovered under `~/.codex/skills/graphify`. The repository contains MIT and Apache-2.0 licensed material; the applicable license for this exact skill copy was not independently resolved in this audit. |
| [morluto/rea](https://github.com/morluto/rea) | `reverse-engineer-anything` | Upstream skill pinned to commit `a0c65f23dec85c1091c374f54ffb051d892b02a2`; repository declares MIT, and the builder preserves the skill-level license or copies the root notice. The REA MCP server and analysis engines are separate from the skill bundle. |
| [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | `ui-ux-pro-max` | Upstream skill pinned to commit `a3cceff753ff78e86908584bf1c36e4fbfb4365b`; repository declares MIT, and the builder copies its root license. The bundle also retains provenance data and per-family license metadata for 1,934 Google Fonts (1,894 OFL, 35 Apache-2.0, 5 UFL; 8 excluded) and metadata for the 1,512-icon Phosphor catalog (upstream package 2.1.1). This is source/provenance evidence, not a legal review of every data record or downstream usage. |

## License boundary

The first-party focus set for AEC-authored skill work is `aec-career-profile` and `aec-context-efficiency`. Manage the other 32 entries in the installed/discovered inventory as third-party components. The optional recommended bundle has two additional pinned upstream sources; they are candidates for a future installation and inventory refresh. Keep source and revision metadata, retain each applicable license/NOTICE with the component, review updates before accepting them, and exclude a component from a release when its license or provenance is unresolved. A third-party component may be bundled only after its terms and required notices are checked; a repository-level MIT license must not replace or erase upstream terms. This audit does not certify the complete AEC repository, all embedded assets, or every copied skill file as publishable. Review non-skill code, docs, images, and dependencies separately.

## Inventory integrity

At audit time AEC reported 34 skills, all 34 passed its format check, and the 32 AEC-managed entries had clean local hashes. Those checks verify the local installed copies against AEC's local baseline; they do not prove authorship, upstream equality, a source commit for mutable branches, or license compliance. `aec_builtin` is an inventory origin label, not authorship evidence.

## Scope and AI-assisted authorship caveat

This is a skill-inventory audit, not a whole-repository rights clearance. The local repository has no commit history available for attribution, and the code, core policies, templates, docs, diagrams, images, and dependencies have not each been traced to a human author or source license. Do not claim the complete AEC repository is owned by one party or MIT-clean on the basis of this audit.

The two skills above are confirmed as written for AEC during this collaboration according to project records; that is evidence of project provenance, not a legal opinion that all expression is exclusively copyrightable or owned by the user. Indonesian Copyright Law defines an author as one or more persons producing an original, personal work. For a distribution-wide ownership claim involving AI-assisted material, get qualified legal review and retain human authorship/contribution records. See [UU No. 28 Tahun 2014, Article 1](https://peraturan.bpk.go.id/Download/28018/UU%20Nomor%2028%20Tahun%202014.pdf#page=2).

The MIT License grants broad permission for software and accompanying files while requiring the copyright and permission notices to accompany all copies or substantial portions. It does not establish that the distributor owns or is authorized to license every included component. Keep applicable upstream notices and licenses, or exclude components whose provenance/terms are unresolved. See the [Open Source Initiative's MIT License text](https://opensource.org/license/mit).

Verification results are tracked separately by class in the [AEC verification record](VERIFICATION_RECORD.md). Do not read project-suite passes as third-party license or behavioral clearance.

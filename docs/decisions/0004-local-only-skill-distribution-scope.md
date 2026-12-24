# ADR 0004: Keep rights-pending skills local-only

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

Thirteen skills in the AEC source tree have unresolved distribution rights: eleven assistant-generated outputs and two project-created entries. Their provenance is recorded, but no rights holder or license should be inferred. A fourteenth unresolved entry, `linkedin-profile-editor`, is client-external and is not an AEC source-tree component. Keeping unresolved payloads in `aec_bundle` made every AEC update fail closed, even though these skills remain useful in the selected local checkout.

## Decision

Add the explicit distribution scope `aec_local_only`. It permits a registered AEC source skill to remain available for local setup/linking, routing, and inspection, while excluding every file below that skill from AEC release/update payloads and the managed-file baseline. Keep `rights_scope` and `rights_review_status` unchanged and pending. A transition from `aec_bundle` to `aec_local_only` preserves existing local files and removes them from AEC update ownership.

The `aec_bundle` release gate remains strict: an unresolved or pending skill that is actually included in an AEC package is rejected even with `--force`. Third-party skills remain `local_external`, with their separate source pins and notices preserved. The client-external LinkedIn entry remains outside AEC packages; its rights stay unresolved.

## Consequences

- AEC can build and inspect update candidates with zero pending per-skill rights inside the package while retaining the 13 pending AEC skills locally.
- `aec skill check` reports package blockers separately from every pending rights entry; no package blocker count means only that no pending skill is included in the AEC package.
- This decision assigns no ownership, license, or legal status. The AEC bridge license and complete ignored/untracked tree audit remain separate release gates.
- Setup and routing must recognize `aec_local_only`; release inventories and managed-file baselines must exclude it.

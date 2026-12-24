---
name: aec-project-discovery
description: Use when onboarding to an unfamiliar repository, assessing a legacy system, discovering project conventions, or evaluating AEC adoption.
---

# AEC project discovery

## Activation conditions
Use before substantial work in a new, unfamiliar, legacy, incomplete, registered, or external read-only repository, and before code actions when the selected product/domain context is not established. Routine narrow edits still query Graphify; use a lightweight scan for any remaining discovery.

## Required inputs
Selected repository path, user's task, applicable AGENTS.md/CLAUDE.md, and permission mode. Use manifests, source entry points, tests, deployment and docs as evidence.

## Scope
Classify NEW, EXISTING_UNFAMILIAR, REGISTERED, LEGACY, INCOMPLETE, EXTERNAL_READ_ONLY, or LIGHTWEIGHT. Do not infer product intent from folder names, invent historical requirements, or rewrite a project because it is unfamiliar.

## Procedure
1. Resolve the selected project root from the user's target or active workspace. Read global rules and only the project control instructions needed to identify the root and canonical reading order; do not infer project flow yet.
2. For every AEC-handled project task, including simple and lightweight tasks, apply the coordinator-first Graphify gate before project-flow analysis, planning, or dispatch. For AEC-global maintenance use AEC's graph; for project work use only the selected root's external graph. Never substitute another project's graph. Check Graphify CLI and active-client skill availability and use Graphify's native detection, corpus warning, exclusions, query, and incremental workflow. If the graph is missing or stale, build or refresh it externally before planning. If Graphify is unavailable or coverage is incomplete, report the exact blocker and do not claim grounded completion. Check that both the Graphify CLI and active-client skill are available. If either is missing, install only from the official `Graphify-Labs/graphify` source with `uv tool install graphifyy`; for Codex use `graphify install --platform codex`, and use each other client's documented command. Never use `graphify install --project`; do not use bare `graphify install`, which defaults to Claude Code. Check network and permissions before installing; if blocked, report the visible blocker. Graphify is profile-level, not an application dependency. Store graphs outside the product repository in a separately writable per-user data root: honor absolute `AEC_GRAPH_HOME`, then `XDG_DATA_HOME`, then the platform's user data directory. AEC and project source roots may be read-only; never fall back to a `graphify-out/` under a source root. Use a stable SHA-256 project key from the canonical root, run native Graphify with `--out <external graph workspace>`, and query with `graphify query --graph <external-workspace>/graphify-out/graph.json`. Project-specific instructions remain authoritative. If no graph exists, a corpus warning applies, or a scope-choice blocker exists, report it and do not claim grounded completion. The parent registry is authoritative and the compact external parent Graphify index contains one membership edge per explicitly registered shard. First `aec setup` registers only AEC; `aec graph sync` refreshes registered roots sequentially and reports missing, stale, pending, or quota states. Never discover roots or copy child graph contents into the parent; semantic cross-shard links need separate verified provenance.
3. After the graph query, follow canonical project instructions and memory in their stated order; run bounded `aec scan`, inspect only relevant manifests, entry points, tests, APIs/data schemas, deployment and docs, and verify graph findings against primary sources. Treat inferred edges as leads, not facts.
4. Form the intent checkpoint from the prompt and prior conversation: problem, desired outcome, acceptance evidence, scope/constraints, answers already given, and task-critical unknowns. Reuse prior answers; ask only when an unknown could change the action or risk.
5. Before code changes, read canonical project memory and revalidate it against current authoritative sources. If a substantial writable project has no usable memory, create a concise baseline before implementation, backed by verified sources, the desired outcome, acceptance/verification evidence, constraints, and explicit unknowns; for read-only work, keep a context packet in-session. Reuse prior answers. Do not create memory files for lightweight work unless requested.
6. For diagnosis, keep one concise record of attempts and observations. Do not repeat the same failed attempt; use new evidence to choose the next action. Continue diagnosis, repair, and verification within the same user task when evidence is sufficient and access permits. Do not promise one-pass success.
7. Preserve existing files and user changes; use `aec adopt` only for the selected writable project. For read-only sources use `aec adopt --read-only` and verify no mutation. Recommend minimal/standard/enterprise documentation based on scale and risk.
8. After every verified feature or schema change, and after other verified workflow changes, update affected authoritative docs and canonical project memory with durable behavior, affected sources, acceptance/verification evidence, and useful next-session status. Ensure a graph exists in external AEC storage: incrementally refresh only affected indexed sources, or create the graph in external AEC storage if missing, following Graphify's native corpus-size warnings and scope-choice. Run a focused query based on the user's core problem and verify Graphify claims against primary sources. Exclude secrets and sensitive files; do not send project content to another model/API without authorization. If sources are excluded or coverage is incomplete, report the blocker and never claim an unsynchronized graph. Continue toward the requested outcome within the same user task when evidence is sufficient; do not promise one-pass success.

## Expected outputs
Classification, stack/architecture evidence, product/domain and project-memory sources consulted, Graphify presence/version/graph freshness and actual queries (or blocker), existing behavior and tests, documentation gaps, risks, profile recommendation, and prioritized next steps.

## Quality criteria and verification
Ensure conclusions cite observed paths/commands; check Graphify exclusions and distinguish extracted facts from inferred edges; verify important graph claims against source; verify registered state and read-only non-mutation; distinguish implementation from approved intent; record docs and graph refresh results after changes.

## Failure handling
If access is denied, the repository is malformed, or classification is ambiguous, report the concrete evidence and limit further inspection. Never bypass access controls.

## Context loading restrictions
Use targeted searches and bounded file lists. Exclude dependencies, build output, binaries, secrets and unrelated personal files unless explicitly needed.

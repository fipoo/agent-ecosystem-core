---
name: aec-engineering-governance
description: Use when coordinating substantial engineering work across phases, requirements, approvals, documentation, traceability or session handoffs.
---

# AEC engineering governance

## Activation conditions
Use for substantial delivery, multiple phases, scope changes, cross-document requirements, user approval gates, documentation upkeep or session handoff.

## Required inputs
User objective, approved decisions, requirements and stable IDs, dependency order, phase state, verification status, relevant docs and risk.

## Scope
Maintain an auditable path from approved objective through requirements, architecture, tasks, code, tests and acceptance. Do not silently expand scope or approve user-facing decisions.

## Procedure
1. Establish objective, scope, assumptions, approvals and explicit exclusions.
2. Break work into dependency-aware phases with deliverables, acceptance and verification.
3. Maintain requirement/task/test/evidence links and identify orphans/uncovered items.
4. Update master status only from actual work/results; separate blocked, failed, not-run and passed.
5. Gate major phase transitions on required approval and acceptance.
6. Keep project index selective and authoritative docs nonduplicated.
7. Handoff objective, approved decisions, completed/changed files, test status, blockers and next action.

## Expected outputs
Phase plan/status, traceability, documentation routing, decision log, concise handoff and scope-change record.

## Quality criteria and verification
Stable IDs; status/evidence consistency; no approval inferred; links resolve; no mandatory work hidden in prose; handoff lets a new session continue without repeating unchanged discovery.

## Failure handling
Record unresolved decisions and blocked dependencies, continue independent work, and never silently mark a phase accepted.

## Context loading restrictions
Read project index and current phase/handoff first; load only linked authoritative docs and current diffs. Avoid rereading completed phase history unless needed.

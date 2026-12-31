---
name: aec-release-readiness
description: Use when deciding whether a release, project phase, installation or handoff meets its acceptance criteria and is ready to complete.
---

# AEC release readiness

## Activation conditions
Use before a release, phase acceptance, installation completion claim, final report, or user handoff.

## Required inputs
Original mandatory requirements, current registry, raw test outputs, security/performance reports, user approvals, known issues, and evidence paths.

## Scope
Retain every applicable requirement. Score only verified evidence. Aggregate scores never override broken mandatory function, failed acceptance, critical risks, fabricated evidence or unapproved destructive changes.

## Procedure
1. Reconcile requirement IDs, applicability and dependencies against original scope.
2. Check each VERIFIED row has matching actual behavior, command/agent test, exit result, evidence and timestamp.
3. Validate automated output and evidence files; demote unsupported claims.
4. Before installation or packaging acceptance, verify that every managed release payload file is listed exactly once in `manifest.json`, then run a fresh setup/update fixture to prove the exact inventory is usable. An unregistered runtime file is a release failure even when its unit tests pass.
5. Recompute quality weights and normalize only justified N/A dimensions.
6. Evaluate hard gates and missing/failed/blocked/unverified counts.
7. Produce concise final status with installed inventory, evidence, blockers and exact next action.

## Expected outputs
Evidence-backed score, pass/fail gate table, acceptance matrix, release readiness and final status.

## Quality criteria and verification
Completion math reconciles; mandatory blockers remain blockers; quality target is met from actual evidence; score and status agree; reports identify limitations and resumption path.

## Failure handling
Missing or contradictory evidence prevents acceptance. Do not suppress a finding or infer completion from documentation/file presence unless existence is the requirement.

## Context loading restrictions
Load the requirement registry, current phase report, tests and relevant evidence only. Do not duplicate large artifacts in handoff or repeatedly recompute unchanged evidence.

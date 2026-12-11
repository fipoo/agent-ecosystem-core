---
name: aec-security-performance
description: Use when assessing security or privacy risks, dependencies, secure configuration, reliability, or measurable performance claims.
---

# AEC security and performance

## Activation conditions
Use for security-sensitive changes, release assessment, dependency updates, privacy/data processing, performance claims, or reliability concerns.

## Required inputs
System boundaries, data classes, actors, dependencies/lockfiles, deployment configuration, threat assumptions, workload and measurable objectives.

## Scope
Test only authorized local or explicitly approved targets. Never request or print credentials. Avoid exposing debug ports or weakening controls. Distinguish an unavailable scanner from a clean scan.

## Procedure
1. Map trust boundaries, assets, threat actors, abuse cases and mitigations.
2. Review authentication, authorization, validation, injection, secrets, sessions, privacy, logging and least privilege.
3. Inventory dependencies and run maintained vulnerability tools where network/cache permits; record versions and limitations.
4. Establish CPU/memory/storage/network/latency baselines relevant to the workload.
5. Compare before/after measurements for optimization claims.
6. Classify findings by severity, evidence, impact and remediation; critical unresolved findings block release.

## Expected outputs
Threat model, dependency/security findings, performance baseline, mitigations, residual risks and verification evidence.

## Quality criteria and verification
Findings are reproducible and scoped; no credentials in logs; dependency audit states database freshness; performance claims have comparative measurements; critical gates affect acceptance.

## Failure handling
If audit feeds, scanners, permissions or workload data are unavailable, record the precise limitation and mark assessment incomplete rather than clean.

## Context loading restrictions
Inspect dependency manifests/lockfiles and security-sensitive paths only. Do not enumerate unrelated home files, secrets or personal data.

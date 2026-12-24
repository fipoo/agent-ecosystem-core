---
name: aec-dev-environment
description: Use when comparing toolchains, dependencies, builds, or interpreter behavior across IDEs, shells and CI.
---

# Dev Environment

## Activation conditions
Use when the same project behaves differently across shells, IDEs, containers or CI, or a dependency or toolchain fails to resolve.

## Required inputs
Collect the failing command, working directory, revision, expected result, first error, project manifests and a known working environment when available.

## Scope
Compare the selected project and its runtime. Keep global packages, user settings and unrelated repositories outside the repair.

## Procedure
1. Reproduce the smallest failing command and capture its exit code. Check project instructions, version pins, lockfiles and CI definitions.
2. Compare the actual executable, runtime version, working directory, architecture, selected environment and dependency resolution across both contexts. Inspect only necessary nonsecret settings.
3. Distinguish missing dependencies, PATH precedence, interpreter selection, stale artifacts, permissions and source defects. Change one variable at a time in an isolated checkout.
4. Prefer the project's pinned toolchain and documented install command. Preserve lockfiles unless a dependency change is required. Avoid global upgrades or deleting caches without evidence.
5. For persistent failures use the difficult-bug workflow to test competing hypotheses. Verify the minimal reproduction, then the affected build and regression suite.

## Expected outputs
Provide a concise environment comparison, first divergent step, project-scoped correction and repeatable verification command.

## Quality criteria and verification
Confirm the original command succeeds in the affected context and the known working context still passes. Record skipped platforms.

## Failure handling
If the other environment is inaccessible, identify the smallest missing observation. Do not claim a local reproduction proves a hosted result.

## Context loading restrictions
Use targeted version and path evidence. Exclude environment dumps, tokens and complete logs.

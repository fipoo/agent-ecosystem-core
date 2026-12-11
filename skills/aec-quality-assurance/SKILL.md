---
name: aec-quality-assurance
description: Use when planning or running risk-based tests, reviewing code or AEC skills, checking skill activation, investigating regressions, or collecting acceptance evidence.
---

# AEC quality assurance

## Activation conditions
Use for implementation verification, acceptance criteria, code or AEC skill review, skill routing/activation evaluation, test planning, regressions, release evidence and negative acceptance checks.

## Required inputs
Changed behavior, requirements/acceptance IDs, repository test/build tools, supported environment, risk level, and authorized test target.

## Scope
Test the actual implementation. Do not delete or weaken tests to get a pass, fabricate outcomes, or test unauthorized targets.

## Procedure
1. Link requirements and risks to test cases; define observable expected results before running checks.
2. Choose proportionate unit, integration, contract, E2E, architecture, accessibility, security and performance checks.
3. Execute focused checks against the current changed files, then appropriate regression/build/type/lint checks. Capture actual process exit codes and raw summaries.
4. Exercise failure conditions and verify they prevent acceptance when mandatory.
5. Review source changes and test gaps independently from author claims. For each finding, record the affected location, triggering input/state, observed versus expected behavior, impact, reproducibility and actionable correction. Treat missing evidence as an evidence gap unless a defect is demonstrated.
6. Record command/tool, environment, timestamp, expected and actual outcomes, counts, exit code, evidence location and limitations. Reuse evidence only when its inputs and scope still match.

## Skill review and activation checks

When reviewing an AEC skill or its routing, inspect the skill source and test actual activation where the client permits it. Assess:

- Trigger description: clear positive use cases and boundaries from neighboring skills.
- Procedure: actionable steps with observable checks, not only principles or repeated global policy.
- Coverage: required inputs, expected outputs, failure handling and context-loading limits.
- Conflicts and duplication: overlapping instructions, contradictory order, unnecessary context or workflow imposed on lightweight tasks.
- Evidence quality: claims supported by concrete files/lines or executed behavior; distinguish source review from live client activation.

Use a small activation matrix with ordinary direct phrasing, casual/implicit phrasing, a neighboring-skill case, and an unrelated negative control. Record expected skill routing, observed routing, false activations and missed activations. Do not treat a skill file, symlink, catalog entry or static format check as proof that a fresh CLI or VS Code session activated it. If a fresh client session is unavailable, mark live activation BLOCKED and report only the checks actually completed.

Where possible, have a fresh or separate review context inspect the implementation and evidence. If the same agent performs implementation and review, label it self-review and state that independence was not established.

## Expected outputs
Test plan, executed results, regression findings, coverage gaps, and evidence-linked acceptance status.

## Quality criteria and verification
Every mandatory criterion has a test or explicit blocked reason; totals reconcile to raw output; failures remain visible; findings have reproducible evidence; skill activation claims distinguish static checks from live client behavior; no unrun check is labeled passed.

## Failure handling
If a tool, fixture or environment fails, distinguish product failure from infrastructure blocker, preserve logs and continue independent tests.

## Context loading restrictions
Load relevant tests, changed modules and test configuration only. Reuse unchanged results only when their version/input scope still matches.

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

## Resource lifecycle
Every test or run that starts a long-lived resource (an app server, watcher, child process, browser, page, or browser context) must define its owner and teardown before launch.

- Prefer isolated, task-owned processes and browser contexts. Keep the process handle and, where supported, its process group or job object so cleanup targets only resources created by this run.
- Register cleanup before the test starts. Use the test runner's fixture/teardown or try/finally to close pages, contexts and browsers, stop servers and child processes, and reap them after success, assertion failure, exceptions, timeouts, and catchable interrupts.
- After teardown, verify that the owned process handles and browser sessions have exited. If cleanup fails, report the remaining owned handle and blocker; do not report the run as clean or start another browser session.
- Never use broad pkill, killall, or process-name matching to clean up Chrome. Do not terminate a browser or process the current task did not start.
- Forced termination such as SIGKILL cannot run cleanup handlers. State that limitation instead of claiming cleanup is guaranteed in that case.
- When the AEC CLI is available, run local tests that may start processes in the foreground with `aec test run --cwd PROJECT -- COMMAND [ARGS...]`. Do not background or detach the command. AEC returns the test result only after cleaning its owned process scope and writing the run record.
- AEC exposes `AEC_TEST_RUN_ID`, `AEC_TEST_RUN_DIR`, and `AEC_TEST_BROWSER_PROFILE` to the test. Direct Chrome launches are given a fresh profile; never pass the user's normal Chrome profile.
- Browser sessions opened through an MCP or other client-managed tool are outside the local process scope. Close the exact task-owned context, tab, or session through that provider before finishing; never try to clean it by process name.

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

## AEC acceptance evidence handoff

For AEC tasks, follow `core/ENGINEERING_RULES.md` for branch, documentation, Graphify, rights, and task order; this section defines the QA evidence handoff without repeating that lifecycle.

- Worker test proposals are not test results, and route recommendations are not proof of live skill activation. The coordinator owns acceptance: run and inspect the focused checks, then record the actual command, environment, expected and observed outcome, counts, exit code, and evidence pointer.
- After documentation is current, verify Graphify status, hash, query, and freshness against primary sources. A pre-change Graphify result cannot close acceptance.
- Report Hosted CI as `NOT RUN` unless the exact candidate run and required jobs were observed. Record the rights/provenance impact and any blocker/next action in the existing task record.
- Prepare a dependent task only after the current task passes its focused tests, documentation, and Graphify gate; otherwise keep the task `PARTIAL` or `BLOCKED`.

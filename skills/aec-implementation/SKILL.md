---
name: aec-implementation
description: Use when implementing or changing software, fixing bugs, refactoring, migrating data or dependencies, or debugging a production issue.
---

# AEC implementation

## Activation conditions
Use for coding, bug fixes, refactors, migrations, dependency changes, API/database work, and root-cause debugging.

## Required inputs
User goal, local instructions, affected source boundaries, approved requirements, relevant tests, runtime/build commands, and compatibility constraints.

## Scope
Make the smallest maintainable change that fixes the demonstrated cause. Preserve user changes and existing behavior unless approved otherwise. Minimize dependencies.

## Procedure
1. Inspect local instructions and the narrow relevant code path; record expected behavior and the observed failure with a concrete input/state.
2. Reproduce the failure before editing. Reduce it to the smallest reliable case and save the baseline output, trace or failing assertion.
3. Locate the earliest point where actual behavior diverges from expected behavior. Follow the data/control path across relevant boundaries instead of patching the final symptom.
4. List evidence, assumptions and candidate causes. Test one falsifiable root-cause hypothesis at a time with the smallest experiment; do not stack speculative edits.
5. Define expected behavior, edge/error states and applicable requirement/task IDs. Implement the smallest maintainable root-cause fix with clear boundaries, validation, type safety and secure defaults supported by the stack.
6. Review concurrency, resource lifetimes, rollback, backward compatibility and error reporting. Add or adjust a regression test that fails on the reproduced defect when practical.
7. Run the focused test first, then relevant regression/build/type/lint checks. Inspect actual exit codes and output; record exact commands, results and limitations.
8. Before completion, compare the change with acceptance criteria, inspect the final diff for unrelated scope and secret leakage, and update relevant docs and handoff.

## Systematic debugging rules

- Keep observed facts separate from hypotheses. A plausible explanation is not a confirmed cause.
- When reproduction is intermittent, record the triggering conditions and repeat enough times to characterize it; do not claim a fix from a single lucky run.
- If the failure cannot be reproduced, report the attempts and evidence, continue only with safe diagnostics, and do not present a speculative patch as root-cause repair.
- After a confirmed fix, verify the original reproducer, nearby edge cases and the narrow regression surface. Broaden checks according to change risk.
- If a verification command is blocked, distinguish that environmental limitation from product behavior and leave the affected claim unverified.

## Verify before completion

Completion claims must match observed behavior. Confirm the relevant check ran against the final changed files, its process exited successfully, and its output supports the stated result. If no test can cover the behavior, use a reproducible manual check and state that limitation. Never infer success from a test file, configuration, planned command or earlier run whose inputs have since changed.

## Expected outputs
Working source changes, focused tests, migration/rollback notes when needed, updated documentation, and verification evidence.

## Quality criteria and verification
Confirm the original reproducer changes as expected, the root cause is supported by evidence, edge states are handled, existing behavior stays intact, tests exercise the change, final verification matches final inputs, and no placeholder path is presented as complete.

## Failure handling
If the cause is not established, avoid speculative patches. If validation is blocked, state the exact missing tool/permission and do not claim the change verified.

## Context loading restrictions
Read only changed modules, immediate callers/interfaces and relevant tests. Avoid repository-wide rewrites and repeated scans.

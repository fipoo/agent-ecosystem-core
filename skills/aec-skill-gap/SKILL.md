---
name: aec-skill-gap
description: Use when a task needs a missing skill, an uncovered capability, or a decision to extend an existing workflow.
---

# Skill gap review

## Activation conditions
Use for an explicit skill gap review or a missing capability reported by routing. Ordinary feature work should use the relevant existing skills.

## Required inputs
Use the requested outcome, selected root, verified project evidence, available catalog and routing exclusions.

## Scope
Review the missing step within the selected project. Treat catalog descriptions as hints and inspect only the relevant procedure.

## Procedure
1. Identify the requested outcome and the specific step that lacks coverage. Confirm the selected root and verify the Graphify source against the project.
2. Check the bounded catalog and inspect the nearest relevant skill. Distinguish missing, disabled, ambiguous and unavailable skills. Respect explicit exclusions.
3. If an existing procedure covers the step, reuse it. If a trigger missed, correct the trigger and test a neighboring task. Extend a related skill before proposing a new one.
4. For a genuine gap, describe the missing step, expected evidence, activation conditions, exclusions and dependencies. Prefer a short local procedure with a distinct name.
5. Before adding a skill, check authorization, source, scope and rights. Use the managed lifecycle for approved sources. Keep third-party notices and never activate a disabled copy automatically.
6. Verify a positive prompt, a negative prompt, an adjacent workflow and a mixed request. Confirm the result through the hook and verify client loading separately when observable.

## Expected outputs
Report the uncovered step, existing coverage, proposed change and verification evidence. Identify unresolved dependencies without suggesting a silent replacement.

## Quality criteria and verification
Each proposed addition covers a demonstrated gap. Record expected and observed routes, including false positives and missed matches.

## Failure handling
If evidence is incomplete or copies conflict, report the specific uncertainty and defer selection. Ask for an approved source when a required skill is unavailable.

## Context loading restrictions
Use the prompt intent, relevant source pointers and a short catalog shortlist. Load a full skill only when its scope matches the task.

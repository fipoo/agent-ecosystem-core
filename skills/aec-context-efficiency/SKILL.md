---
name: aec-context-efficiency
description: Use when reducing context or tokens, avoiding repeated discovery, or handling long or repetitive sessions.
---

# AEC context efficiency

Keep the user's outcome and evidence intact while reducing irrelevant context and repeated work. Optimize for the fewest tokens needed to finish the task correctly, not the fewest tokens per individual reply.

## Activation conditions

Use when the user asks to save chat/agent tokens, a session is becoming long or repetitive, context limits are near, or project work risks repeated discovery and oversized tool output.

## Required inputs

Use the user's request, AEC/project instructions, relevant project memory, prior verified actions, and token/context counters only when the active client exposes them.

## Scope

Reduce avoidable context and repeated work while preserving user intent, project authority, privacy, approvals, and acceptance evidence. This skill does not control hidden platform prompts or guarantee billed-token savings.

## Procedure

1. **Locate the waste.** Identify whether the main cost is repeated project discovery, irrelevant instructions/files, large tool output, stale conversation history, unnecessary reasoning/detail, or repeated attempts. Do not guess savings without observable evidence.
2. **Load only useful context.** Follow AEC's project reading order. Read canonical memory and only the governing instructions, relevant skills, and source files needed for this task. Use bounded searches and targeted excerpts. Keep full output in files when available and refer to its path instead of echoing it into chat.
3. **Reuse verified work.** Check the current task record, memory, and prior command results before repeating scans or failed steps. Continue from the last verified state. Ask only when an unresolved detail could change the correct action or its risk.
4. **Choose the smallest adequate response.** Match detail to the request: give a direct answer for a simple question; include enough context, evidence, and caveats for consequential work. Avoid repeating the user's prompt or narrating routine tool calls.
5. **Compress long sessions only when useful.** Before a handoff, context reset, or clear continuation boundary, preserve: user goal and acceptance evidence; project path and governing rules; decisions and constraints; changed files; commands and observed results; failed hypotheses already ruled out; unresolved risks and the next concrete step. Keep exact identifiers, paths, numbers, and commands when they matter. Do not replace recoverable source facts with guesses or delete active-task details just to shorten a summary.
6. **Measure honestly.** Use actual client token/context counters when exposed. Otherwise describe the change as a context-efficiency improvement, not a measured token or cost reduction. Recheck task completion and quality after any compression or output reduction.

For Codex, when the AEC native usage hook is configured and active, use its per-turn counters only after the hook matches `session_id` and `turn_id` and reconciles response totals with the native turn snapshot. This is native token usage, not price or task-wide cost. If the hook is not active, the transcript is unavailable, or its schema/totals do not verify, report `UNMEASURED`; never replace it with a word/byte estimate. Do not claim Claude telemetry until equivalent native counters are verified.

## Quality criteria and verification

- Preserve the compact intent checkpoint, project-specific authority, approval boundaries, privacy constraints, and required verification.
- Dynamic skill selection stays per request; never load the entire skill catalog by default.
- A skill or memory is useful only when it reduces future rediscovery without adding more always-loaded context than it saves.
- Do not promise one-pass success or trade away correctness to minimize turns. Stop when the user's requested outcome is verified or a concrete blocker is reached.

## Expected outputs

Return the direct answer or completed work at the detail level the user needs. For long-session handoff, include only applicable fields from the shape below; report numeric token savings only from comparable counters.

## Failure handling

If counters are unavailable, say savings are unmeasured. If compression would discard a live constraint or evidence needed for the next step, keep that context and shorten elsewhere. If a useful context source is inaccessible, name the exact path or permission blocker.

## Context loading restrictions

Read only task-relevant AEC/project instructions, memory, skills, and source files. Do not scan unrelated projects, dump full catalogs, or load every skill/reference by default.

## Long-session handoff shape

```text
Goal / acceptance:
Project / authoritative context:
Decisions / constraints:
Changed files:
Verified actions and results:
Ruled-out attempts:
Open risks / unknowns:
Next action:
```

Use only fields that carry useful state; omit empty fields.

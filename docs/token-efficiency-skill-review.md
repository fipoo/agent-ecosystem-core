# Token and context efficiency skill review

Checked 2026-12-11. Star counts are GitHub repository-level snapshots; they change over time and do not measure a skill's effectiveness.

| Rank by repository stars | Skill/source | Stars observed | Relevant behavior |
|---|---|---:|---|
| 1 | [`context-optimization`](https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering/tree/main/skills/context-optimization), from [Agent Skills for Context Engineering](https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering) | 18.5k | Context budgeting, retrieval scoping, masking verbose observations, compaction, and measuring quality/cost effects. |
| 2 | [`token-optimization`](https://github.com/bm629/agent-skills/blob/main/skills/token-optimization/SKILL.md), from [bm629/agent-skills](https://github.com/bm629/agent-skills) | 9 | Triage across system prompts, history, tool output, loops, and verbosity; recommends measuring tokens per completed task. Its skill declares Codex support, but the repository is much less established by stars. |

The same top-ranked collection also includes [`context-compression`](https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering/tree/main/skills/context-compression) for long-session summaries and handoffs. It shares the top collection's 18.5k repository stars; those stars do not belong to that individual skill.

## AEC decision

AEC uses the upstream material as research input and keeps its own concise first-party workflow in [`skills/aec-context-efficiency/SKILL.md`](../skills/aec-context-efficiency/SKILL.md). It combines selective context loading with loss-aware session handoffs and preserves AEC project authority, approvals, privacy, and verification rules. AEC routes to it only when a user asks for token/context efficiency or the work shows long-session/repetition symptoms, so ordinary prompts do not incur the full skill instructions.

The upstream skill folders were not installed: the AEC-managed dry-run stopped at GitHub DNS resolution before writing files. Native Codex/Agent skill links also remain governed by the existing AEC setup permissions; this review does not claim either external skill was installed or activated.

## Limits

- A skill can reduce avoidable context loading and repeated work in an agent workflow; it cannot control hidden platform prompts or guarantee lower billed tokens.
- Report measured token/cost savings only when the active client exposes comparable before/after counters. Otherwise report the concrete workflow change without a numeric savings claim.
- Optimize total tokens per correctly completed task, not just token count per reply; premature compression can discard constraints or force rediscovery.

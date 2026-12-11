---
name: aec-product-requirements
description: Use when clarifying a product idea, researching users or business needs, defining scope and success measures, or creating PRDs, SRSs and traceability.
---

# AEC product requirements

## Activation conditions
Use when a user introduces or changes a product concept, asks for requirements, PRD/SRS, scope, acceptance criteria, user journeys, or traceability. For routine code changes, load only if requirement intent is unclear or acceptance needs repair.

## Required inputs
Capture the user's source wording, intended outcomes, known users, constraints, approvals, existing project facts, and any relevant research. Treat absent information as unknown; do not fabricate research, metrics, approval, or history.

## Scope
Preserve source intent and separate USER_APPROVED, PROPOSED, ASSUMED, OPEN, and REJECTED information. Do not start substantial implementation before required product and architecture decisions are approved.

## Procedure
1. Preserve the original concept verbatim and establish its version/owner/status.
2. Identify problem, objectives, users, needs, journeys, constraints, risks, privacy and success measures; mark unknowns.
3. Propose scoped improvements and meaningful alternatives without silently accepting them.
4. Create stable IDs for objectives, requirements, acceptance criteria, tasks, tests and risks.
5. Write testable functional and nonfunctional requirements, rules, stories and acceptance criteria.
6. Generate PRD, linked SRS and traceability rows proportionate to project complexity.
7. Cross-check each requirement against source intent, measurable verification and approval state.

## Expected outputs
PRD/SRS sections that apply, open questions, proposals, approval history, traceability matrix, and concise scope/verification notes.

## Quality criteria and verification
Check section completeness; unique stable IDs; measurable wording; linked PRD-to-SRS references; explicit approval labels; no empty headings masquerading as content; acceptance criteria with a verification method. Verify links and representative generated outputs.

## Failure handling
If intent conflicts, evidence is missing, or decisions need approval, record the conflict/open question and continue independent work. Do not convert a proposal into an approved requirement.

## Context loading restrictions
Load only relevant concept, requirements, project index and approval records. Do not read unrelated source files or reload unchanged documentation.

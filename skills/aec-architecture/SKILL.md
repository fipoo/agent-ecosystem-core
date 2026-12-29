---
name: aec-architecture
description: Use when designing or reviewing system architecture, components, APIs, data models, integrations, deployment boundaries, reliability or consequential technology choices.
---

# AEC architecture

## Activation conditions
Use for new systems, material boundary changes, API/data design, integration choices, scaling/reliability decisions, or reverse engineering architecture.

## Required inputs
Approved product and software requirements, constraints, current stack/source evidence, operating environment, security needs, and known service-level goals. Label missing inputs.

## Scope
Design the smallest architecture that satisfies approved requirements. Do not introduce microservices, distributed infrastructure, databases, vendors or dependencies without a requirement-backed reason.

## Procedure
1. Define users/external systems, trust boundaries and context diagram.
2. Decompose components by responsibility; map data flow, interfaces, persistence and failure behavior.
3. Compare viable technology choices against complexity, cost, security, performance, reliability, maintainability, DX and hardware.
4. Define API contracts, data model, validation, state transitions and integration failure modes where applicable.
5. Address deployment, observability, backup/recovery, scaling and security boundaries proportionately.
6. Record consequential choices as ADRs with status, alternatives and consequences.
7. Link components and contracts to stable requirement IDs.

## Expected outputs
Architecture overview, context/components/data flows, stack evaluation, API/data/integration contracts, deployment/reliability notes and ADRs as applicable.

## Quality criteria and verification
Check requirements coverage, clear responsibilities, no unexplained infrastructure, coherent contracts, failure cases, threat boundaries and ADR status. Validate diagrams/links and representative interfaces against implementation.

## Failure handling
If load, privacy, cost or deployment constraints are unknown, provide bounded alternatives and mark the decision OPEN. Escalate materially consequential choices for approval.

## Context loading restrictions
Read only relevant requirements, existing architecture, manifests and interfaces. Do not load the full source tree when diagrams or targeted contracts suffice.

## AEC architecture evidence handoff

For architecture work inside AEC, follow `core/ENGINEERING_RULES.md` for the branch and closeout order; this section adds architecture-specific evidence and does not impose AEC repository process on selected external projects.

- Keep `ARCHITECTURE.md` as the current state and link requirement IDs to source-backed components, interfaces, and trust boundaries.
- For an accepted AEC change, link the relevant per-update record under `docs/architecture-updates/`, keep `docs/architecture-updates/INDEX.md` and README links current, and record the Mermaid delta or why the flow is unchanged with source pointers.
- Hand the coordinator the changed components/contracts, unresolved decisions, source pointers, and Mermaid delta/no-change rationale. The coordinator owns tests and Graphify closeout; do not declare acceptance from a diagram or skill edit alone.
- This handoff does not authorize commit, push, merge, or publish, including `main`; follow the separate authorization rule in `core/ENGINEERING_RULES.md`.

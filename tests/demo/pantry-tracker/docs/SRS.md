# Software Requirements Specification — Pantry Tracker demo

Status: `USER_APPROVED` for isolated demo scope only. Related PRD: `docs/PRD.md` v1.0. Purpose: specify verifiable local inventory behavior.

## Definitions
- Item: one pantry entry with generated ID, name, and integer quantity.
- Demo user: the single local browser user; no authenticated identity exists.
- Loopback: HTTP service bound to `127.0.0.1` on the local machine.

## System context, actors and environment
One local browser user; loopback HTTP server in Python 3; SQLite file on local disk; no remote services. External exposure is not supported.

## Functional requirements
- FR-001 (`PRD-001`): `GET /api/items` returns 200 JSON `{items:[{id,name,quantity}]}` ordered by ID; empty storage returns `[]`.
- FR-002 (`PRD-002`): `POST /api/items` accepts JSON `{name:string,quantity:integer}`; trims name; accepts 1–80 chars and quantity 1–999; returns 201 with generated ID.
- FR-003: malformed JSON, missing/non-string name, blank/overlong name, non-integer/out-of-range quantity return 400 and do not create rows.
- FR-004 (`PRD-003`): `DELETE /api/items/{id}` deletes one existing ID and returns 200; unknown valid ID returns 404; malformed ID returns 400.
- FR-005: unknown routes return 404 JSON.
- FR-006 (`PRD-004`): browser communicates through same-origin API and renders empty, list, validation/request error and success states.
- FR-007 (`PRD-005`): item name is assigned as text content; no dynamic value is interpreted as HTML/script.

## Non-functional requirements
- NFR-001 (`ASSUMED`): API p95 latency <300ms at 100 seed rows on the recorded local machine. Verify with a script; target applies only to this fixture.
- NFR-002: page supports viewport widths 360px and 1280px without horizontal overflow.
- NFR-003: every input has an associated label; interactive controls are keyboard-focusable; focus is visible; errors are announced via `role=alert`.
- NFR-004: server binds to `127.0.0.1` by default; request body ≤4096 bytes; SQL values use parameter binding.
- NFR-005: no external requests, telemetry, credentials, cookies or third-party runtime dependencies.

## Interfaces, data and business rules
GET/POST `/api/items`; DELETE `/api/items/{id}`. `Content-Type: application/json`; error shape `{error:string}`. SQLite `items(id INTEGER PRIMARY KEY, name TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 999))`. BR-001..004 are specified in PRD.

## State transitions
Create: absent → persisted row → rendered list. Delete: persisted row → removed → list refresh/empty state. Invalid requests leave storage unchanged.

## Error handling and security
Malformed bodies and unsupported values return controlled JSON errors. Unknown item deletion returns 404. SQLite failures return a generic 500 JSON error without exposing paths or exception details; the browser announces request errors in its alert region. No stack traces or submitted data are logged. Parameterized SQL, field bounds, loopback bind, inert text rendering.

## Constraints and compatibility
Python 3 standard library + SQLite; Chrome is the verified browser. No deployment, multi-user behavior, cloud or migration compatibility is promised.

## Acceptance and verification
AC-001..007 are authoritative in `docs/PRD.md`. TEST-001..008 in `docs/TEST_PLAN.md` cover API, UI, validation, XSS inertness, responsive and accessibility checks.

## Traceability
OBJ-001 → PRD-001..005 → FR-001..007/NFR-001..005 → ADR-001/002 → TASK-001..004 → source → TEST-001..008 → AC-001..007 → recorded evidence.

# Test plan

| ID | Requirements / AC | Test | Expected |
|---|---|---|---|
| TEST-001 | FR-001, AC-001 | Empty list API/UI | Empty array and guidance visible |
| TEST-002 | FR-002, AC-002 | Trimmed valid create | 201; normalized item appears |
| TEST-003 | FR-003, AC-003 | Invalid payload matrix | 400; no row created |
| TEST-004 | FR-004, AC-004 | Delete existing/missing/malformed ID | 200/404/400 and correct storage |
| TEST-005 | FR-006, AC-004 | Browser add/remove interaction | UI and API state agree |
| TEST-006 | FR-007, AC-005 | Markup-like item name | Visible inert text; no script execution |
| TEST-007 | NFR-002..003, AC-006..007 | Chrome responsive/keyboard/DOM checks | Layout fits; labels/focus/alert present |
| TEST-008 | NFR-001 | 100-row local API timing sample | p95 <300ms in stated environment |

Capture commands, exit codes and results in `reports/DEMO_LIFECYCLE/artifacts/`.

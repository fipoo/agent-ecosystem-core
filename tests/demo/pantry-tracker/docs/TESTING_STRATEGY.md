# Testing strategy

## Scope and risks

Test bounded request parsing, validation, SQLite persistence, API status/headers, malformed and oversized payloads, inert rendering, responsive/accessibility contracts and regression of CRUD behavior. The synthetic app stores local demo data only.

## Levels

- Unit/domain: validation and database constraints.
- Handler/integration: create/list/delete, unknown routes, errors, size limits and headers.
- Browser/E2E: required for release; currently BLOCKED because the browser host is unavailable and Chrome headless cannot start in this environment.
- Security: request size/input limits, parameterized SQL and inert DOM rendering are covered by tests; dependency vulnerability audit is BLOCKED by DNS and absence of a lockfile.
- Performance: `tests/benchmark.py` measures 50 reads over 100 rows; see installation demo performance output.

## Acceptance

A mandatory test failure blocks acceptance. A skipped or blocked browser/security check is not a pass. Record command, environment, counts, exit code and output with each run.

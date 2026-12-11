# Architecture

Single-process, loopback-only HTTP service. Python `ThreadingHTTPServer` serves one static HTML page and same-origin JSON endpoints. SQLite provides local persistent storage. The browser handles form interaction and list rendering; backend validates every write. No background workers, microservices, cloud services or build pipeline are justified for this test scope.

Trust boundary: local browser and loopback server are trusted only for single-user demo use. Inputs cross the HTTP boundary and are validated server-side. SQL uses bound parameters. UI inserts all returned item fields through text nodes. Failure modes: invalid JSON/fields (400), missing item (404), unavailable SQLite/server (visible UI error). Operational rollback is deletion of disposable DB and stopping local server.

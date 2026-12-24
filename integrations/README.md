# Integration evaluation
AEC evaluates integrations on demand. No MCP server is installed or reconfigured by default. Existing Codex MCP inventory is user-managed and preserved. Context7, Playwright, Chrome DevTools, GitHub, Git and local execution are assessed in reports/INTEGRATION_REPORT.md. Authentication is never read or printed.

Image generation is a client-provided capability, not an AEC service. See [image-generation.md](image-generation.md) for the runtime architecture, built-in image tool path, explicit-only CLI fallback, output handling and limits.

For isolated project browser tests, the per-task AEC Chrome bridge, and opt-in attachment to a user's already-open Chrome, see [browser-testing.md](browser-testing.md). The dedicated AEC profile is configured per device and keeps its own site logins; attaching to everyday Chrome remains a separate client-managed flow requiring the user's Chrome Remote Debugging toggle and per-session approval.


For the complete installed AEC runtime, command, state, and trust-boundary map, see [../ARCHITECTURE.md](../ARCHITECTURE.md).

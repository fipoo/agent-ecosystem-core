# ADR 0003: Use a dedicated local Chrome profile as the AEC browser bridge

- Status: Accepted
- Date: 2026-12-14

## Context

The user's existing Chrome bridge depended on manual Remote Debugging activation and session approval. They want AI clients to act in a browser for task-directed work across their devices, while preserving useful site sessions such as Telegram Web. Reusing everyday Chrome would expose unrelated browsing state and require a device-specific debugging setup.

## Decision

- Provide `aec browser status`, `aec browser setup`, and `aec browser remove` for Codex and Claude Code CLI clients.
- Register the pinned third-party `chrome-devtools-mcp@1.16.0` through each installed client's own user-level MCP command. Do not vendor the package or install Node, Chrome, or client applications automatically.
- On Windows, configure the MCP command as `cmd /c npx ...` to support the Windows command shim used by Node/npm clients.
- Use a separate persistent Chrome profile in the OS-specific AEC state directory, with an absolute `AEC_BROWSER_PROFILE` override. Refuse a profile that overlaps the normal Chrome data directory or is non-empty and lacks AEC's marker.
- Launch Chrome only when the client first calls a browser tool. Use local stdio, disable usage statistics and CrUX lookups, and close the launched browser after 10 minutes idle by default. Preserve cookies and sign-in state across browser closes.
- Share the profile between Codex and Claude on one device, but document that only one browser process can use the profile at a time. Each device requires its own setup and site sign-in.
- Remove only an unchanged AEC-owned client entry. Keep the browser profile and its site data when removing the MCP registration.
- Route browser-control requests to `aec-desktop-bridge`; leave UI implementation and visual/accessibility review to `aec-uiux-browser` when relevant. The active client remains responsible for choosing and executing tools based on the task.
- Limit the promise to Chrome pages on Linux, macOS, and Windows when Python 3.11+, Chrome, a supported client, and Node/npm (`npx`) with Node v20.19+, v22.12+, or v23+ are present. Native app, screen, video-editing, and remote-computer control need separate desktop integrations and permissions.

## Alternatives

- Attach to the everyday Chrome profile through Remote Debugging: rejected as the default because it requires opening a sensitive debugging path and exposes unrelated session data.
- Use an isolated temporary profile: rejected for this task because Telegram Web and other sites would require frequent sign-ins and would not retain the user's intended sessions.
- Add a persistent AEC daemon or network debugging service: rejected because it increases resource use and expands the access boundary.

## Consequences

- Codex/Claude can launch a dedicated browser without toggling Remote Debugging on everyday Chrome. First-use site sign-in is still required.
- Cookies, browsing history, and site sessions are local to the dedicated profile and remain after Chrome exits. Telegram Secret Chats tied to another Telegram session are not imported into Telegram Web.
- The AI client configuration remains installed between turns; Chrome closes after inactivity rather than AEC removing MCP configuration at each turn. AEC has no universal client task-completion hook.
- The MCP package is third-party code fetched by `npx` at runtime and is not an AEC package dependency or part of AEC Git.
- Setup configuration is not proof that a fresh client exposed the tool or that a browser action succeeded. Native macOS and Windows verification is separate from Linux implementation checks.

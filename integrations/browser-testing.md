# Browser testing and an existing Chrome session

AEC supports three browser paths with different ownership boundaries:

| Goal | Path | Browser session |
|---|---|---|
| Run a project's repeatable browser tests | `aec test run --cwd PROJECT -- COMMAND` | AEC launches Chrome with a private, temporary profile and removes it after cleanup. |
| Let Codex or Claude act in a task-specific Chrome session | `aec browser setup --client codex|claude|all` | The client launches a persistent AEC-only profile when a browser tool is called; Chrome closes after idle timeout and site login state remains. |
| Inspect or test a page already open in the user's Chrome | The active client must expose Chrome DevTools MCP with `--auto-connect` enabled | Chrome connects only after the user enables Remote Debugging and accepts Chrome's session prompt. |

## AEC browser bridge for task-based AI control

For an opt-in browser that Codex or Claude can launch as needed without attaching to the user's everyday Chrome profile, run this once on each device:

```sh
python3 scripts/aec browser status
python3 scripts/aec browser setup --client all --dry-run
python3 scripts/aec browser setup --client all
```

`all` configures the installed Codex and Claude Code CLIs. Use `--client codex` or `--client claude` to configure one. Setup adds the local `aec-browser` Chrome DevTools MCP server to each selected client's user-level configuration and backs up a config file before editing it. It does not install Node.js, Chrome, Codex, or Claude Code, and it does not open Chrome. Node must be v20.19+, v22.12+, or v23+ for the pinned package; `aec browser status` checks this before setup. Restart/reload the client after setup. The third-party `chrome-devtools-mcp@1.16.0` package is downloaded by `npx` when that client first starts the server; it is not bundled in AEC's Git tree.

On Windows, AEC uses `cmd /c npx` for the MCP launcher because Windows clients may not launch the `npx` command shim directly. This is a process-launch compatibility detail; the MCP still communicates with the AI client over local stdio. See the [Chrome DevTools MCP Windows troubleshooting guidance](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/main/docs/troubleshooting.md).

The server launches Google Chrome on the first browser-tool call with a separate persistent profile under AEC's OS-specific state directory. Set `AEC_BROWSER_PROFILE` to an absolute path to choose another AEC-only profile. On first use, sign into Telegram Web or other sites in that AEC Chrome window. Login state persists on that device when Chrome closes; each device needs setup and sign-in. The profile is shared by Codex and Claude on the same device. Avoid starting both clients' browser sessions at once because Chrome locks an active profile. Chrome DevTools MCP closes its launched browser after 10 minutes with no tool calls by default; `--idle-timeout 5m` or another positive `s`, `m`, or `h` duration can be selected at setup. This timeout ends the browser process but preserves the profile and logins. It does not remove the client MCP entry at the end of each AI turn.

The AEC profile is separate from everyday Chrome and has its own cookies, history, and extensions. The bridge uses local stdio between the AI client and MCP; it does not expose port 9222 to the network. Use `aec browser remove --client all` to remove only an unchanged AEC MCP entry from installed clients. This leaves the browser profile and site logins intact; remove that profile manually only if you also want its local browsing data deleted. `aec browser status` shows configuration and prerequisites but does not prove the client has reloaded, the browser opened, or a site action succeeded.

This path is intended for Linux, macOS, and Windows with Python 3.11+, Node/npm (`npx`) on a supported Node version, Google Chrome, and at least one supported client. It can operate pages exposed by Chrome DevTools MCP. It does not give AI universal control of native desktop apps, the monitor, video editors, or another device. Such work requires a separate desktop-control integration and the active OS/client permissions. Telegram Web does not inherit Telegram Secret Chats bound to another session.

## Attach to the user's Chrome

Chrome 144 and later supports Chrome DevTools MCP auto-connect. It does not attach just because Chrome DevTools MCP is installed: configure the existing client-managed server with `--auto-connect`, open `chrome://inspect/#remote-debugging` in Chrome, enable Remote Debugging, and approve Chrome's per-session prompt. The prompt is the user's control over access to the running Chrome profile. A connected debugging client can inspect pages and use the active profile, including authenticated sessions; treat it as access to that browser session. See [Chrome DevTools MCP configuration](https://developer.chrome.com/docs/devtools/agents/get-started/configuration) and [Chrome's remote-debugging security guidance](https://developer.chrome.com/blog/remote-debugging-port).

In this permission-based auto-connect mode, Chrome may return HTTP 404 for legacy endpoints such as `/json/version` and `/json/list`. That response alone does not mean Remote Debugging is disabled or that port 9222 is wrong; the MCP server uses Chrome's `DevToolsActivePort` WebSocket and session-approval flow. Do not switch this same-profile setup to `--browser-url` or expose the normal profile through a raw debugging endpoint. If `list_pages` still times out or shows only an unrelated blank page after the client reloads, report **BLOCKED** and ask the user to check the Chrome approval prompt and reload the configured MCP server. See the [auto-connect advanced usage](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/main/docs/advanced-usage.md).

Before interacting, ask the active Chrome DevTools MCP tool to list pages and verify the user's intended URL or title. `about:blank`, a Playwright-owned page, or a separate MCP browser is not evidence that the user's Chrome is attached. If several pages match, ask which one to use. Do not navigate or change page state until the requested target is clear. After an authorized action, verify its specific result from the live URL or page DOM and report what was observed.

## Accuracy and resource limits

- Check that the attach-capable tool is actually exposed in the current client session. Report **BLOCKED** if it is missing, still lists only an unrelated/blank page, or Chrome has not granted the session.
- Use bounded page listings and focused DOM reads for ordinary checks. Capture screenshots, console output, or performance traces only when they answer the user's request; do not keep polling or tracing in the background.
- Keep project test runs isolated with `aec test run`. Never pass the user's normal Chrome profile to that runner.
- Do not enable Chrome Remote Debugging, approve a prompt, or attach a browser on the user's behalf. Tell the user which Chrome setting or consent step is pending.
- On Chrome versions before 144, use a fresh isolated browser for automation. Do not expose the normal profile through a raw debugging port; Chrome 136 and later ignores remote-debugging flags when they target the default data directory.

Current local setup note: Codex's existing Chrome DevTools MCP entry uses `--auto-connect`; that option alone does not turn on Chrome Remote Debugging or grant access. Reload the client/MCP server after changing its configuration. A successful connection and test still require a live page list, the user's Chrome approval, and verification against the intended page. A 404 from the legacy HTTP endpoints is expected in Chrome's permission-based auto-connect flow and is not a connectivity verdict by itself.

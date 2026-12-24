---
name: aec-desktop-bridge
description: Use when checking or operating desktop applications through an available MCP or accessibility backend, including bridge setup, capability checks, screenshots or user-requested interactions.
---

# AEC desktop bridge

## Activation conditions

Use when the task concerns the AEC desktop MCP bridge, local application discovery, desktop screenshots, user-requested interaction with an application, or setup/use of AEC's persistent local Chrome bridge. For browser work, use the browser tool exposed by the active client; use `aec-uiux-browser` as support for UI implementation or visual/accessibility review.

## Required inputs

The active client and its exposed tools, operating system/session type when observable, the target application or window, the requested read or write action, and relevant user authorization. Treat unavailable platform or permission facts as unknown.

## Scope

A skill describes a workflow; it does not grant OS privileges, activate MCP servers, cross a sandbox, unlock an app, or guarantee access to every installed application. Use only capabilities exposed and permitted in the current session. Never infer successful operation from a configuration file, package installation, or tool name alone.

## Procedure

### AEC browser bridge

1. For a setup, removal, or status request, use `aec browser status` first. Setup is explicit and per device: `aec browser setup --client codex|claude|all`. Use `--dry-run` to preview config changes. Do not install Node.js, Chrome, or client software automatically.
2. The AEC bridge is named `aec-browser` and launches a separate, persistent Chrome profile under AEC's local state directory (or the absolute `AEC_BROWSER_PROFILE` override). It never attaches to the user's everyday Chrome profile and never enables a remote-debugging port. The active AI client opens it only when a browser tool is called.
3. On first use, the user must sign into sites in the AEC Chrome window. The profile is local to this device, shared by Codex and Claude, and excluded from Git. Closing Chrome after 10 minutes idle preserves cookies/login state. Each device needs its own setup and sign-in. Do not promise Telegram Secret Chats or other device-bound sessions will transfer to Telegram Web.
4. Use only `aec-browser` for this isolated AEC profile. Do not use another auto-connect MCP entry unless the user explicitly asks to inspect their everyday Chrome. Do not run Codex and Claude browser sessions against the same profile simultaneously; the Chrome profile can be locked by one browser process.
5. Before interaction, inspect the live page list and confirm the intended site/tab. Perform only actions covered by the user's task. Ask for immediate confirmation before consequential actions such as sending messages, deleting, purchasing, or publishing. After the task, close only task-created tabs/pages where supported; the MCP's idle timeout closes its Chrome process after inactivity. AEC has no per-turn client hook to remove the MCP configuration automatically.
6. If the current client does not expose `aec-browser`, report that setup may require a client reload and do not claim control. `aec browser status` proves configuration only; it does not prove live attachment or an action succeeded.

The browser setup supports Linux, macOS, and Windows when Python 3.11+, Google Chrome, Codex and/or Claude Code, and Node/npm (`npx`) with Node v20.19+, v22.12+, or v23+ are installed. It covers Chrome browser tasks. It does not provide universal native-app control, screen capture, video editing, or remote access to another computer; those require a separately exposed and permitted desktop backend.

1. Inspect the active session's actual tool inventory. If a desktop MCP doctor or capability probe exists, call it read-only and record its reported backend and limitations.
2. Start with read-only discovery. Enumerate windows and identify the intended target using observable title/process metadata; do not focus or activate a window unless the user asks.
3. For app-level QA or accessibility checks, request a scoped accessibility tree for the target app or window. Record its raw node count and whether traversal was truncated. Treat an empty or truncated tree as an app-specific limitation, even when a global doctor reports accessibility support; do not repeatedly retry an unchanged result.
4. Before visual capture, identify the exact intended window through read-only window discovery and record its `window_id`, app ID, and title. Do not request or inspect a screenshot until the exact target window is known. An app identifier alone does not prove that a screenshot is window-bounded; `can_capture_screenshots: true` proves capture availability only.
5. Request a screenshot only through a tool that accepts the exact window target. Before analyzing pixels, compare returned `window_context` with the requested window ID. Treat `window_context: null`, a mismatch, or missing scope metadata as unscoped. Discard an unscoped image without inspecting, saving, or describing its contents. Do not retry with a display-wide capture; mark visual QA unverified and continue with an app-native test or a user-operated check. Never save or share screenshots unless requested, and avoid exposing notifications, credentials, or unrelated personal content.
6. Before any click, typing, keypress, window activation, or other state change, confirm that the user requested that action and that it stays within the named task. For consequential actions such as sending, deleting, purchasing, publishing, or changing security settings, obtain clear confirmation immediately before the action.
7. Execute the smallest action sequence supported by the exposed tools. Check the visible postcondition; do not claim success from a submitted input alone.
8. When a capability is absent or blocked, report the exact missing capability or observed error. Prefer the app's own test suite or a narrow app-specific MCP/API/CLI, then an available browser or accessibility integration. If no authorized tool covers the check, record the gap and give user-operated steps. Never switch to an unrelated channel, bypass permissions, or start an unreviewed background service as a fallback.

## Expected outputs

A capability table naming the client/session, app or window, action actually attempted, observed result, permission/backend limits, and fallback. Label user-reported results separately from actions independently performed in the current session.

## Quality criteria and verification

Distinguish configuration, window discovery, app-scoped accessibility, screenshot scope, focus, input, and application-level success as separate claims. For tree checks, record the target, node count, truncation state, and fallback. Use a fresh-session check for activation when possible. Verify a read-only call and window-scoped screenshot independently before claiming those routes work. Treat an image as app evidence only when its returned scope matches the requested window; an unscoped image is not evidence and must not be analyzed. Test write actions only when explicitly requested and report the visible postcondition. Use negative controls for unrelated apps and requests when evaluating skill activation. Never claim universal application or cross-platform coverage from one backend test.

## Failure handling

If tools are missing, a doctor reports unavailable capabilities, or the OS/session boundary denies access, stop at that boundary and preserve the exact limitation. Do not repeatedly retry an unchanged denial. Explain which supported fallback was checked and what remains user-operated or unverified.

## Context loading restrictions

Read only the active MCP/tool documentation, relevant OS/backend guidance, and target application context needed for the requested action. Do not inspect unrelated windows, files, app data, or secrets.

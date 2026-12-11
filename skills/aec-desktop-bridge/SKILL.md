---
name: aec-desktop-bridge
description: Use when checking or operating desktop applications through an available MCP or accessibility backend, including bridge setup, capability checks, screenshots or user-requested interactions.
---

# AEC desktop bridge

## Activation conditions

Use when the task concerns the AEC desktop MCP bridge, local application discovery, desktop screenshots, or user-requested interaction with an application. Do not use for ordinary browser automation when a browser-specific skill and browser tool are the right fit.

## Required inputs

The active client and its exposed tools, operating system/session type when observable, the target application or window, the requested read or write action, and relevant user authorization. Treat unavailable platform or permission facts as unknown.

## Scope

A skill describes a workflow; it does not grant OS privileges, activate MCP servers, cross a sandbox, unlock an app, or guarantee access to every installed application. Use only capabilities exposed and permitted in the current session. Never infer successful operation from a configuration file, package installation, or tool name alone.

## Procedure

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

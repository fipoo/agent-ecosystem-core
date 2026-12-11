---
name: aec-uiux-browser
description: Use when building or reviewing user-facing interfaces, responsive layouts, accessibility, visual consistency or browser-tested interactions.
---

# AEC UI/UX and browser

## Activation conditions
Use for user-facing feature work, visual changes, responsive layout, accessibility, design systems, and browser acceptance.

## Required inputs
Approved design references and product journeys when available, target devices/browsers, existing component conventions, accessibility needs, and a runnable application.

## Scope
Preserve approved visual intent. Do not substitute an unrelated generic design. Treat static analysis and generated images as insufficient evidence of an operational UI.

## Procedure
1. Inspect existing components, tokens, typography, layout and interaction patterns.
2. Map user flow and loading, empty, error, disabled and focus states.
3. Implement reusable components with responsive behavior, semantic structure, keyboard support and accessible names/state.
4. Run the delivered app/file in an actual browser when available.
5. Inspect DOM, computed layout, console, network failures, interactions, keyboard/focus, viewport sizes and accessibility.
6. Compare against approved references and capture real screenshots/evidence.
7. For standalone HTML, test the exact delivered file and file:// behavior if required.

## Expected outputs
Consistent UI implementation, interaction/accessibility coverage, actual browser evidence and known visual limitations.

## Quality criteria and verification
Verify actual interactions, responsive layouts, focus order, labels, contrast/state communication, no console/network failures, and consistency with references. Screenshot appearance alone does not prove functionality.

## Failure handling
If browser access, runtime or reference is unavailable, run static checks and tests but mark browser acceptance BLOCKED with the exact blocker.

## Context loading restrictions
Load only relevant design system, flows, component code and reference images. Avoid unrelated backend docs unless they affect displayed states.

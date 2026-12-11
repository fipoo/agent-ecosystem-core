# Image generation integration

## Purpose

AEC can guide an agent to create or edit raster assets and integrate them into a selected project. The image model and generation tool belong to the active AI client; AEC provides routing and project-level workflow only.

## Current architecture

```mermaid
sequenceDiagram
    actor User
    participant Client as Active AI client
    participant AEC as AEC image skill
    participant ImageSkill as Client imagegen skill
    participant Tool as Built-in image tool
    participant Project as Selected project
    User->>Client: Request image or image edit
    Client->>AEC: Route AEC project image work
    AEC->>ImageSkill: Use when available in this session
    ImageSkill->>Tool: Generate or edit raster asset
    Tool-->>Client: Image result (client-managed output)
    Client->>Project: Copy selected asset and update consumers
    Client-->>User: Show result and report saved path
```

The image tool is not an AEC daemon, MCP server, dependency, or entitlement. Tool availability is determined by the current client/session. AEC must check the active session before claiming it can generate an image.

## Supported execution paths

1. **Built-in client tool (default):** use the client’s `imagegen` skill and built-in image tool. In Codex, the bundled `imagegen` skill describes this path; it does not require `OPENAI_API_KEY`. The tool/runtime owns model selection. AEC does not set or promise a model version.
2. **CLI/API fallback (explicit opt-in only):** use only when the user specifically requests the CLI/API route and the active client provides its supported image-generation script. It requires local API credentials, normally `OPENAI_API_KEY`, and its own dependencies/network access. Never read, print, store, or prompt the user to paste credentials into chat. If unavailable, explain the limitation and stop; do not silently switch paths.

## Output handling

- A preview may be shown inline and remain in the client’s generated-image directory.
- For a project asset, save the selected result inside the selected project, not only in a client cache. Follow the client image skill’s exact output path and copy/move rules.
- Use a new filename by default; do not overwrite an existing asset without explicit instruction.
- Update any UI, documentation, or manifest that consumes the image, then inspect the rendered result at the target size/context.
- Keep vector, diagram, and code-native visuals in the project’s established SVG/HTML/CSS/canvas system when that is the better fit.

## Trust and verification boundaries

AEC’s skill does not grant filesystem access, client tool access, account entitlements, or API credentials. Do not send private project imagery or sensitive data to an external model without the user’s direction. Report whether the image tool was actually exposed, which path was used, where the selected result was saved, and what rendering checks ran. A skill file or catalog entry alone is not proof of live image generation.

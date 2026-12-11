---
name: aec-image-generation
description: Use when an AEC project needs a generated or edited raster image saved and integrated into project files; route work through the active image tool and record its limits.
---

# AEC image generation

AEC coordinates image work; it does not provide or install an image model. Read [`integrations/image-generation.md`](../../integrations/image-generation.md) for the runtime architecture and current boundaries.

## Activation conditions

Use when a selected AEC project needs a generated or edited raster asset. For vector graphics, diagrams, code-native UI, or assets that should remain editable in the repository, use the project’s native SVG, HTML, CSS, canvas, or other established workflow.

## Required inputs

The selected project and intended asset location; whether the request is a new image or edit; the user's prompt and constraints; any reference or edit-target images and their roles; and the image tool actually exposed by the active client. Treat unavailable tools or permissions as unknown until checked.

## Scope

AEC provides routing and project integration guidance only. It does not install or select a model, grant filesystem or client access, provide account entitlements, or store API credentials. AEC skill discovery alone does not prove image generation is available in this client.

## Procedure

1. Check whether the active session exposes the built-in `imagegen` skill and image-generation tool. If available, use that path by default and follow the client skill for prompting, generation, edits, and output handling.
2. If the built-in tool is unavailable, say so. Use a CLI/API fallback only when the user explicitly requests that path and the active client provides its supported script and local credentials. Never ask for keys in chat or copy them into project files.
3. Follow the user's brief. Identify image references and edit targets separately. Do not send confidential source images to an external service without the user's direction.
4. For a project asset, place the selected output inside the selected project, choose a non-conflicting filename, update its consumers, and verify it in the intended rendered context. Keep preview-only images out of project paths. Do not overwrite an existing asset without instruction.
5. Report the tool path used, saved output location, checks performed, and any client capability not verified. Do not imply AEC installed or enabled the underlying model/tool.

## Expected outputs

A generated or edited raster asset when the active tool is available and the user requested one; otherwise an accurate tool-availability result. Project-bound work includes the saved project path, updated consumers, and a rendered-context check. State whether the built-in path or explicitly requested fallback was used.

## Quality criteria and verification

Check the image against the requested subject, style, composition, text, and keep/avoid constraints. Preserve stated edit invariants. Verify the final file exists at the reported path and any project consumer renders it. A skill listing or tool name alone is not proof that generation succeeded.

## Failure handling

If the tool is unavailable or the request cannot be completed under the current client boundary, stop at that boundary and report it. Do not silently switch to an API/CLI route. If output is poor, make one targeted revision that preserves the user's constraints; do not overwrite the selected original.

## Context loading restrictions

Read the linked AEC integration note and only the client image-generation instructions needed for this task. Inspect only the selected project's relevant assets and consumers. Do not scan unrelated directories, read credentials, or expose unrelated images.

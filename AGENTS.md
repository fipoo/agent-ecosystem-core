# AEC Workspace Instructions

If present, read `PROJECT.md` and `STATUS.md` for current AEC context. Then read `README.md` and the relevant AEC policy or architecture documents before changing the framework. These local context files may be absent in a clean clone.

## Rendered architecture assets

`images-render/` contains rendered AEC architecture visuals and workflow animations. The PNG diagrams are visual summaries. Keep source documentation authoritative and update rendered assets when the architecture they depict changes.

The skill ecosystem overview is in `images-render/skills-architecture.png`. Its request-routing animation is in `images-render/skill-request-flow.gif`.
The prompt execution lifecycle visual and animation are in `images-render/prompt-execution-flow.png` and `images-render/prompt-execution-flow.gif`; the editable source is `images-render/prompt-execution-flow.svg`. Regenerate generated skill and prompt visuals with `python3 scripts/render_skill_visuals.py`.

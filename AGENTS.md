# AEC Workspace Instructions

If present, read `PROJECT.md` and `STATUS.md` for current AEC context. Then read `README.md` and the relevant AEC policy or architecture documents before changing the framework. These local context files may be absent in a clean clone.

## Rendered architecture assets

`images-render/` contains locally generated AEC architecture visuals and workflow animations. It is ignored by Git and must stay out of commits. Keep source documentation authoritative and update local renders when the architecture they depict changes.

Regenerate the detailed architecture guide with `python3 scripts/render_aec_visual_guide.py` and the skill/prompt visuals with `python3 scripts/render_skill_visuals.py`. These scripts and the written/Mermaid documentation are the repository sources; rendered PNG, GIF, and SVG outputs are local review artifacts.

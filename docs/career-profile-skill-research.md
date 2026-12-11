# Career profile and resume skill research

Research date: 2026-12-11.

## Finding

No existing AEC skill covers career-profile intake, resume scoring, and portfolio evidence together. AEC now provides this workflow through `skills/aec-career-profile/`.

## Comparable skills reviewed

| Skill | Strongest fit | Limitation for this workflow | Decision |
|---|---|---|---|
| [mzupan/tech-resume](https://github.com/mzupan/tech-resume) | Reusable career profile, target level, interview/gap questions, resume and cover-letter tailoring, document build/verification. It explicitly requires sourced facts and no invented metrics. | Upstream skill sits at repository root, while AEC's GitHub source importer currently requires a folder URL. It also has a separate workspace shape and Python/document dependencies. | Use as the closest workflow reference; don't copy its implementation or create a second hub. |
| [keananwongso/repo-to-resume](https://github.com/keananwongso/repo-to-resume) | Extracts evidence from code repositories and compares it with a JD; useful for project bullets. | Maintains its own resume hub and is project/repository-centered rather than portfolio-site-centered. | Optional supporting source when already installed; don't install it as a parallel profile system. |
| [SkillMedev/resume-toolkit reviewer](https://github.com/SkillMedev/resume-toolkit/tree/main/skills/resume-reviewer) | Review-only behavior, dimension rubric, prioritized fixes and JD keyword gaps. | Requires DOCX output and a separate reviewer/writer toolkit; not tailored to AEC's website/source evidence flow. | Borrow the review-first separation and severity ordering as general design ideas; no source copied. |
| [resumx/skills](https://github.com/resumx/skills) | Resume writing rules and ATS-readable layout guidance; separates content from layout. | Its `resume-writing` skill is mainly a writing reference, not a complete career-profile, evidence-led scoring workflow. | Optional writing reference; not a replacement for the AEC workflow. |

## AEC workflow decisions

- One private career profile is the source of truth; application variants link claims back to it.
- The public portfolio website is a source to audit, not unquestioned verification of every outcome.
- Separate recruiter, senior engineering, and portfolio-editor lenses keep the review useful for technical roles.
- The rubric is an editorial score, never a claimed ATS vendor score or interview prediction.
- Ordinary review language activates the AEC skill without the user naming it. Review-only requests return suggestions immediately; saving edits requires the user's confirmation, and originals are preserved.
- Keep career data outside AEC and public project repositories.

## Upstream installation constraint

The AEC skill manager accepts GitHub URLs shaped as `https://github.com/OWNER/REPO/tree/REF/path/to/skill`. `tech-resume` keeps `SKILL.md` at the repository root, so that URL form cannot target it. Local directory sources are supported; the user may later provide a clone or archive if they prefer the upstream skill and its document-building scripts.

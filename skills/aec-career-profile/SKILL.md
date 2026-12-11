---
name: aec-career-profile
description: Use automatically when a user or project asks whether a resume/CV is good, requests a resume review, score, critique, suggestions, rewrite, improvement, job tailoring, career profile, or technical portfolio review. Return evidence-based reviewer advice by default; save edits only after the user confirms the proposed changes.
---

# AEC career profile and resume reviewer

## Scope

Build and maintain a private, reusable career evidence profile. Review resume/CV content and a professional portfolio against the user's target role, then propose focused improvements. Treat the user's production profile website as a source to inspect when the user supplies its URL or opens it in the active browser.

## Activation conditions

Trigger on ordinary phrasing, even when the user does not name this skill: "review my resume", "is my CV good?", "what should I improve?", "score my profile", "make my resume stronger", "tailor this to the job", or a project request to review a candidate resume. Do not wait for the user to say `aec-career-profile`.

Do not trigger for unrelated code review or a generic website redesign. For a generic website review, route to `aec-uiux-browser`; when the user asks whether a portfolio presents them well professionally, trigger this skill and add `aec-uiux-browser` only for requested visual/accessibility checks.

## Core rules

1. **Every career claim needs provenance.** Record whether a claim came from the user's resume, their website, a project/repository, a job description, or their explicit confirmation. Distinguish direct evidence, user-confirmed facts, inference, conflict, and unknown.
2. **Never invent or silently upgrade claims.** Do not add metrics, ownership, seniority, dates, technologies, team size, users, revenue, or outcomes without evidence and user confirmation. Use `[NEEDS CONFIRMATION: …]` for a potentially useful but unsupported detail.
3. **Scoring is an editorial rubric, not an ATS prediction.** Explain evidence and uncertainty for every score. Never promise interviews, ATS passage, or recruiter outcomes.
4. **Review and file edits are separate actions.** A request to score or review automatically produces a score and prioritized suggestions; do not pause to ask whether to provide advice. If the user asks to improve the resume, first show the proposed changes or a separate draft. Ask for confirmation before saving/applying changes to any resume, CV, profile, or website source file. Never overwrite the source; save a separate revision after confirmation.
5. **Keep career data private.** Use a user-selected private workspace outside public repositories, including the public portfolio source repository unless the user explicitly chooses otherwise. Do not put resumes, contact details, job applications, or interview notes in AEC's public repo or its skill folder.
6. **A website is evidence of what is published, not automatic proof of every claim.** Ask the user to confirm authorship, responsibilities, impact, and metrics. Inspect only public pages or material the user provides; do not bypass login or access controls.

## Required inputs

Before reviewing, identify:

- target role and level (for example Senior Software Engineer, Staff Engineer, Engineering Manager);
- target market/location and resume language, if relevant;
- current resume/CV or professional profile URL/content;
- job description when the user wants a role-specific assessment;
- requested operation: review only, improve draft, tailor, or assess portfolio site.

Reuse answers and source material already available. Ask only for missing details that materially change the review. If no job description is supplied, score role positioning against the user's stated target and mark role-specific keyword fit unavailable.

## Procedure

1. Read applicable project instructions. If the project asks for resume review, follow its canonical context, privacy boundaries, and requested output format.
2. Inspect the supplied resume and public website. When relevant projects are provided, use repository source, tests, release notes, or user-confirmed production evidence to substantiate technical claims. Use `repo-to-resume` only if it is installed and relevant; do not create a second career-profile hub.
3. Build a compact claim ledger before scoring:

   | Claim | Source | Evidence level | Conflict/gap | User confirmation needed |
   |---|---|---|---|---|

   Evidence levels: **direct** (visible/source-backed), **confirmed** (user confirms), **inferred** (plausible, not asserted), **unverified**, or **conflicting**.
4. Compare the profile with the target role/JD. Separate required qualifications, preferred qualifications, demonstrated strengths, adjacent experience, and unsupported/missing evidence. A keyword match is not proof of competence.
5. Score the resume with the rubric in `references/review-rubric.md`. Score the portfolio website separately when requested. Give each dimension a 0–5 rating, weighted points, evidence, and confidence. Never let a high total hide a critical factual contradiction.
6. Return the review in this order: overall score and confidence; target fit; strongest evidence; prioritized critical/important/polish findings; claim conflicts or questions; optional sample rewrites with unsupported fields marked; next action.
7. If the user requests a rewrite, propose the edits or show a separate draft first. Apply/save only after the user confirms the proposal. Preserve the original, run a claim-by-claim evidence pass, and report exactly what changed and what remains unconfirmed.
8. Store durable facts or standing writing preferences only in the user's selected private career profile. Log corrections and retractions so they are not reintroduced in later drafts. Do not store transient reviewer opinions as user facts.

## Quality criteria and verification

Use three distinct perspectives and label them clearly:

- **Recruiter scan:** target/title clarity, seniority signal, relevance in the first screen, chronology, concise language, contact/portfolio links.
- **Senior engineering reviewer:** technical depth, design/ownership scope, trade-offs, quality/reliability, scale and outcomes, ability to defend claims in an interview.
- **Portfolio editor:** consistency between website and resume, clear project narrative, credible role attribution, readable project evidence, working links, and obvious next contact/action.

These are analytical lenses, not claims that a human recruiter or engineer reviewed the material.

## Website review boundaries

When asked to review the portfolio website, assess its professional positioning, project evidence, clarity, consistency with the resume, and navigation to evidence/contact. Route visual interaction, accessibility, and browser verification to `aec-uiux-browser` when those checks are requested and available. Keep content critique separate from visual/UI findings. Do not change a production site as part of a resume review.

## Expected outputs

For a review-only request, return:

1. **Score:** `N/100`, target role, rubric version, confidence, and explicit caveat that it is not an ATS vendor score.
2. **Dimension table:** score, evidence, and the highest-impact gap for each dimension.
3. **Verdict:** ready for a human edit pass / needs focused revision / not enough evidence to assess.
4. **Prioritized fixes:** each tied to a section or quoted short phrase from the supplied material.
5. **Evidence questions:** only questions that can change a claim or score.
6. **Sample rewrite:** optional and clearly marked as a proposal; do not save it over the source.

## Failure handling

- Treating a public website's own marketing statement as independently verified impact.
- Adding every job-description keyword to the skills list without evidence.
- Giving one combined score without dimension evidence, confidence, or target role.
- Calling an editorial checklist an ATS pass percentage.
- Rewriting the whole resume when the user asked only for a score.
- Saving private profile data beside the project or public website source.

## Context loading restrictions

Read only supplied career materials, requested public profile pages, target job description, and directly relevant AEC/project instructions. Keep private career data outside this AEC repository.

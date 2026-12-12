#!/usr/bin/env python3
"""Build AEC's optional, traceable third-party skill bundle from upstream Git."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


PROFILE_ID = "aec-recommended-third-party-skills-v1"
SKILL_NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
NOTICE_CANDIDATES = {
    "license": ("LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING"),
    "notice": ("NOTICE", "NOTICE.txt", "NOTICE.md"),
}
UPSTREAM_NAME_ALIASES = {
    "mattpocock-diagnosing-bugs": frozenset({"diagnosing-bugs"}),
}
REPOSITORIES = (
    {
        "url": "https://github.com/obra/superpowers.git",
        "ref": "22f0b463e7a5e579904dd6211a520321035526f7",
        "skills": [
            (name, f"skills/{name}") for name in (
                "brainstorming", "diagnosing-superpowers", "dispatching-parallel-agents",
                "executing-plans", "finishing-a-development-branch", "receiving-code-review",
                "requesting-code-review", "subagent-driven-development", "systematic-debugging",
                "test-driven-development", "using-git-worktrees", "using-superpowers",
                "verification-before-completion", "writing-plans", "writing-skills",
            )
        ],
    },
    {
        "url": "https://github.com/miqdadbadjuber/anti-slop.git",
        "ref": "aff9f88931fd0b168d4d350e6a94c17cd9682c7e",
        "skills": [("antislop", "skills/antislop")],
    },
    {
        "url": "https://github.com/Leonxlnx/taste-skill.git",
        "ref": "952435f63acece7d2fcb4b4d3c1786c1c43603e0",
        "skills": [("design-taste-frontend", "skills/taste-skill")],
    },
    {
        "url": "https://github.com/mattpocock/skills.git",
        "ref": "3744ea927a04433bce380acf70dcb4e7aa18c217",
        "skills": [("mattpocock-diagnosing-bugs", "skills/engineering/diagnosing-bugs")],
    },
    {
        "url": "https://github.com/DietrichGebert/ponytail.git",
        "ref": "v5.3.3",
        "skills": [("ponytail", "skills/ponytail")],
    },
    {
        "url": "https://github.com/morluto/rea.git",
        "ref": "a0c65f23dec85c1091c374f54ffb051d892b02a2",
        "skills": [("reverse-engineer-anything", ".agents/skills/reverse-engineer-anything")],
    },
    {
        "url": "https://github.com/nextlevelbuilder/ui-ux-pro-max-skill.git",
        "ref": "a3cceff753ff78e86908584bf1c36e4fbfb4365b",
        "skills": [("ui-ux-pro-max", ".claude/skills/ui-ux-pro-max")],
    },
)


def _frontmatter_name_line(content: str, bundle_name: str) -> tuple[list[str], int, int, str]:
    """Return lines, closing-frontmatter index, name-field index, and parsed name."""
    if not SKILL_NAME_RE.fullmatch(bundle_name):
        raise ValueError(f"invalid bundle skill name: {bundle_name!r}")
    lines = content.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "---":
        raise ValueError("SKILL.md must begin with YAML frontmatter")
    closing_index = next(
        (index for index in range(1, len(lines)) if lines[index].rstrip("\r\n") == "---"),
        None,
    )
    if closing_index is None:
        raise ValueError("SKILL.md frontmatter is missing its closing delimiter")
    name_fields = [
        index for index, line in enumerate(lines[1:closing_index], start=1)
        if re.match(r"^name\s*:", line.rstrip("\r\n"))
    ]
    if len(name_fields) != 1:
        raise ValueError(f"SKILL.md frontmatter must contain exactly one name field (found {len(name_fields)})")
    name_index = name_fields[0]
    line = lines[name_index]
    line_body = line.rstrip("\r\n")
    newline = line[len(line_body):]
    match = re.fullmatch(
        r"(?P<prefix>name\s*:\s*)(?P<quote>['\"]?)(?P<name>[a-z0-9]+(?:-[a-z0-9]+)*)(?P=quote)(?P<suffix>\s*(?:#.*)?)",
        line_body,
    )
    if not match:
        raise ValueError("SKILL.md frontmatter name must be a simple lowercase skill identifier")
    return lines, closing_index, name_index, match.group("name")


def adapt_skill_markdown(content: str, bundle_name: str) -> tuple[str, dict[str, object]]:
    """Apply only the explicit frontmatter alias and a missing top-level H1."""
    lines, closing_index, name_index, upstream_name = _frontmatter_name_line(content, bundle_name)
    allowed_aliases = UPSTREAM_NAME_ALIASES.get(bundle_name, frozenset())
    if upstream_name != bundle_name and upstream_name not in allowed_aliases:
        raise ValueError(
            f"SKILL.md name {upstream_name!r} does not match bundle name {bundle_name!r}"
        )

    normalized = upstream_name != bundle_name
    if normalized:
        line = lines[name_index]
        line_body = line.rstrip("\r\n")
        newline = line[len(line_body):]
        match = re.fullmatch(
            r"(?P<prefix>name\s*:\s*)(?P<quote>['\"]?)(?P<name>[a-z0-9]+(?:-[a-z0-9]+)*)(?P=quote)(?P<suffix>\s*(?:#.*)?)",
            line_body,
        )
        assert match is not None
        lines[name_index] = (
            match.group("prefix") + match.group("quote") + bundle_name
            + match.group("quote") + match.group("suffix") + newline
        )
    adapted = "".join(lines)

    # Inspect only the body following the closing frontmatter delimiter.
    closing_line_end = sum(len(line) for line in lines[:closing_index + 1])
    body = adapted[closing_line_end:]
    has_h1 = re.search(r"(?m)^#[ \t]+", body) is not None
    heading = None
    if not has_h1:
        heading = bundle_name.replace("-", " ").title()
        line_ending = "\r\n" if "\r\n" in adapted else "\n"
        adapted = adapted[:closing_line_end] + line_ending + f"# {heading}" + line_ending + body

    return adapted, {
        "name": {
            "normalized": normalized,
            "upstream_name": upstream_name,
            "bundle_name": bundle_name,
        },
        "h1": {"added": not has_h1, "title": heading},
    }


def copy_upstream_notices(repository_root: Path, skill_folder: Path) -> list[str]:
    """Keep skill-level notices or copy missing repository-level notices."""
    handling = []
    for kind, candidates in NOTICE_CANDIDATES.items():
        existing = next((skill_folder / name for name in candidates if (skill_folder / name).is_file()), None)
        repository_notice = next(
            (repository_root / name for name in candidates if (repository_root / name).is_file()), None
        )
        if existing:
            handling.append(f"{existing.name} retained from skill folder")
        elif repository_notice:
            shutil.copy2(repository_notice, skill_folder / repository_notice.name)
            handling.append(f"{repository_notice.name} copied from repository root")
        else:
            handling.append(f"no upstream {kind} file found")
    return handling


def run_git(*args: str, cwd: Path | None = None) -> str:
    result = subprocess.run(
        ["git", *args], cwd=cwd, check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return result.stdout.strip()


def reject_symlinks(folder: Path) -> None:
    for path in folder.rglob("*"):
        if path.is_symlink():
            raise RuntimeError(f"refusing upstream skill containing a symlink: {path}")


def build(output: Path) -> int:
    if shutil.which("git") is None:
        raise RuntimeError("git is required; install the Xcode Command Line Tools or Git, then retry")
    output = output.expanduser().absolute()
    if output.is_symlink():
        raise RuntimeError(f"bundle output must not be a symlink: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)

    if output.exists():
        marker = output / "AEC_RECOMMENDED_PROFILE.json"
        if not output.is_dir() or not marker.is_file():
            raise RuntimeError(
                f"refusing to replace an existing directory not created by this helper: {output}"
            )
        try:
            existing = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"cannot validate existing bundle marker: {marker}") from exc
        if existing.get("profile_id") != PROFILE_ID:
            raise RuntimeError(f"existing bundle marker has an unexpected profile id: {marker}")

    staging = Path(tempfile.mkdtemp(prefix=".aec-recommended-skills-", dir=output.parent))
    try:
        records = []
        with tempfile.TemporaryDirectory(prefix="aec-skill-upstreams-") as temp:
            checkout_root = Path(temp)
            for index, repository in enumerate(REPOSITORIES):
                checkout = checkout_root / f"source-{index}"
                try:
                    run_git("clone", "--filter=blob:none", "--no-checkout", repository["url"], str(checkout))
                    run_git("fetch", "--depth=1", "origin", repository["ref"], cwd=checkout)
                    run_git("checkout", "--detach", "FETCH_HEAD", cwd=checkout)
                except subprocess.CalledProcessError as exc:
                    detail = exc.stderr.strip() or str(exc)
                    raise RuntimeError(f"could not fetch {repository['url']} at {repository['ref']}: {detail}") from exc
                revision = run_git("rev-parse", "HEAD", cwd=checkout)
                for skill_name, relative_source in repository["skills"]:
                    source = checkout / relative_source
                    skill_file = source / "SKILL.md"
                    if not skill_file.is_file():
                        raise RuntimeError(f"upstream folder has no SKILL.md: {repository['url']}:{relative_source}")
                    reject_symlinks(source)
                    target = staging / skill_name
                    if target.exists():
                        raise RuntimeError(f"duplicate skill name in profile: {skill_name}")
                    shutil.copytree(source, target)
                    try:
                        original_markdown = (target / "SKILL.md").read_bytes().decode("utf-8")
                        adapted_markdown, adaptations = adapt_skill_markdown(original_markdown, skill_name)
                    except (UnicodeDecodeError, ValueError) as exc:
                        raise RuntimeError(f"invalid skill metadata for {skill_name}: {exc}") from exc
                    (target / "SKILL.md").write_bytes(adapted_markdown.encode("utf-8"))
                    notice_handling = copy_upstream_notices(checkout, target)
                    records.append({
                        "skill": skill_name,
                        "repository": repository["url"].removesuffix(".git"),
                        "requested_ref": repository["ref"],
                        "resolved_commit": revision,
                        "upstream_skill_path": relative_source,
                        "license_notice": notice_handling,
                        "adaptations": adaptations,
                    })

        manifest = {"profile_id": PROFILE_ID, "skill_count": len(records), "skills": records}
        (staging / "AEC_RECOMMENDED_PROFILE.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        rows = [
            "# AEC recommended third-party skill bundle",
            "",
            "Generated by `scripts/build_recommended_skill_bundle.py`. Review upstream notices and the resolved commits before installing or updating.",
            "",
            "| Skill | Repository | Requested ref | Resolved commit | Name adaptation | H1 adaptation | Notice handling |",
            "|---|---|---|---|---|---|---|",
        ]
        for record in records:
            name_info = record["adaptations"]["name"]
            h1_info = record["adaptations"]["h1"]
            name_note = (
                f"yes (`{name_info['upstream_name']}` → `{name_info['bundle_name']}`)"
                if name_info["normalized"] else "no"
            )
            h1_note = f"added `# {h1_info['title']}`" if h1_info["added"] else "no"
            rows.append(
                f"| `{record['skill']}` | [{record['repository']}]({record['repository']}) | "
                f"`{record['requested_ref']}` | `{record['resolved_commit']}` | "
                f"{name_note} | {h1_note} | {'; '.join(record['license_notice'])} |"
            )
        (staging / "SOURCES.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

        if output.exists():
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            backup = output.with_name(output.name + ".previous-" + stamp)
            os.replace(output, backup)
            try:
                os.replace(staging, output)
            except OSError:
                os.replace(backup, output)
                raise
            print(f"Previous bundle preserved at: {backup}")
        else:
            os.replace(staging, output)
        print(f"Built {len(records)} skills at: {output}")
        print(f"Upstream revisions and notice handling: {output / 'SOURCES.md'}")
        return 0
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path,
                        help="stable local bundle directory used by AEC skill add-all/update-all")
    args = parser.parse_args()
    try:
        return build(args.output)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

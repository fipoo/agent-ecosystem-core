#!/usr/bin/env python3
"""Build AEC's optional, traceable third-party skill bundle from upstream Git."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


PROFILE_ID = "aec-recommended-third-party-skills-v1"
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
        "ref": "main",
        "skills": [("antislop", "skills/antislop")],
    },
    {
        "url": "https://github.com/Leonxlnx/taste-skill.git",
        "ref": "main",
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
)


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
                license_source = next(
                    (checkout / name for name in ("LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING")
                     if (checkout / name).is_file()),
                    None,
                )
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
                    copied_license = None
                    if license_source and not any(
                        (target / name).is_file() for name in ("LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING")
                    ):
                        shutil.copy2(license_source, target / "LICENSE")
                        copied_license = "LICENSE (copied from upstream repository root)"
                    records.append({
                        "skill": skill_name,
                        "repository": repository["url"].removesuffix(".git"),
                        "requested_ref": repository["ref"],
                        "resolved_commit": revision,
                        "upstream_skill_path": relative_source,
                        "license_notice": copied_license or "upstream skill/repository notice retained",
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
            "| Skill | Repository | Requested ref | Resolved commit | Notice handling |",
            "|---|---|---|---|---|",
        ]
        rows.extend(
            f"| `{r['skill']}` | [{r['repository']}]({r['repository']}) | `{r['requested_ref']}` | `{r['resolved_commit']}` | {r['license_notice']} |"
            for r in records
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

"""Resolve trusted local skill folders and public GitHub skill-folder links."""
from pathlib import PurePosixPath
import json
import re
import shutil
import stat
import tempfile
import os
from pathlib import Path
from urllib.parse import quote, unquote, urlparse
from urllib.request import Request, urlopen
import zipfile


MAX_ARCHIVE_BYTES = 100 * 1024 * 1024
MAX_SKILL_FILES = 2000
MAX_SKILL_BYTES = 40 * 1024 * 1024
SEGMENT_RE = re.compile(r"^[A-Za-z0-9_.@+-]+$")


def parse_github_tree_url(source):
    url = urlparse(source)
    if (url.scheme != "https" or url.hostname != "github.com" or url.username or url.password
            or url.port or url.query or url.fragment):
        raise ValueError("skill link must be an HTTPS GitHub folder URL or a local directory")
    parts = [unquote(part) for part in url.path.strip("/").split("/")]
    if len(parts) < 5 or parts[2] != "tree":
        raise ValueError("GitHub skill link must use /owner/repo/tree/ref/path/to/skill")
    owner, repo, _, ref = parts[:4]
    skill_parts = parts[4:]
    if any(not SEGMENT_RE.fullmatch(part) or part in {".", ".."} or "/" in part for part in [owner, repo, ref, *skill_parts]):
        raise ValueError("GitHub skill link contains an invalid path segment")
    if not skill_parts:
        raise ValueError("GitHub skill link must point to a skill folder")
    return owner, repo, ref, "/".join(skill_parts)


def extract_skill_archive(archive_path, skill_path, destination):
    """Extract only the selected folder, rejecting archive traversal and symlinks."""
    destination = Path(destination)
    wanted = tuple(skill_path.split("/"))
    if destination.exists() or destination.is_symlink():
        raise ValueError("skill extraction destination already exists")
    selected = []
    root_licenses = {"LICENSE": [], "LICENSE.txt": []}
    try:
        archive = zipfile.ZipFile(archive_path)
    except zipfile.BadZipFile as exc:
        raise ValueError("GitHub repository archive is not a valid ZIP file") from exc
    with archive:
        tops = set()
        for info in archive.infolist():
            parts = PurePosixPath(info.filename).parts
            if not parts or PurePosixPath(info.filename).is_absolute() or ".." in parts:
                raise ValueError("GitHub archive contains an unsafe path")
            tops.add(parts[0])
            if len(parts) == 2 and parts[1] in {"LICENSE", "LICENSE.txt"} and not info.is_dir():
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise ValueError("GitHub repository license may not be a symlink")
                root_licenses[parts[1]].append(info)
            if len(parts) > 1 and tuple(parts[1:1 + len(wanted)]) == wanted:
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise ValueError("GitHub skill source may not contain symlinks")
                relative = parts[1 + len(wanted):]
                if not relative or info.is_dir():
                    continue
                if any(part in {".", ".."} or part.startswith(".") for part in relative):
                    raise ValueError("GitHub skill source contains a hidden or unsafe path")
                selected.append((info, relative))
        if len(tops) != 1:
            raise ValueError("GitHub archive must contain exactly one repository root")
        if not selected:
            raise ValueError("GitHub link did not contain files at the requested skill path")
        if any(len(items) > 1 for items in root_licenses.values()):
            raise ValueError("GitHub repository archive contains duplicate root license files")
        skill_has_license = any(relative[0] in {"LICENSE", "LICENSE.txt"} for _, relative in selected)
        root_license = root_licenses["LICENSE"] or root_licenses["LICENSE.txt"]
        if root_license and not skill_has_license:
            selected.append((root_license[0], ("LICENSE",)))
        if len(selected) > MAX_SKILL_FILES or sum(info.file_size for info, _ in selected) > MAX_SKILL_BYTES:
            max_mib = MAX_SKILL_BYTES // (1024 * 1024)
            raise ValueError(f"skill source exceeds limits ({MAX_SKILL_FILES} files, {max_mib} MiB)")
        destination.mkdir(parents=True)
        total = 0
        try:
            for info, relative in selected:
                output = destination.joinpath(*relative)
                output.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, output.open("xb") as target:
                    while chunk := source.read(1024 * 1024):
                        total += len(chunk)
                        if total > MAX_SKILL_BYTES:
                            max_mib = MAX_SKILL_BYTES // (1024 * 1024)
                            raise ValueError(f"skill source exceeds {max_mib} MiB")
                        target.write(chunk)
        except Exception as exc:
            shutil.rmtree(destination, ignore_errors=True)
            if isinstance(exc, (OSError, ValueError)):
                raise
            raise ValueError("GitHub skill archive could not be read safely") from exc
    if not (destination / "SKILL.md").is_file():
        shutil.rmtree(destination, ignore_errors=True)
        raise ValueError("GitHub source folder must contain SKILL.md")
    return destination


def download_github_archive(source, archive_path, opener=urlopen):
    owner, repo, ref, skill_path = parse_github_tree_url(source)
    archive_url = f"https://codeload.github.com/{owner}/{repo}/zip/{quote(ref, safe='')}"
    archive_path = Path(archive_path)
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    fd, archive_name = tempfile.mkstemp(prefix="aec-skill-", suffix=".zip", dir=archive_path.parent)
    total = 0
    try:
        request = Request(archive_url, headers={"User-Agent": "AEC-skill-manager/1.0"})
        with opener(request, timeout=30) as response:
            final = urlparse(response.geturl())
            if final.scheme != "https" or final.hostname != "codeload.github.com":
                raise ValueError("GitHub archive redirected to an unsupported host")
            length = response.headers.get("Content-Length")
            if length and int(length) > MAX_ARCHIVE_BYTES:
                raise ValueError("GitHub repository archive exceeds the 100 MiB download limit")
            with os.fdopen(fd, "wb") as archive_file:
                fd = None
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_ARCHIVE_BYTES:
                        raise ValueError("GitHub repository archive exceeds the 100 MiB download limit")
                    archive_file.write(chunk)
        os.replace(archive_name, archive_path)
        return owner, repo, ref, skill_path
    finally:
        if fd is not None:
            os.close(fd)
        if os.path.exists(archive_name):
            os.unlink(archive_name)


def materialize_github_skill(source, destination, opener=urlopen):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="aec-skill-archive-") as temp:
        archive = Path(temp) / "source.zip"
        _, _, _, skill_path = download_github_archive(source, archive, opener)
        return extract_skill_archive(archive, skill_path, destination)


def materialize_github_skills(sources, destination):
    """Download one archive per repository/ref and extract each requested skill folder."""
    destination = Path(destination)
    cache = {}
    resolved = {}
    for name, source in sorted(sources.items()):
        owner, repo, ref, skill_path = parse_github_tree_url(source)
        key = (owner, repo, ref)
        if key not in cache:
            archive = destination / (re.sub(r"[^A-Za-z0-9_.-]", "_", "-".join(key)) + ".zip")
            cache[key] = (archive, download_github_archive(source, archive)[3])
        archive, _ = cache[key]
        resolved[name] = extract_skill_archive(archive, skill_path, destination / name)
    return resolved


def apply_local_patches(source, patches):
    """Reapply literal, recorded text adjustments without executing patch content."""
    source = Path(source)
    for patch in patches or []:
        rel = PurePosixPath(patch.get("file", ""))
        if not rel.parts or rel.is_absolute() or ".." in rel.parts:
            raise ValueError("recorded skill adaptation has an unsafe file path")
        path = source.joinpath(*rel.parts)
        if path.is_symlink() or not path.is_file():
            raise ValueError("recorded skill adaptation target is missing or unsafe")
        text = path.read_text(encoding="utf-8")
        kind = patch.get("kind")
        if kind == "replace-text":
            before, after = patch.get("before"), patch.get("after")
            if not isinstance(before, str) or not before or not isinstance(after, str):
                raise ValueError("recorded skill text adaptation is malformed")
            if before in text:
                text = text.replace(before, after, 1)
            elif after not in text:
                raise ValueError("recorded skill text adaptation no longer matches its source")
        elif kind == "set-frontmatter-field":
            field, value = patch.get("field"), patch.get("value")
            if (field not in {"name", "description"} or not isinstance(value, str)
                    or not value.strip() or "\n" in value or "\r" in value):
                raise ValueError("recorded skill frontmatter field adaptation is malformed")
            parts = text.split("---", 2)
            if len(parts) != 3 or parts[0].strip():
                raise ValueError("recorded skill frontmatter field adaptation is malformed")
            pattern = re.compile(rf"(?m)^({re.escape(field)}:[ \t]*)([^\r\n]*?)[ \t]*$")
            matches = list(pattern.finditer(parts[1]))
            if len(matches) != 1 or matches[0].group(2).strip(" '\"") in {">", "|", ">-", "|-", ">+", "|+"}:
                raise ValueError("recorded skill frontmatter field is missing, duplicated, or block-valued")
            line = f"{field}: {json.dumps(value, ensure_ascii=False)}"
            header = pattern.sub(lambda _match: line, parts[1], count=1)
            text = parts[0] + "---" + header + "---" + parts[2]
        elif kind == "set-yaml-field":
            field, value = patch.get("field"), patch.get("value")
            if (field != "display_name" or not isinstance(value, str)
                    or not value.strip() or "\n" in value or "\r" in value):
                raise ValueError("recorded skill YAML field adaptation is malformed")
            pattern = re.compile(rf"(?m)^([ \t]*){re.escape(field)}:[ \t]*([^\r\n]*?)[ \t]*$")
            matches = list(pattern.finditer(text))
            if len(matches) != 1:
                raise ValueError("recorded skill YAML field is missing or duplicated")
            line = f"{matches[0].group(1)}{field}: {json.dumps(value, ensure_ascii=False)}"
            text = pattern.sub(lambda _match: line, text, count=1)
        elif kind == "insert-after-frontmatter":
            content = patch.get("content")
            parts = text.split("---", 2)
            if not isinstance(content, str) or len(parts) != 3 or parts[0].strip():
                raise ValueError("recorded skill heading adaptation is malformed")
            if content.strip() not in parts[2]:
                text = parts[0] + "---" + parts[1] + "---\n\n" + content.rstrip() + "\n\n" + parts[2].lstrip("\n")
        else:
            raise ValueError("unknown recorded skill adaptation type")
        path.write_text(text, encoding="utf-8")
    return Path(source)

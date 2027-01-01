"""Resolve the three supported AEC skill setup profiles."""

from __future__ import annotations

from collections.abc import Callable, Iterable


CORE_DEVELOPER_TRIO = (
    "mattpocock-diagnosing-bugs",
    "ponytail",
    "verification-before-completion",
)
SETUP_MODES = ("native", "core-developer-trio", "core-skills")


def resolve_setup_profile(
    mode: str | None,
    skill_names: Iterable[str] | None,
    *,
    interactive: bool,
    registered_external_names: Iterable[str],
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], object] = print,
) -> tuple[str, list[str]]:
    """Resolve an explicit or interactive setup choice before any writes."""
    registered = tuple(sorted(set(registered_external_names)))
    requested = list(skill_names or [])
    if mode is None and requested:
        raise ValueError("--skill requires an explicit --mode core-skills selection")
    if mode is None and interactive:
        output_fn("AEC setup profiles:")
        output_fn("1. Native AEC (built-in AEC skills; third-party skills stay uninstalled)")
        output_fn("2. Core Developer Trio (Matt Pocock, Ponytail, verification-before-completion)")
        output_fn("3. Set Core Skills (enter exact registered third-party skill names)")
        try:
            choice = input_fn("Choose [1-3, default 1]: ").strip() or "1"
        except EOFError as exc:
            raise ValueError("setup selection was cancelled before writes") from exc
        if choice == "1":
            mode = "native"
        elif choice == "2":
            mode = "core-developer-trio"
        elif choice == "3":
            output_fn("Registered external skills:")
            for name in registered:
                output_fn(f"- {name}")
            try:
                raw = input_fn("Exact skill names, comma-separated: ")
            except EOFError as exc:
                raise ValueError("setup selection was cancelled before writes") from exc
            requested = [name.strip() for name in raw.split(",") if name.strip()]
            mode = "core-skills"
        else:
            raise ValueError("choose setup profile 1, 2, or 3")
    elif mode is None:
        mode = "native"

    if mode not in SETUP_MODES:
        raise ValueError("setup mode must be native, core-developer-trio, or core-skills")
    if mode == "native":
        if requested:
            raise ValueError("--skill is valid only with --mode core-skills")
        return mode, []
    if mode == "core-developer-trio":
        if requested:
            raise ValueError("--skill is valid only with --mode core-skills")
        missing = [name for name in CORE_DEVELOPER_TRIO if name not in registered]
        if missing:
            raise ValueError("Core Developer Trio is not fully registered: " + ", ".join(missing))
        return mode, list(CORE_DEVELOPER_TRIO)

    if not requested:
        raise ValueError("core-skills requires at least one exact registered skill name")
    if len(set(requested)) != len(requested):
        raise ValueError("core-skills selection contains duplicate names")
    unknown = [name for name in requested if name not in registered]
    if unknown:
        raise ValueError("unregistered external skill name(s): " + ", ".join(unknown))
    return mode, requested

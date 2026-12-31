"""Resolve AEC and client paths from the active installation and environment."""
import os
import platform
from pathlib import Path


def resolve_aec_home(script_file, environ=None):
    """Use AEC_HOME when set, otherwise resolve the actual CLI installation."""
    environ = os.environ if environ is None else environ
    override = environ.get('AEC_HOME')
    if override:
        root = Path(override).expanduser().resolve()
        if not (root / 'scripts' / 'aec').is_file() or not (root / 'manifest.json').is_file():
            raise ValueError('AEC_HOME must point to an AEC installation containing scripts/aec and manifest.json')
        return root
    return Path(script_file).resolve().parent.parent


def resolve_codex_home(home=None, environ=None):
    """Use CODEX_HOME when set while retaining ~/.codex as the default."""
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else Path(home)
    return Path(environ.get('CODEX_HOME') or home / '.codex').expanduser().resolve()


def resolve_claude_config_dir(home=None, environ=None):
    """Use CLAUDE_CONFIG_DIR when set while retaining ~/.claude as the default."""
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else Path(home)
    return Path(environ.get('CLAUDE_CONFIG_DIR') or home / '.claude').expanduser().resolve()


def resolve_agents_skills_home(home=None, environ=None):
    """Use AGENTS_SKILLS_HOME when set; otherwise keep ~/.agents/skills."""
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else Path(home)
    return Path(environ.get('AGENTS_SKILLS_HOME') or home / '.agents' / 'skills').expanduser().resolve()


def resolve_default_state_home(home=None, environ=None, system=None):
    """Return the platform data location without legacy-root detection."""
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else Path(home)
    system = platform.system() if system is None else system
    if system == 'Windows':
        local = Path(environ.get('LOCALAPPDATA') or home / 'AppData' / 'Local')
        return local / 'AI Engineering'
    if system == 'Darwin':
        return home / 'Library' / 'Application Support' / 'AI Engineering'
    xdg = environ.get('XDG_STATE_HOME')
    return Path(xdg).expanduser() / 'ai-engineering' if xdg else home / '.local' / 'state' / 'ai-engineering'


def resolve_state_home(aec_home, home=None, environ=None, system=None):
    """Use explicit state, then existing legacy state, then the OS data location."""
    environ = os.environ if environ is None else environ
    aec_home = Path(aec_home).expanduser().resolve()
    home = Path.home() if home is None else Path(home)
    override = environ.get('AEC_STATE_HOME')
    if override:
        return Path(override).expanduser().resolve()
    legacy_registry = aec_home / 'installation' / 'registry.json'
    legacy_skills = aec_home / 'installation' / 'skills.json'
    if legacy_registry.is_file() or legacy_skills.is_file():
        return aec_home
    return resolve_default_state_home(home, environ, system)


def resolve_external_skills_home(aec_home, home=None, environ=None, system=None):
    """Store managed external skill copies in user data, never inside AEC source."""
    environ = os.environ if environ is None else environ
    aec_home = Path(aec_home).expanduser().resolve()
    override = environ.get('AEC_EXTERNAL_SKILLS_HOME')
    if override:
        candidate = Path(override).expanduser().resolve()
    else:
        candidate = (resolve_default_state_home(home, environ, system) / 'third-party-skills').resolve()
    if candidate == aec_home or aec_home in candidate.parents:
        raise ValueError('external skill storage must be outside the AEC source tree')
    return candidate

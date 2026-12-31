"""Portable user and state path selection tests."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import paths


def resolve(name, *args):
    function = getattr(paths, name, None)
    if function is None:
        raise AssertionError(f'{name} is not implemented')
    return function(*args)


class PortablePathTests(unittest.TestCase):
    def test_state_override_wins_over_legacy_state_and_supports_spaces(self):
        with tempfile.TemporaryDirectory(prefix='AEC root Ω ') as tmp:
            root = Path(tmp) / 'AEC source'
            (root / 'installation').mkdir(parents=True)
            (root / 'installation/registry.json').write_text('{}')
            selected = Path(tmp) / 'AEC data Ω'
            result = resolve('resolve_state_home', root, Path(tmp), {'AEC_STATE_HOME': str(selected)}, 'Linux')
            self.assertEqual(result, selected.resolve())

    def test_existing_legacy_state_remains_in_the_installation_root(self):
        with tempfile.TemporaryDirectory(prefix='AEC legacy ') as tmp:
            root = Path(tmp)
            (root / 'installation').mkdir()
            (root / 'installation/registry.json').write_text('{}')
            self.assertEqual(resolve('resolve_state_home', root, Path(tmp), {}, 'Linux'), root.resolve())

    def test_fresh_linux_state_uses_xdg_or_local_state_default(self):
        with tempfile.TemporaryDirectory(prefix='AEC Linux ') as tmp:
            home = Path(tmp)
            root = home / 'source'
            xdg = home / 'xdg state'
            self.assertEqual(resolve('resolve_state_home', root, home, {'XDG_STATE_HOME': str(xdg)}, 'Linux'), xdg / 'ai-engineering')
            self.assertEqual(resolve('resolve_state_home', root, home, {}, 'Linux'), home / '.local/state/ai-engineering')

    def test_fresh_macos_state_uses_application_support(self):
        with tempfile.TemporaryDirectory(prefix='AEC mac ') as tmp:
            home = Path(tmp)
            expected = home / 'Library/Application Support/AI Engineering'
            self.assertEqual(resolve('resolve_state_home', home / 'source', home, {}, 'Darwin'), expected)

    def test_fresh_windows_state_uses_local_app_data(self):
        with tempfile.TemporaryDirectory(prefix='AEC win ') as tmp:
            home = Path(tmp)
            local = home / 'Local App Data'
            expected = local / 'AI Engineering'
            self.assertEqual(resolve('resolve_state_home', home / 'source', home, {'LOCALAPPDATA': str(local)}, 'Windows'), expected)

    def test_agents_skills_root_can_be_overridden(self):
        with tempfile.TemporaryDirectory(prefix='AEC agents ') as tmp:
            home = Path(tmp)
            custom = home / 'agent profile' / 'skills'
            self.assertEqual(resolve('resolve_agents_skills_home', home, {'AGENTS_SKILLS_HOME': str(custom)}), custom.resolve())
            self.assertEqual(resolve('resolve_agents_skills_home', home, {}), (home / '.agents/skills').resolve())

    def test_external_skill_storage_defaults_outside_aec_source(self):
        with tempfile.TemporaryDirectory(prefix='AEC external skills ') as tmp:
            home = Path(tmp)
            root = home / 'source'
            expected = (home / '.local/state/ai-engineering/third-party-skills').resolve()
            self.assertEqual(resolve('resolve_external_skills_home', root, home, {}, 'Linux'), expected)
            self.assertNotIn(root.resolve(), expected.parents)

    def test_external_skill_storage_override_must_stay_outside_aec_source(self):
        with tempfile.TemporaryDirectory(prefix='AEC external override ') as tmp:
            home = Path(tmp)
            root = home / 'source'
            selected = root / 'skills/external'
            with self.assertRaisesRegex(ValueError, 'outside the AEC source tree'):
                resolve('resolve_external_skills_home', root, home,
                        {'AEC_EXTERNAL_SKILLS_HOME': str(selected)}, 'Linux')

    def test_external_skill_storage_accepts_out_of_tree_override(self):
        with tempfile.TemporaryDirectory(prefix='AEC external override ') as tmp:
            home = Path(tmp)
            root = home / 'source'
            selected = home / 'shared skills'
            self.assertEqual(resolve('resolve_external_skills_home', root, home,
                                     {'AEC_EXTERNAL_SKILLS_HOME': str(selected)}, 'Linux'),
                             selected.resolve())


if __name__ == '__main__':
    unittest.main()

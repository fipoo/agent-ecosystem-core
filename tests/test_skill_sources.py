"""Tests for safe GitHub skill-folder source handling."""
import sys
import tempfile
from pathlib import Path
import zipfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from skill_manager import _skill_files
import skill_manager
import skill_sources
from skill_sources import apply_local_patches, extract_skill_archive, parse_github_tree_url
from build_recommended_skill_bundle import adapt_skill_markdown, copy_upstream_notices


class SkillLifecyclePolicyTests(unittest.TestCase):
    def test_browser_skill_requires_owned_session_teardown(self):
        skill = (Path(__file__).resolve().parents[1] / 'skills' / 'aec-uiux-browser' / 'SKILL.md')
        text = skill.read_text().casefold()
        for required in ('task-owned', 'try/finally', 'close', 'verify', 'pkill', 'unrelated', 'aec test run', 'per-run'):
            with self.subTest(required=required):
                self.assertIn(required, text)

    def test_qa_skill_requires_test_process_teardown(self):
        skill = (Path(__file__).resolve().parents[1] / 'skills' / 'aec-quality-assurance' / 'SKILL.md')
        text = skill.read_text().casefold()
        for required in ('resource lifecycle', 'process handle', 'process group', 'try/finally',
                         'timeout', 'verify', 'pkill', 'sigkill', 'aec test run', 'aec_test_browser_profile'):
            with self.subTest(required=required):
                self.assertIn(required, text)


class SkillSourceTests(unittest.TestCase):
    def test_builder_retains_skill_notices_and_copies_missing_repository_notices(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'upstream'
            skill = root / 'skills' / 'demo'
            skill.mkdir(parents=True)
            (root / 'LICENSE').write_text('repository license')
            (root / 'NOTICE').write_text('repository notice')
            (skill / 'LICENSE').write_text('skill license')
            handling = copy_upstream_notices(root, skill)
            self.assertEqual((skill / 'LICENSE').read_text(), 'skill license')
            self.assertEqual((skill / 'NOTICE').read_text(), 'repository notice')
            self.assertIn('LICENSE retained from skill folder', handling)
            self.assertIn('NOTICE copied from repository root', handling)

    def test_builder_normalizes_explicit_mattpocock_upstream_name(self):
        source = (
            "---\nname: diagnosing-bugs\ndescription: A useful skill description.\n---\n"
            "\n# Diagnosing Bugs\n\nWorkflow stays as written.\n"
        )
        adapted, metadata = adapt_skill_markdown(source, "mattpocock-diagnosing-bugs")
        self.assertIn("name: mattpocock-diagnosing-bugs", adapted)
        self.assertIn("Workflow stays as written.", adapted)
        self.assertEqual(metadata["name"], {
            "normalized": True,
            "upstream_name": "diagnosing-bugs",
            "bundle_name": "mattpocock-diagnosing-bugs",
        })

    def test_builder_rejects_unexpected_upstream_name(self):
        source = (
            "---\nname: unrelated-skill\ndescription: A useful skill description.\n---\n\nBody\n"
        )
        with self.assertRaisesRegex(ValueError, "does not match bundle name"):
            adapt_skill_markdown(source, "mattpocock-diagnosing-bugs")

    def test_builder_requires_exactly_one_frontmatter_name(self):
        source = (
            "---\nname: antislop\nname: antislop\ndescription: A useful skill description.\n---\n\nBody\n"
        )
        with self.assertRaisesRegex(ValueError, "exactly one name field"):
            adapt_skill_markdown(source, "antislop")

    def test_builder_adds_one_h1_without_changing_workflow_and_is_idempotent(self):
        source = (
            "---\nname: antislop\ndescription: A useful skill description.\n---\n\n"
            "## Workflow\n\nDo the work exactly as upstream specifies.\n"
        )
        once, metadata = adapt_skill_markdown(source, "antislop")
        twice, second_metadata = adapt_skill_markdown(once, "antislop")
        self.assertEqual(once, twice)
        self.assertEqual(once.count("# Antislop"), 1)
        self.assertIn("## Workflow\n\nDo the work exactly as upstream specifies.", once)
        self.assertEqual(metadata["h1"], {"added": True, "title": "Antislop"})
        self.assertEqual(second_metadata["h1"], {"added": False, "title": None})

    def test_builder_does_not_change_existing_h1(self):
        source = (
            "---\nname: ponytail\ndescription: A useful skill description.\n---\n\n"
            "# Existing Heading\n\nWorkflow\n"
        )
        adapted, metadata = adapt_skill_markdown(source, "ponytail")
        self.assertEqual(adapted, source)
        self.assertEqual(metadata["h1"], {"added": False, "title": None})

    def test_extracts_large_skill_folder_above_previous_limits(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / 'large-skill.zip'
            with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr('repo/skills/demo/SKILL.md',
                           '---\nname: demo\ndescription: A useful skill description.\n---\n\n# Demo\n')
                for index in range(500):
                    z.writestr(f'repo/skills/demo/assets/item-{index}.txt', 'asset')
                z.writestr('repo/skills/demo/assets/library.bin', b'x' * (21 * 1024 * 1024))

            result = extract_skill_archive(archive, 'skills/demo', Path(temp) / 'installed')
            files = [p for p in result.rglob('*') if p.is_file()]
            self.assertEqual(len(files), 502)
            self.assertEqual((result / 'assets/library.bin').stat().st_size, 21 * 1024 * 1024)

    def test_local_skill_validator_accepts_large_skill_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            skill = Path(temp) / 'demo'
            (skill / 'assets').mkdir(parents=True)
            (skill / 'SKILL.md').write_text(
                '---\nname: demo\ndescription: A useful skill description.\n---\n\n# Demo\n')
            for index in range(500):
                (skill / 'assets' / f'item-{index}.txt').write_text('asset')
            (skill / 'assets' / 'library.bin').write_bytes(b'x' * (21 * 1024 * 1024))

            source, name, files = _skill_files(skill)
            self.assertEqual(source, skill.resolve())
            self.assertEqual(name, 'demo')
            self.assertEqual(len(files), 502)

    def test_skill_limits_still_reject_sources_over_the_configured_bound(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / 'too-many.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('repo/skills/demo/SKILL.md',
                           '---\nname: demo\ndescription: A useful skill description.\n---\n\n# Demo\n')
                z.writestr('repo/skills/demo/extra.txt', 'extra')
            with patch.object(skill_sources, 'MAX_SKILL_FILES', 1):
                with self.assertRaisesRegex(ValueError, '1 files'):
                    extract_skill_archive(archive, 'skills/demo', Path(temp) / 'blocked')
            with patch.object(skill_sources, 'MAX_SKILL_BYTES', 1):
                with self.assertRaises(ValueError):
                    extract_skill_archive(archive, 'skills/demo', Path(temp) / 'too-large')

            skill = Path(temp) / 'local'
            skill.mkdir()
            (skill / 'SKILL.md').write_text(
                '---\nname: local\ndescription: A useful skill description.\n---\n\n# Demo\n')
            (skill / 'extra.txt').write_text('extra')
            with patch.object(skill_manager, 'MAX_FILES', 1):
                with self.assertRaisesRegex(ValueError, '1 files'):
                    _skill_files(skill)
            with patch.object(skill_manager, 'MAX_BYTES', 1):
                with self.assertRaises(ValueError):
                    _skill_files(skill)

    def test_reapplies_recorded_heading_and_text_adaptations_idempotently(self):
        with tempfile.TemporaryDirectory() as temp:
            skill = Path(temp)
            (skill / 'SKILL.md').write_text(
                '---\nname: demo\ndescription: A useful skill description.\n---\n\nBody\n')
            patches = [
                {'file': 'SKILL.md', 'kind': 'insert-after-frontmatter', 'content': '# Demo'},
                {'file': 'SKILL.md', 'kind': 'replace-text', 'before': 'Body', 'after': 'Updated body'},
            ]
            apply_local_patches(skill, patches)
            apply_local_patches(skill, patches)
            content = (skill / 'SKILL.md').read_text()
            self.assertEqual(content.count('# Demo'), 1)
            self.assertIn('Updated body', content)

    def test_sets_skill_metadata_fields_without_embedding_upstream_text(self):
        with tempfile.TemporaryDirectory() as temp:
            skill = Path(temp)
            (skill / 'agents').mkdir()
            (skill / 'SKILL.md').write_text(
                '---\nname: upstream-name\n'
                'description: Upstream description fixture.\n---\n\n# Upstream fixture\n')
            (skill / 'agents/openai.yaml').write_text('display_name: "Upstream fixture"\n')
            patches = [
                {'file': 'SKILL.md', 'kind': 'set-frontmatter-field',
                 'field': 'name', 'value': 'aec-local-name'},
                {'file': 'SKILL.md', 'kind': 'set-frontmatter-field',
                 'field': 'description', 'value': 'AEC-authored routing description.'},
                {'file': 'agents/openai.yaml', 'kind': 'set-yaml-field',
                 'field': 'display_name', 'value': 'AEC Local Display'},
            ]
            apply_local_patches(skill, patches)
            apply_local_patches(skill, patches)
            manifest = (skill / 'SKILL.md').read_text()
            display = (skill / 'agents/openai.yaml').read_text()
            self.assertIn('name: "aec-local-name"\n', manifest)
            self.assertIn('description: "AEC-authored routing description."\n', manifest)
            self.assertIn('# Upstream fixture', manifest)
            self.assertEqual(display, 'display_name: "AEC Local Display"\n')

    def test_extract_copies_root_repository_license_into_selected_skill_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp) / 'source.zip'
            destination = Path(temp) / 'installed-skill'
            with zipfile.ZipFile(archive_path, 'w') as archive:
                archive.writestr('upstream-commit/LICENSE', 'MIT License\n')
                archive.writestr(
                    'upstream-commit/skills/demo/SKILL.md',
                    '---\nname: demo\ndescription: A useful test skill.\n---\n\n# Demo\n',
                )
            extract_skill_archive(archive_path, 'skills/demo', destination)
            self.assertEqual((destination / 'LICENSE').read_text(), 'MIT License\n')
            self.assertTrue((destination / 'SKILL.md').is_file())

    def test_parses_https_github_skill_folder_link(self):
        source = parse_github_tree_url(
            'https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills/brainstorming'
        )
        self.assertEqual(source, ('obra', 'superpowers', '22f0b463e7a5e579904dd6211a520321035526f7', 'skills/brainstorming'))

    def test_rejects_non_github_or_non_https_links(self):
        for link in ('http://github.com/owner/repo/tree/main/skill',
                     'https://example.com/owner/repo/tree/main/skill',
                     'https://github.com/owner/repo'):
            with self.subTest(link=link), self.assertRaises(ValueError):
                parse_github_tree_url(link)

    def test_extracts_only_requested_skill_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / 'repo.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('superpowers-ref/README.md', 'not part of skill')
                z.writestr('superpowers-ref/LICENSE', 'MIT License\n')
                z.writestr('superpowers-ref/skills/demo/SKILL.md',
                           '---\nname: demo\ndescription: A useful skill description.\n---\n\n# Demo\n')
                z.writestr('superpowers-ref/skills/demo/references/note.md', 'support')
                z.writestr('superpowers-ref/skills/other/SKILL.md', 'not selected')
            destination = Path(temp) / 'installed-source'
            result = extract_skill_archive(archive, 'skills/demo', destination)
            self.assertEqual(result, destination)
            self.assertTrue((destination / 'SKILL.md').is_file())
            self.assertEqual((destination / 'references/note.md').read_text(), 'support')
            self.assertEqual((destination / 'LICENSE').read_text(), 'MIT License\n')
            self.assertFalse((destination / 'README.md').exists())

    def test_keeps_skill_license_over_repository_license(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / 'repo.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('repo-ref/LICENSE', 'Repository license\n')
                z.writestr('repo-ref/skills/demo/SKILL.md',
                           '---\nname: demo\ndescription: A useful skill description.\n---\n\nSkill text\n')
                z.writestr('repo-ref/skills/demo/LICENSE', 'Skill license\n')
            destination = Path(temp) / 'installed-source'
            extract_skill_archive(archive, 'skills/demo', destination)
            self.assertEqual((destination / 'LICENSE').read_text(), 'Skill license\n')

    def test_rejects_archive_path_traversal_inside_requested_skill(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / 'repo.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('repo-ref/skills/demo/SKILL.md',
                           '---\nname: demo\ndescription: A useful skill description.\n---\n\n# Demo\n')
                z.writestr('repo-ref/skills/demo/../../outside.txt', 'no')
            with self.assertRaises(ValueError):
                extract_skill_archive(archive, 'skills/demo', Path(temp) / 'installed-source')


if __name__ == '__main__':
    unittest.main()

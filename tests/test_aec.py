"""Isolated unit/integration tests for AEC CLI behavior."""
import json
import hashlib
import io
import os
import platform
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
import shutil

AEC = Path(__file__).resolve().parents[1] / 'scripts' / 'aec'
sys.path.insert(0, str(AEC.parent))
from setup_profiles import CORE_DEVELOPER_TRIO, resolve_setup_profile

def run(home: Path, *args, aec_home=None, codex_home=None, claude_config_dir=None,
        state_home=None, external_skills_home=None):
    env = os.environ.copy()
    env['HOME'] = str(home)
    env['USERPROFILE'] = str(home)
    if aec_home is not False:
        env['AEC_HOME'] = str(aec_home or (home / '.config/ai-engineering'))
    else:
        env.pop('AEC_HOME', None)
    if codex_home is not None:
        env['CODEX_HOME'] = str(codex_home)
    env['CLAUDE_CONFIG_DIR'] = str(claude_config_dir or (home / '.claude'))
    if state_home is not None:
        env['AEC_STATE_HOME'] = str(state_home)
    else:
        # Keep integration-test state inside the isolated fixture installation.
        # Production installs use the normal per-user state directory.
        env['AEC_STATE_HOME'] = str(home / '.config/ai-engineering')
    env['AEC_EXTERNAL_SKILLS_HOME'] = str(
        external_skills_home or home / '.local/state/ai-engineering/third-party-skills')
    env.pop('AEC_GRAPH_HOME', None)
    env['XDG_DATA_HOME'] = str(home / 'data')
    env['LOCALAPPDATA'] = str(home / 'AppData/Local')
    env['PATH'] = str(Path.home() / '.local/bin') + os.pathsep + env.get('PATH', '')
    return subprocess.run([sys.executable, str(AEC), *args], cwd=home,
                          env=env, capture_output=True, text=True, timeout=30)

class AECTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='aec-test-')
        self.home = Path(self.tmp.name).resolve()
        self.root = self.home / '.config/ai-engineering'
        self.codex = self.home / '.codex'
        self.codex.mkdir()
        self.agents_skills = self.home / '.agents/skills'
        self.external_skills = self.home / '.local/state/ai-engineering/third-party-skills'
        self.previous_external_skills_home = os.environ.get('AEC_EXTERNAL_SKILLS_HOME')
        self.previous_state_home = os.environ.get('AEC_STATE_HOME')
        os.environ['AEC_EXTERNAL_SKILLS_HOME'] = str(self.external_skills)
        os.environ['AEC_STATE_HOME'] = str(self.root)
        source_root=Path(__file__).resolve().parents[1]
        for name in ('core','skills','templates','adapters','integrations','schemas','scripts','defaults'):
            shutil.copytree(source_root/name,self.root/name)
        (self.root/'installation').mkdir(parents=True,exist_ok=True)
        shutil.copy2(self.root/'defaults/registry.json',self.root/'installation/registry.json')
        shutil.copy2(self.root/'defaults/config.toml',self.root/'config.toml')
        shutil.copy2(source_root/'README.md',self.root/'README.md')
        shutil.copy2(source_root/'VERSION',self.root/'VERSION')
        shutil.copy2(source_root/'manifest.json',self.root/'manifest.json')

    def make_local_external_skill(self, name='brainstorming'):
        local_external = self.root / 'skills' / name
        local_external.mkdir(parents=True, exist_ok=True)
        (local_external / 'SKILL.md').write_text(
            f'---\nname: {name}\ndescription: Synthetic local external test fixture.\n---\n'
            '\n# Synthetic fixture\n\nThis test-only file represents a third-party skill.\n',
            encoding='utf-8',
        )
        (local_external / 'LICENSE').write_text('Synthetic upstream license fixture.\n', encoding='utf-8')
        return local_external

    def make_installed_external_skill(self, name='brainstorming'):
        external = self.external_skills / name
        external.mkdir(parents=True, exist_ok=True)
        (external / 'SKILL.md').write_text(
            f'---\nname: {name}\ndescription: Synthetic local external test fixture.\n---\n'
            '\n# Synthetic fixture\n\nThis test-only file represents a third-party skill.\n',
            encoding='utf-8',
        )
        (external / 'LICENSE').write_text('Synthetic upstream license fixture.\n', encoding='utf-8')
        self.agents_skills.mkdir(parents=True, exist_ok=True)
        (self.agents_skills / name).symlink_to(external, target_is_directory=True)
        return external

    def managed_skill(self, name):
        return self.external_skills / name

    def run_setup_main(self, installer):
        import skill_manager
        from contextlib import redirect_stdout
        from unittest.mock import patch

        namespace = runpy.run_path(str(AEC), run_name=f"aec_setup_test_{id(self)}")
        main = namespace['main']
        main.__globals__.update({
            'ROOT': self.root,
            'H': self.home,
            'CODEX_HOME': self.codex,
            'CLAUDE_HOME': self.home / '.claude',
            'STATE_ROOT': self.root,
            'AGENTS_SKILLS_HOME': self.agents_skills,
            'REG': self.root / 'installation/registry.json',
            'PROJ': self.root / 'registry/projects.json',
        })
        output = io.StringIO()
        with patch.object(sys, 'argv', [str(AEC), 'setup', '--mode', 'core-developer-trio']), \
                patch.object(skill_manager, 'install_registered_skills', side_effect=installer), \
                patch.object(skill_manager, 'sync_catalog', return_value=self.root / 'catalog'), \
                redirect_stdout(output):
            return main(), json.loads(output.getvalue())

    def test_setup_profile_modes_are_exact_and_noninteractive_native_is_default(self):
        registered = [*CORE_DEVELOPER_TRIO, 'brainstorming']
        self.assertEqual(resolve_setup_profile(None, [], interactive=False,
                         registered_external_names=registered), ('native', []))
        self.assertEqual(resolve_setup_profile('core-developer-trio', [], interactive=False,
                         registered_external_names=registered),
                         ('core-developer-trio', list(CORE_DEVELOPER_TRIO)))
        self.assertEqual(resolve_setup_profile('core-skills', ['brainstorming'], interactive=False,
                         registered_external_names=registered), ('core-skills', ['brainstorming']))
        with self.assertRaisesRegex(ValueError, 'unregistered external'):
            resolve_setup_profile('core-skills', ['not-registered'], interactive=False,
                                  registered_external_names=registered)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            resolve_setup_profile('core-skills', ['brainstorming', 'brainstorming'], interactive=False,
                                  registered_external_names=registered)
        with self.assertRaisesRegex(ValueError, 'explicit --mode core-skills'):
            resolve_setup_profile(None, ['brainstorming'], interactive=True,
                                  registered_external_names=registered)
        with self.assertRaisesRegex(ValueError, 'cancelled'):
            resolve_setup_profile(None, [], interactive=True,
                                  registered_external_names=registered,
                                  input_fn=lambda _prompt: (_ for _ in ()).throw(EOFError()),
                                  output_fn=lambda _message: None)

    def test_interactive_custom_profile_uses_exact_names_without_extra_confirmation(self):
        prompts = []
        answers = iter(['3', 'ponytail, verification-before-completion'])
        result = resolve_setup_profile(
            None, [], interactive=True,
            registered_external_names=CORE_DEVELOPER_TRIO,
            input_fn=lambda prompt: (prompts.append(prompt), next(answers))[1],
            output_fn=lambda _message: None,
        )
        self.assertEqual(result, ('core-skills', ['ponytail', 'verification-before-completion']))
        self.assertEqual(len(prompts), 2)
        self.assertIn('Exact skill names', prompts[1])

    def mark_bundle_rights_verified_for_test(self, root):
        manifest_path = root / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for component in manifest['components']:
            if component.get('type') != 'skill' or component.get('distribution_scope') not in {'aec_bundle', 'aec_local_only'}:
                continue
            component['distribution_scope'] = 'aec_bundle'
            skill_root = component['path'].rsplit('/', 1)[0]
            license_path = skill_root + '/LICENSE'
            (root / license_path).write_text('Test-only license evidence for synthetic AEC release.\n')
            rights_scope = ('generated_output' if component.get('creation_origin') == 'assistant_generated'
                            else 'user_authored' if component['name'] == 'aec-career-profile'
                            else 'aec_authored')
            if component.get('creation_origin') == 'project_created_for_aec':
                component['creation_origin'] = rights_scope
            component.update({
                'rights_scope': rights_scope,
                'rights_review_status': rights_scope + '_license_verified',
                'rights_holder': 'Synthetic Test Rights Holder',
                'license': 'TEST-ONLY',
                'license_file': license_path,
                'files': sorted(set(component['files'] + [license_path])),
            })
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
    def test_setup_seeds_clean_state_when_mutable_files_are_absent(self):
        state = self.home / 'new-state'
        result = run(self.home, 'setup', state_home=state)
        self.assertEqual(result.returncode, 0, result.stderr)
        setup_payload = json.loads(result.stdout)
        self.assertEqual(setup_payload['setup_profile']['mode'], 'native')
        self.assertEqual(setup_payload['setup_profile']['selected_external_skills'], [])
        self.assertEqual((state / 'config.toml').read_text(encoding="utf-8"), (self.root / 'defaults/config.toml').read_text(encoding="utf-8"))
        self.assertEqual(json.loads((state / 'installation/registry.json').read_text(encoding="utf-8")),
                         json.loads((self.root / 'defaults/registry.json').read_text(encoding="utf-8")))
        self.assertEqual(json.loads((state / 'installation/registry.json').read_text(encoding="utf-8"))['requirements'], [])
        self.assertEqual(setup_payload['graphify_parent']['action'], 'REGISTERED')
        self.assertEqual(setup_payload['native_usage_meter']['status'], 'CONFIGURED')
        codex_hooks = json.loads((self.codex / 'hooks.json').read_text(encoding="utf-8"))['hooks']
        self.assertEqual(len(codex_hooks['Stop']), 1)
        self.assertIn('usage hook codex', codex_hooks['Stop'][0]['hooks'][0]['command'])
        product = 'AI Engineering' if platform.system() in {'Windows', 'Darwin'} else 'ai-engineering'
        graph_store = self.home / 'data' / product / 'graphs'
        parent_registry = json.loads((graph_store / 'parent/registry.json').read_text(encoding="utf-8"))
        self.assertEqual([row['root_path'] for row in parent_registry['roots']], [str(self.root.resolve())])
        parent_graph = json.loads((graph_store / 'parent/graphify-out/graph.json').read_text(encoding="utf-8"))
        self.assertEqual(len(parent_graph['nodes']), 2)
        self.assertEqual(len(parent_graph['links']), 1)
        self.assertFalse((self.root / 'graphify-out').exists())
        global_instructions = (self.codex / 'AGENTS.md').read_text(encoding="utf-8")
        self.assertIn('Graphify storage independently writable outside source roots', global_instructions)
        self.assertIn('aec graph sync', global_instructions)
        self.assertIn('aec capability resolve', global_instructions)
        self.assertIn('caller-provided and negotiation-only', global_instructions)

    def test_setup_dry_run_does_not_create_external_graph_parent(self):
        result = run(self.home, 'setup', '--dry-run')
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload['graphify_parent']['status'], 'DRY_RUN')
        self.assertTrue(payload['graphify_parent']['would_register'])
        product = 'AI Engineering' if platform.system() in {'Windows', 'Darwin'} else 'ai-engineering'
        self.assertFalse((self.home / 'data' / product / 'graphs').exists())

    def test_setup_profiles_preview_exact_skills_without_network_or_payload_writes(self):
        trio = run(self.home, 'setup', '--dry-run', '--mode', 'core-developer-trio')
        self.assertEqual(trio.returncode, 0, trio.stderr)
        trio_result = json.loads(trio.stdout)
        self.assertEqual(trio_result['setup_profile']['mode'], 'core-developer-trio')
        self.assertEqual(trio_result['selected_external_skills']['status'], 'DRY_RUN')
        self.assertEqual([row['name'] for row in trio_result['selected_external_skills']['skills']],
                         list(CORE_DEVELOPER_TRIO))
        self.assertFalse(trio_result['selected_external_skills']['network_requested'])
        self.assertFalse(self.external_skills.exists())
        self.assertFalse(any((self.root/'skills'/name).exists() for name in CORE_DEVELOPER_TRIO))

        selected = run(self.home, 'setup', '--dry-run', '--mode', 'core-skills', '--skill', 'ponytail')
        self.assertEqual(selected.returncode, 0, selected.stderr)
        selected_result = json.loads(selected.stdout)
        self.assertEqual(selected_result['setup_profile']['selected_external_skills'], ['ponytail'])
        self.assertEqual([row['name'] for row in selected_result['selected_external_skills']['skills']],
                         ['ponytail'])

    def test_setup_rejects_invalid_skill_selection_before_client_writes(self):
        result = run(self.home, 'setup', '--mode', 'core-skills', '--skill', 'unknown-skill')
        self.assertEqual(result.returncode, 2)
        self.assertIn('unregistered external skill', result.stderr)
        self.assertFalse((self.codex/'AGENTS.md').exists())
        self.assertFalse(self.external_skills.exists())

    def test_registered_setup_install_keeps_external_payload_and_upstream_rights_outside_aec(self):
        import skill_manager
        from unittest.mock import patch

        def fake_materialize(sources, destination):
            resolved = {}
            for name in sources:
                source = Path(destination)/name
                source.mkdir(parents=True)
                manifest_name = 'diagnosing-bugs' if name == 'mattpocock-diagnosing-bugs' else name
                body = (f'---\nname: {manifest_name}\n'
                        'description: Upstream diagnosis fixture description.\n---\n\n'
                        '# Upstream skill fixture\n\nUpstream instructions.\n') if name == 'mattpocock-diagnosing-bugs' else (
                        f'---\nname: {name}\ndescription: Upstream test fixture.\n---\n\n'
                        f'# {name}\n\nUpstream instructions.\n')
                (source/'SKILL.md').write_text(body, encoding='utf-8')
                (source/'LICENSE').write_text('MIT License\nTest upstream notice.\n', encoding='utf-8')
                if name == 'mattpocock-diagnosing-bugs':
                    (source/'agents').mkdir()
                    (source/'agents/openai.yaml').write_text(
                        'display_name: "Upstream display name"\n', encoding='utf-8')
                resolved[name] = source
            return resolved

        with patch('skill_sources.materialize_github_skills', side_effect=fake_materialize) as source_loader:
            result = skill_manager.install_registered_skills(
                self.root, self.home, list(CORE_DEVELOPER_TRIO))
            repeated = skill_manager.install_registered_skills(
                self.root, self.home, list(CORE_DEVELOPER_TRIO))
        self.assertEqual(result['status'], 'ADDED_ALL')
        self.assertEqual(repeated['status'], 'UNCHANGED')
        source_loader.assert_called_once()
        for name in CORE_DEVELOPER_TRIO:
            installed = self.external_skills/name
            self.assertTrue((installed/'SKILL.md').is_file())
            self.assertTrue((installed/'LICENSE').is_file())
            self.assertFalse((self.root/'skills'/name).exists())
            for path in (self.agents_skills/name, self.codex/'skills'/name, self.home/'.claude/skills'/name):
                self.assertTrue(path.is_symlink(), str(path))
        matt_skill = (self.external_skills/'mattpocock-diagnosing-bugs/SKILL.md').read_text()
        self.assertIn('name: "mattpocock-diagnosing-bugs"', matt_skill)
        registry = json.loads((self.root/'installation/skills.json').read_text())
        matt_metadata = registry['managed']['mattpocock-diagnosing-bugs']
        self.assertEqual(matt_metadata['source_revision'], '3744ea927a04433bce380acf70dcb4e7aa18c217')
        self.assertEqual(matt_metadata['license'], 'MIT')
        self.assertTrue(matt_metadata['local_patches'])
        self.assertIn('especially when the cause is unclear or prior fixes failed',
                      matt_skill)
        self.assertIn('display_name: \"Matt Pocock: Diagnosing Bugs\"',
                      (self.external_skills/'mattpocock-diagnosing-bugs/agents/openai.yaml').read_text())

    def test_selected_setup_profile_invokes_installer_after_native_setup(self):
        calls = []

        def install(_root, _home, names, **kwargs):
            calls.append((list(names), kwargs.get('dry_run', False)))
            return {'status': 'DRY_RUN'} if kwargs.get('dry_run') else {'status': 'ADDED_ALL'}

        code, payload = self.run_setup_main(install)
        self.assertEqual(code, 0)
        self.assertEqual(payload['setup_profile']['mode'], 'core-developer-trio')
        self.assertEqual(payload['selected_external_skills']['status'], 'ADDED_ALL')
        self.assertEqual(calls, [(list(CORE_DEVELOPER_TRIO), True),
                                 (list(CORE_DEVELOPER_TRIO), False)])
        self.assertTrue((self.root / 'config.toml').is_file())

    def test_external_install_failure_keeps_native_setup_and_reports_partial(self):
        calls = []

        def install(_root, _home, names, **kwargs):
            calls.append((list(names), kwargs.get('dry_run', False)))
            if kwargs.get('dry_run'):
                return {'status': 'DRY_RUN'}
            raise OSError('upstream unavailable')

        code, payload = self.run_setup_main(install)
        self.assertEqual(code, 3)
        self.assertEqual(payload['setup_profile']['mode'], 'core-developer-trio')
        self.assertEqual(payload['selected_external_skills']['status'], 'PARTIAL')
        self.assertEqual(payload['selected_external_skills']['error'], 'upstream unavailable')
        self.assertTrue((self.root / 'config.toml').is_file())
        self.assertFalse(self.external_skills.exists())
        self.assertEqual(calls, [(list(CORE_DEVELOPER_TRIO), True),
                                 (list(CORE_DEVELOPER_TRIO), False)])

    def test_setup_and_router_exclude_unregistered_local_skill(self):
        unknown = self.root / 'skills/unregistered-local-skill'
        unknown.mkdir()
        (unknown / 'SKILL.md').write_text(
            '---\nname: unregistered-local-skill\ndescription: A local skill outside the AEC component inventory.\n---\n\n# External\n')

        setup = run(self.home, 'setup')

        self.assertEqual(setup.returncode, 0, setup.stderr)
        result = json.loads(setup.stdout)
        self.assertIn('unregistered-local-skill', result['excluded_unregistered_skills'])
        self.assertTrue((unknown / 'SKILL.md').is_file())
        self.assertFalse((self.codex / 'skills/unregistered-local-skill').exists())
        self.assertFalse((self.agents_skills / 'unregistered-local-skill').exists())

        stale_link = self.agents_skills / 'unregistered-local-skill'
        stale_link.symlink_to(unknown, target_is_directory=True)

        routed = run(self.home, 'skill', 'route', '--project', str(self.root),
                     '--task', 'Use unregistered-local-skill', '--catalog')
        self.assertEqual(routed.returncode, 0, routed.stderr)
        catalog = json.loads(routed.stdout)
        self.assertNotIn('unregistered-local-skill',
                         {item['name'] for item in catalog.get('skill_catalog', [])})
        blocked_sync = run(self.home, 'sync')
        self.assertEqual(blocked_sync.returncode, 3)
        self.assertEqual(json.loads(blocked_sync.stdout)['status'], 'BLOCKED')
        self.assertTrue(stale_link.is_symlink())

    def test_setup_never_links_third_party_payloads_from_the_aec_tree(self):
        external = self.make_local_external_skill()

        setup = run(self.home, 'setup')

        self.assertEqual(setup.returncode, 0, setup.stderr)
        for client_root in (self.agents_skills, self.codex/'skills', self.home/'.claude/skills'):
            link = client_root/'brainstorming'
            self.assertFalse(link.exists() or link.is_symlink(), str(link))
        checked = run(self.home, 'skill', 'check')
        self.assertEqual(checked.returncode, 1, checked.stderr)
        report = json.loads(checked.stdout)
        self.assertTrue(any('third-party skill payload must remain outside the AEC source tree' in issue
                            for issue in report['issues']))
        self.assertTrue((external/'SKILL.md').is_file())

    def test_aec_checkout_has_no_local_external_skill_payloads(self):
        manifest = json.loads((self.root/'manifest.json').read_text(encoding='utf-8'))
        external = [row for row in manifest['components']
                    if row.get('type') == 'skill' and row.get('distribution_scope') == 'local_external']
        self.assertEqual(len(external), 19)
        for component in external:
            with self.subTest(skill=component['name']):
                self.assertFalse((self.root/component['path']).exists())

    def test_update_refuses_unresolved_aec_bundle_rights_even_with_force(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        source = self.home / 'release-candidate-with-unresolved-rights'
        shutil.copytree(self.root, source)
        manifest_path = source / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        component = next(row for row in manifest['components']
                         if row.get('name') == 'aec-architecture' and row.get('type') == 'skill')
        component['distribution_scope'] = 'aec_bundle'
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
        original = (self.root / 'skills/aec-architecture/SKILL.md').read_bytes()
        backups = set((self.root / 'backups').iterdir()) if (self.root / 'backups').is_dir() else set()

        updated = run(self.home, 'update', '--source', str(source), '--force')

        self.assertEqual(updated.returncode, 2, updated.stderr)
        self.assertIn('AEC bundle skill ', updated.stderr)
        self.assertIn('not explicitly verified for distribution', updated.stderr)
        self.assertEqual((self.root / 'skills/aec-architecture/SKILL.md').read_bytes(), original)
        self.assertEqual(set((self.root / 'backups').iterdir()) if (self.root / 'backups').is_dir() else set(), backups)

    def test_local_only_skill_scope_keeps_no_license_state_out_of_release_pending(self):
        setup = run(self.home, 'setup')
        self.assertEqual(setup.returncode, 0, setup.stderr)
        skill = 'aec-architecture'
        self.assertTrue((self.codex / 'skills' / skill).is_symlink())
        self.assertTrue((self.agents_skills / skill).is_symlink())
        managed = json.loads((self.root / 'installation/managed-files.json').read_text(encoding="utf-8"))
        self.assertFalse(any(path.startswith('skills/' + skill + '/') for path in managed['files']))
        self.assertFalse(any(path.startswith('skills/brainstorming/') for path in managed['files']))

        routed = run(self.home, 'skill', 'route', '--project', str(self.root),
                     '--task', 'Use aec-architecture to review system design.')
        self.assertEqual(routed.returncode, 0, routed.stderr)
        recommendation = next(item for item in json.loads(routed.stdout)['recommendations']
                              if item['name'] == skill)
        self.assertEqual(recommendation['component_scope'], 'aec_local_only')
        self.assertEqual(recommendation['rights_review_status'], 'generated_output_no_license_grant')

        checked = run(self.home, 'skill', 'check')
        self.assertEqual(checked.returncode, 0, checked.stderr)
        rights = json.loads(checked.stdout)['rights_review']
        self.assertEqual(rights['status'], 'NO_DISTRIBUTION_BLOCKERS')
        self.assertEqual(rights['blocker_count'], 0)
        self.assertEqual(rights['pending_count'], 0)
        self.assertEqual(rights['pending'], [])
        local_only_outside_scope = {item['name'] for item in rights['out_of_distribution_scope']
                                    if item.get('distribution_scope') == 'aec_local_only'}
        expected = {item['name'] for item in json.loads((self.root / 'manifest.json').read_text(encoding="utf-8"))['components']
                    if item.get('type') == 'skill' and item.get('distribution_scope') == 'aec_local_only'}
        self.assertEqual(local_only_outside_scope, expected)

    def test_update_transition_to_local_only_preserves_existing_skill_payload(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        source = self.home / 'local-only-release'
        shutil.copytree(self.root, source)
        skill_path = self.root / 'skills/aec-architecture/SKILL.md'
        original = skill_path.read_bytes()

        # Simulate an installation whose previous release baseline managed this skill.
        manifest_path = self.root / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        component = next(row for row in manifest['components']
                         if row.get('type') == 'skill' and row.get('name') == 'aec-architecture')
        component['distribution_scope'] = 'aec_bundle'
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
        baseline_path = self.root / 'installation/managed-files.json'
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        baseline['files']['skills/aec-architecture/SKILL.md'] = hashlib.sha256(original).hexdigest()
        baseline['files']['manifest.json'] = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        baseline_path.write_text(json.dumps(baseline, indent=2) + '\n')

        updated = run(self.home, 'update', '--source', str(source), '--force')

        self.assertEqual(updated.returncode, 0, updated.stderr)
        self.assertEqual(skill_path.read_bytes(), original)
        new_baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        self.assertFalse(any(path.startswith('skills/aec-architecture/') for path in new_baseline['files']))

    def test_update_refuses_aec_authored_skill_with_license_still_pending(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        source = self.home / 'release-candidate-with-pending-license'
        shutil.copytree(self.root, source)
        self.mark_bundle_rights_verified_for_test(source)
        manifest_path = source / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        component = next(row for row in manifest['components']
                         if row.get('name') == 'aec-architecture' and row.get('type') == 'skill')
        component['rights_review_status'] = 'aec_authored_license_pending'
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')

        updated = run(self.home, 'update', '--source', str(source), '--force')

        self.assertEqual(updated.returncode, 2, updated.stderr)
        self.assertIn('not explicitly verified for distribution', updated.stderr)

    def test_update_refuses_assistant_generated_output_until_license_is_verified(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        source = self.home / 'release-candidate-with-ai-output-rights-pending'
        shutil.copytree(self.root, source)
        self.mark_bundle_rights_verified_for_test(source)
        manifest_path = source / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        component = next(row for row in manifest['components']
                         if row.get('name') == 'aec-architecture' and row.get('type') == 'skill')
        component.update({
            'creation_origin': 'assistant_generated',
            'rights_scope': 'generated_output',
            'rights_review_status': 'generated_output_license_pending',
        })
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')

        updated = run(self.home, 'update', '--source', str(source), '--force')

        self.assertEqual(updated.returncode, 2, updated.stderr)
        self.assertIn('not explicitly verified for distribution', updated.stderr)

    def test_update_requires_each_bundled_skill_license_in_its_inventory(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        source = self.home / 'release-candidate-without-license-record'
        shutil.copytree(self.root, source)
        self.mark_bundle_rights_verified_for_test(source)
        manifest_path = source / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        component = next(row for row in manifest['components']
                         if row.get('name') == 'aec-architecture' and row.get('type') == 'skill')
        component.pop('license_file')
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')

        updated = run(self.home, 'update', '--source', str(source), '--force')

        self.assertEqual(updated.returncode, 2, updated.stderr)
        self.assertIn('must list its own license_file in its files inventory', updated.stderr)

    def test_update_never_copies_local_external_or_unregistered_skill_payloads(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        source = self.home / 'release-candidate'
        shutil.copytree(self.root, source)
        self.mark_bundle_rights_verified_for_test(source)
        third_party = source / 'skills/brainstorming'
        third_party.mkdir()
        (third_party / 'SKILL.md').write_text('third-party payload must stay external\n')
        (third_party / 'LICENSE').write_text('Synthetic upstream license.\n')
        unknown = source / 'skills/unregistered-release-skill'
        unknown.mkdir()
        (unknown / 'SKILL.md').write_text(
            '---\nname: unregistered-release-skill\ndescription: Never include this in an AEC release.\n---\n\n# External\n')

        updated = run(self.home, 'update', '--source', str(source), '--force')

        self.assertEqual(updated.returncode, 0, updated.stderr)
        self.assertFalse((self.root / 'skills/brainstorming').exists())
        self.assertFalse((self.root / 'skills/unregistered-release-skill').exists())
        managed = json.loads((self.root / 'installation/managed-files.json').read_text(encoding="utf-8"))
        self.assertFalse(any(path.startswith('skills/brainstorming/') for path in managed['files']))
        self.assertFalse(any(path.startswith('skills/unregistered-release-skill/') for path in managed['files']))

    def test_update_rejects_third_party_skill_mislabeled_as_aec_bundle_even_with_force(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        source = self.home / 'release-candidate-with-conflicting-rights'
        shutil.copytree(self.root, source)
        manifest_path = source / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        component = next(row for row in manifest['components']
                         if row.get('name') == 'brainstorming' and row.get('type') == 'skill')
        component['distribution_scope'] = 'aec_bundle'
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
        third_party = source / 'skills/brainstorming'
        third_party.mkdir()
        (third_party / 'SKILL.md').write_text('unlicensed third-party payload\n')

        updated = run(self.home, 'update', '--source', str(source), '--force')

        self.assertEqual(updated.returncode, 2, updated.stderr)
        self.assertIn('third-party skill brainstorming must use local_external', updated.stderr)
        self.assertFalse((self.root / 'skills/brainstorming').exists())
        managed = json.loads((self.root / 'installation/managed-files.json').read_text(encoding="utf-8"))
        self.assertFalse(any(path.startswith('skills/brainstorming/') for path in managed['files']))

    def test_update_rejects_unregistered_release_file_even_with_force(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        source = self.home / 'release-candidate-with-unregistered-code'
        shutil.copytree(self.root, source)
        external_code = source / 'scripts' / 'unregistered-helper.py'
        external_code.write_text('# unregistered component; must not enter the AEC package\n')

        updated = run(self.home, 'update', '--source', str(source), '--force')

        self.assertEqual(updated.returncode, 2, updated.stderr)
        self.assertIn('unregistered release payload file', updated.stderr)
        self.assertFalse((self.root / 'scripts' / 'unregistered-helper.py').exists())

    def test_update_rejects_unregistered_file_inside_registered_directories(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        for relative in ('templates/standard/vendor-helper.md',
                         'skills/aec-architecture/vendor-helper.md'):
            with self.subTest(relative=relative):
                source = self.home / ('candidate-' + relative.split('/')[0])
                if source.exists():
                    shutil.rmtree(source)
                shutil.copytree(self.root, source)
                if relative.startswith('skills/'):
                    manifest_path = source / 'manifest.json'
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    component = next(row for row in manifest['components']
                                     if row.get('type') == 'skill' and row.get('name') == 'aec-architecture')
                    component['distribution_scope'] = 'aec_bundle'
                    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
                extra = source / relative
                extra.parent.mkdir(parents=True, exist_ok=True)
                extra.write_text('# unregistered component file\n')

                updated = run(self.home, 'update', '--source', str(source), '--force')

                self.assertEqual(updated.returncode, 2, updated.stderr)
                self.assertIn('unregistered release payload file', updated.stderr)
                self.assertFalse((self.root / relative).exists())

    def test_skill_inventory_rejects_conflicting_third_party_bundle_metadata(self):
        manifest_path = self.root / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        component = next(row for row in manifest['components']
                         if row.get('name') == 'brainstorming' and row.get('type') == 'skill')
        component['distribution_scope'] = 'aec_bundle'
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')

        result = run(self.home, 'skill', 'list')

        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('third-party skill brainstorming must use local_external', result.stderr)

    def test_release_manifest_does_not_embed_third_party_skill_purpose_text(self):
        manifest = json.loads((self.root / 'manifest.json').read_text(encoding="utf-8"))
        external_skills = [row for row in manifest['components']
                           if row.get('type') == 'skill' and row.get('distribution_scope') == 'local_external']

        self.assertTrue(external_skills)
        for component in external_skills:
            with self.subTest(skill=component['name']):
                self.assertNotIn('purpose', component)

    def tearDown(self):
        if self.previous_external_skills_home is None:
            os.environ.pop('AEC_EXTERNAL_SKILLS_HOME', None)
        else:
            os.environ['AEC_EXTERNAL_SKILLS_HOME'] = self.previous_external_skills_home
        if self.previous_state_home is None:
            os.environ.pop('AEC_STATE_HOME', None)
        else:
            os.environ['AEC_STATE_HOME'] = self.previous_state_home
        self.tmp.cleanup()

    def test_version_help_doctor_and_status(self):
        self.assertIn('AEC 1.0.0', run(self.home, 'version').stdout)
        self.assertEqual(run(self.home, 'help').returncode, 0)
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        self.assertEqual(run(self.home, 'doctor').returncode, 0)
        doctor=json.loads(run(self.home, 'doctor').stdout)
        expected_skills=sum(1 for _ in (self.root/'skills').glob('*/SKILL.md'))
        self.assertEqual(doctor['codex_global_skill_links'], expected_skills)
        self.assertEqual(doctor['codex_legacy_skill_dir'], str((self.codex/'skills').resolve()))
        self.assertEqual(doctor['codex_global_skill_dir'], str(self.agents_skills.resolve()))
        self.assertEqual(doctor['root'], str(self.root.resolve()))
        self.assertEqual(run(self.home, 'status').returncode, 0)

    def test_usage_meter_cli_installs_reports_and_removes_codex_hook(self):
        setup = run(self.home, 'usage', 'setup')
        self.assertEqual(setup.returncode, 0, setup.stderr)
        self.assertEqual(json.loads(setup.stdout)['status'], 'CONFIGURED')

        status = run(self.home, 'usage', 'status')
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertTrue(json.loads(status.stdout)['configured'])
        hooks = json.loads((self.codex / 'hooks.json').read_text(encoding='utf-8'))['hooks']
        self.assertEqual(len(hooks['Stop']), 1)
        self.assertIn('usage hook codex', hooks['Stop'][0]['hooks'][0]['command'])

        removed = run(self.home, 'usage', 'remove')
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertEqual(json.loads(removed.stdout)['status'], 'REMOVED')
        self.assertNotIn('Stop', json.loads((self.codex / 'hooks.json').read_text(encoding='utf-8')).get('hooks', {}))

    def test_aec_home_override_selects_an_alternate_install_root(self):
        custom_root = self.home / 'portable-aec'
        shutil.copytree(self.root, custom_root)
        result = run(self.home, 'doctor', aec_home=custom_root)
        doctor = json.loads(result.stdout)
        self.assertEqual(doctor['root'], str(custom_root.resolve()))

    def test_invalid_aec_home_is_rejected(self):
        invalid_root = self.home / 'not-an-aec-install'
        invalid_root.mkdir()
        result = run(self.home, 'doctor', aec_home=invalid_root)
        self.assertEqual(result.returncode, 1)
        self.assertIn('AEC_HOME must point to an AEC installation', result.stderr)

    def test_cli_location_is_default_install_root_without_override(self):
        result = run(self.home, 'doctor', aec_home=False)
        doctor = json.loads(result.stdout)
        self.assertEqual(doctor['root'], str(Path(__file__).resolve().parents[1]))

    def test_codex_home_override_is_used_for_setup(self):
        custom_codex = self.home / 'portable-codex'
        result = run(self.home, 'setup', codex_home=custom_codex)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('<!-- AEC BEGIN -->', (custom_codex / 'AGENTS.md').read_text(encoding="utf-8"))
        self.assertFalse((self.codex / 'AGENTS.md').exists())
        source = self.make_skill_source('aec-custom-codex')
        added = run(self.home, 'skill', 'add', 'aec-custom-codex', str(source), codex_home=custom_codex)
        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertTrue((custom_codex / 'skills/aec-custom-codex').is_symlink())
        self.assertFalse((self.codex / 'skills/aec-custom-codex').exists())
        doctor = json.loads(run(self.home, 'doctor', codex_home=custom_codex).stdout)
        self.assertEqual(doctor['codex_legacy_skill_dir'], str((custom_codex / 'skills').resolve()))

    def test_setup_preserves_user_text_and_is_idempotent(self):
        agents = self.codex / 'AGENTS.md'
        agents.write_text('# Existing\nKeep me.\n')
        first = run(self.home, 'setup')
        self.assertEqual(first.returncode, 0, first.stderr)
        text = agents.read_text(encoding="utf-8")
        self.assertTrue(text.startswith('# Existing\nKeep me.'))
        self.assertEqual(text.count('<!-- AEC BEGIN -->'), 1)
        expected_names={p.parent.name for p in (self.root/'skills').glob('*/SKILL.md')}
        self.assertEqual({p.name for p in (self.codex/'skills').iterdir()}, expected_names)
        self.assertEqual({p.name for p in self.agents_skills.iterdir()}, expected_names)
        self.assertTrue(all((self.agents_skills/name).is_symlink() and ((self.agents_skills/name)/'SKILL.md').is_file() for name in expected_names))
        second = run(self.home, 'setup')
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(agents.read_text(encoding="utf-8"), text)
        self.assertEqual(text.count('<!-- AEC BEGIN -->'), 1)
        managed=json.loads((self.root/'installation/managed-files.json').read_text(encoding="utf-8"))
        self.assertIn('manifest.json',managed['files'])

    def test_setup_installs_native_worker_profiles_without_overriding_models_or_authority(self):
        codex_config = self.codex / 'config.toml'
        codex_config.write_text('model = "user-coordinator-model"\n[agents]\ndefault_subagent_model = "user-worker-model"\n')
        claude_root = self.home / '.claude'
        claude_config = claude_root / 'settings.json'
        claude_config.parent.mkdir(parents=True, exist_ok=True)
        claude_config.write_text('{"env":{"CLAUDE_CODE_SUBAGENT_MODEL":"user-worker-model"}}\n')
        codex_before = codex_config.read_bytes()
        claude_before = claude_config.read_bytes()

        result = run(self.home, 'setup')

        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['agent_profiles']['status'], 'CONFIGURED')
        codex_profile = self.codex / 'agents/aec-worker.toml'
        claude_profile = claude_root / 'agents/aec-worker.md'
        self.assertTrue(codex_profile.is_file())
        self.assertTrue(claude_profile.is_file())
        import tomllib
        codex_agent = tomllib.loads(codex_profile.read_text(encoding="utf-8"))
        self.assertEqual(codex_agent['name'], 'aec-worker')
        self.assertNotIn('model', codex_agent)
        self.assertNotIn('model_reasoning_effort', codex_agent)
        self.assertNotIn('model_provider', codex_agent)
        self.assertNotIn('tools', codex_agent)
        self.assertNotIn('approval_policy', codex_agent)
        self.assertNotIn('sandbox_mode', codex_agent)
        frontmatter = claude_profile.read_text(encoding="utf-8").split('---', 2)[1]
        self.assertIn('name: aec-worker', frontmatter)
        self.assertNotIn('\nmodel:', frontmatter)
        self.assertNotIn('\neffort:', frontmatter)
        self.assertNotIn('permissionMode:', frontmatter)
        self.assertNotIn('tools:', frontmatter)
        self.assertNotIn('disallowedTools:', frontmatter)
        for instructions in (codex_agent['developer_instructions'], claude_profile.read_text(encoding="utf-8")):
            for phrase in (
                'project root', 'writable scope', 'evidence', 'request additional context',
                'return at most 250 words', 'conclusion/status', 'changed files',
                'tests (ran, proposed, or not run)', 'evidence (up to five source pointers)',
                'risk/blocker', 'next action/context request',
                'native client output caps remain client-controlled',
            ):
                self.assertIn(phrase, instructions.lower())
        self.assertEqual(codex_config.read_bytes(), codex_before)
        # `aec setup` may add its existing prompt-hook registration; preserve
        # the user's worker-model preference instead of requiring byte identity.
        self.assertEqual(json.loads(claude_config.read_text(encoding="utf-8"))['env'],
                         json.loads(claude_before)['env'])

    def test_setup_emits_complete_packet_and_worker_return_contract(self):
        result = run(self.home, 'setup')
        self.assertEqual(result.returncode, 0, result.stderr)

        coordinator = (self.codex / 'AGENTS.md').read_text(encoding="utf-8").lower()
        packet_fields = (
            'task goal and acceptance evidence',
            'relevant graphify query/revision and source-verified findings with source pointers',
            'authorized scope and explicit boundaries',
            'one-writer file/component ownership',
            'inputs and dependencies',
            'expected output',
            'risks and open questions',
            'applicable skill instructions',
            'proposed focused tests',
        )
        for field in packet_fields:
            with self.subTest(field=field):
                self.assertIn(field, coordinator)

        profiles = (
            (self.codex / 'agents/aec-worker.toml').read_text(encoding="utf-8"),
            (self.home / '.claude/agents/aec-worker.md').read_text(encoding="utf-8"),
        )
        return_fields = (
            'exact assignment packet', 'graphify findings', 'source pointers', 'owned files',
            'return at most 250 words', 'conclusion/status', 'changed files',
            'tests (ran, proposed, or not run)', 'evidence (up to five source pointers)',
            'risk/blocker', 'next action/context request',
            'native client output caps remain client-controlled',
        )
        for profile in profiles:
            for field in return_fields:
                with self.subTest(profile=profile[:40], field=field):
                    self.assertIn(field, profile.lower())

    def test_agent_profile_setup_respects_client_path_overrides_and_unmanaged_conflicts(self):
        custom_codex = self.home / 'portable-codex'
        custom_claude = self.home / 'portable-claude'
        conflict = custom_codex / 'agents/aec-worker.toml'
        conflict.parent.mkdir(parents=True)
        conflict.write_text('name = "my-worker"\ndescription = "User-owned profile"\n')
        before = conflict.read_bytes()

        result = run(self.home, 'agents', 'setup', '--client', 'codex',
                     codex_home=custom_codex, claude_config_dir=custom_claude)

        self.assertEqual(result.returncode, 3, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertEqual(conflict.read_bytes(), before)
        self.assertFalse((custom_claude / 'agents/aec-worker.md').exists())

        dry = run(self.home, 'agents', 'setup', '--client', 'claude', '--dry-run',
                  codex_home=custom_codex, claude_config_dir=custom_claude)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertEqual(json.loads(dry.stdout)['status'], 'DRY_RUN')
        self.assertFalse((custom_claude / 'agents/aec-worker.md').exists())

        installed = run(self.home, 'agents', 'setup', '--client', 'claude',
                        codex_home=custom_codex, claude_config_dir=custom_claude)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertTrue((custom_claude / 'agents/aec-worker.md').is_file())
        self.assertFalse((self.home / '.claude/agents/aec-worker.md').exists())

    def test_agent_profile_setup_blocks_symlinked_paths_outside_client_roots(self):
        custom_codex = self.home / 'codex-profile'
        outside = self.home / 'outside-profile-target'
        outside.mkdir()
        custom_codex.mkdir()
        (custom_codex / 'agents').symlink_to(outside, target_is_directory=True)

        escaped_directory = run(self.home, 'agents', 'setup', '--client', 'codex', codex_home=custom_codex)

        self.assertEqual(escaped_directory.returncode, 3, escaped_directory.stderr)
        self.assertEqual(json.loads(escaped_directory.stdout)['status'], 'BLOCKED')
        self.assertFalse((outside / 'aec-worker.toml').exists())

        custom_claude = self.home / 'claude-profile'
        agents_dir = custom_claude / 'agents'
        agents_dir.mkdir(parents=True)
        outside_profile = outside / 'user-owned.md'
        outside_profile.write_text('user-owned profile\n')
        (agents_dir / 'aec-worker.md').symlink_to(outside_profile)
        before = outside_profile.read_bytes()

        escaped_file = run(self.home, 'agents', 'setup', '--client', 'claude',
                           claude_config_dir=custom_claude)

        self.assertEqual(escaped_file.returncode, 3, escaped_file.stderr)
        self.assertEqual(json.loads(escaped_file.stdout)['status'], 'BLOCKED')
        self.assertEqual(outside_profile.read_bytes(), before)

    def test_agent_profile_refresh_preserves_user_worker_model_override(self):
        first = run(self.home, 'agents', 'setup', '--client', 'codex')
        self.assertEqual(first.returncode, 0, first.stderr)
        profile = self.codex / 'agents/aec-worker.toml'
        profile.write_text(profile.read_text(encoding="utf-8") + '\nmodel = "user-worker-model"\n')

        refreshed = run(self.home, 'agents', 'setup', '--client', 'codex')

        self.assertEqual(refreshed.returncode, 0, refreshed.stderr)
        import tomllib
        self.assertEqual(tomllib.loads(profile.read_text(encoding="utf-8"))['model'], 'user-worker-model')
        self.assertIn('AEC MANAGED BEGIN', profile.read_text(encoding="utf-8"))

        claude_first = run(self.home, 'agents', 'setup', '--client', 'claude')
        self.assertEqual(claude_first.returncode, 0, claude_first.stderr)
        claude_profile = self.home / '.claude/agents/aec-worker.md'
        claude_text = claude_profile.read_text(encoding="utf-8").replace(
            '# AEC MANAGED FRONTMATTER END\n---',
            '# AEC MANAGED FRONTMATTER END\nmodel: user-worker-model\n---')
        claude_profile.write_text(claude_text)

        claude_refreshed = run(self.home, 'agents', 'setup', '--client', 'claude')
        self.assertEqual(claude_refreshed.returncode, 0, claude_refreshed.stderr)
        self.assertIn('model: user-worker-model', claude_profile.read_text(encoding="utf-8"))

    def test_agent_profile_remove_deletes_only_unchanged_managed_profiles(self):
        setup = run(self.home, 'agents', 'setup', '--client', 'all')
        self.assertEqual(setup.returncode, 0, setup.stderr)
        codex_profile = self.codex / 'agents/aec-worker.toml'
        claude_profile = self.home / '.claude/agents/aec-worker.md'
        codex_profile.write_text(codex_profile.read_text(encoding="utf-8") + '\nmodel = "user-worker-model"\n')
        customized = codex_profile.read_bytes()

        removed = run(self.home, 'agents', 'remove', '--client', 'all')

        self.assertEqual(removed.returncode, 3, removed.stderr)
        self.assertEqual(json.loads(removed.stdout)['status'], 'BLOCKED')
        self.assertEqual(codex_profile.read_bytes(), customized)
        self.assertTrue(claude_profile.is_file())  # all-client removal preflights before changing either profile

        removed_claude = run(self.home, 'agents', 'remove', '--client', 'claude')
        self.assertEqual(removed_claude.returncode, 0, removed_claude.stderr)
        self.assertFalse(claude_profile.exists())
        self.assertTrue(codex_profile.is_file())

    def test_setup_refreshes_stale_managed_global_instructions(self):
        agents = self.codex / 'AGENTS.md'
        agents.write_text(
            '# User heading\nKeep this text.\n'
            '<!-- AEC BEGIN -->\nOld AEC instructions.\n<!-- AEC END -->\n'
            'Keep this footer.\n'
        )

        result = run(self.home, 'setup')

        self.assertEqual(result.returncode, 0, result.stderr)
        updated = agents.read_text(encoding="utf-8")
        self.assertIn('# User heading\nKeep this text.\n', updated)
        self.assertIn('Keep this footer.\n', updated)
        self.assertNotIn('Old AEC instructions.', updated)
        self.assertIn('coordinator-first', updated.lower())
        self.assertIn('Graphify', updated)
        self.assertIn('active CLI/IDE session', updated)
        self.assertIn('native worker profiles', updated)
        self.assertIn('effective model', updated)
        for phrase in ('acceptance evidence', 'independent bounded tasks',
                       'owned files', 'proposed tests',
                       'task-list item an owner, dependencies, output, acceptance evidence, and focused test',
                       'verify and record each item before preparing its successor',
                       'final integration tests, repair failures, and rerun affected tests',
                       'Graphify query text in English',
                       'refresh only affected indexed Graphify sources',
                       'leave the next task unprepared'):
            self.assertIn(phrase, updated)
        self.assertEqual(updated.count('<!-- AEC BEGIN -->'), 1)
        self.assertEqual(updated.count('<!-- AEC END -->'), 1)

    def test_scan_is_read_only_and_excludes_dependencies_and_named_secrets(self):
        p = self.home / 'repo'; p.mkdir()
        (p / 'package.json').write_text('{"name":"demo"}')
        (p / '.env').write_text('not-a-real-secret')
        (p / 'node_modules').mkdir(); (p / 'node_modules/secret.js').write_text('ignored')
        before = {x.relative_to(p).as_posix(): x.read_bytes() for x in p.rglob('*') if x.is_file()}
        r = run(self.home, 'scan', str(p))
        self.assertEqual(r.returncode, 0, r.stderr)
        report = json.loads(r.stdout)
        self.assertEqual(report['classification'], 'EXISTING_UNFAMILIAR')
        self.assertEqual(report['project_lifecycle'], 'CONTINUING')
        self.assertEqual(report['lifecycle_evidence'], 'existing_content_or_registration')
        self.assertEqual(report['flow_gate']['status'], 'READY_FOR_NEXT_GATE')
        self.assertEqual(report['flow_gate']['project_memory_status'], 'BASELINE_REQUIRED')
        self.assertEqual(
            report['flow_gate']['next_gate'],
            'ESTABLISH_MEMORY_BASELINE_OR_SESSION_PACKET_BEFORE_SUBSTANTIAL_WORK',
        )
        self.assertNotIn('.env', report['evidence_files'])
        self.assertNotIn('node_modules/secret.js', report['evidence_files'])
        after = {x.relative_to(p).as_posix(): x.read_bytes() for x in p.rglob('*') if x.is_file()}
        self.assertEqual(before, after)

    def test_scan_reports_missing_unregistered_path_as_unresolved_without_creating_it(self):
        p = self.home / 'registered-but-unmounted-project'
        r = run(self.home, 'scan', str(p))
        self.assertEqual(r.returncode, 0, r.stderr)
        report = json.loads(r.stdout)
        self.assertEqual(report['classification'], 'NEW')
        self.assertEqual(report['project_lifecycle'], 'UNRESOLVED')
        self.assertEqual(report['lifecycle_evidence'], 'target_missing')
        self.assertFalse(report['workspace_available'])
        self.assertEqual(report['observed_evidence_count'], 0)
        self.assertEqual(report['flow_gate']['status'], 'BLOCKED')
        self.assertEqual(report['flow_gate']['next_gate'], 'RESOLVE_SELECTED_PROJECT_ROOT')
        self.assertFalse(p.exists())

    def test_scan_identifies_registered_missing_path_as_continuing_but_unavailable(self):
        p = self.home / 'registered-unmounted-project'
        registration_source = self.home / 'registration-source'
        registration_source.mkdir()
        result = run(self.home, 'adopt', str(registration_source), '--profile', 'minimal')
        self.assertEqual(result.returncode, 0, result.stderr)
        projects_path = self.root / 'registry/projects.json'
        projects = json.loads(projects_path.read_text(encoding='utf-8'))
        projects['projects'][0]['path'] = str(p.resolve())
        projects_path.write_text(json.dumps(projects), encoding='utf-8')
        report = json.loads(run(self.home, 'scan', str(p)).stdout)
        self.assertEqual(report['classification'], 'INCOMPLETE')
        self.assertEqual(report['project_lifecycle'], 'CONTINUING')
        self.assertEqual(report['lifecycle_evidence'], 'registered_target_missing')
        self.assertFalse(report['workspace_available'])
        self.assertEqual(report['flow_gate']['status'], 'BLOCKED')
        self.assertEqual(report['flow_gate']['next_gate'], 'MOUNT_OR_RECONNECT_SELECTED_PROJECT_ROOT')

    def test_scan_reports_continuing_memory_and_handoff_sources_as_review_gate(self):
        p = self.home / 'continue-project'; p.mkdir()
        (p / 'pyproject.toml').write_text('[project]\nname="continue-project"\n')
        (p / 'PROJECT.md').write_text('# Project\nVerified purpose.\n')
        (p / 'STATUS.md').write_text('# Status\nCurrent work.\n')
        (p / 'docs').mkdir()
        (p / 'docs/HANDOFF.md').write_text('# Handoff\nResume here.\n')

        report = json.loads(run(self.home, 'scan', str(p)).stdout)

        self.assertEqual(report['project_lifecycle'], 'CONTINUING')
        self.assertEqual(report['flow_gate']['status'], 'READY_FOR_NEXT_GATE')
        self.assertEqual(report['flow_gate']['project_memory_status'], 'PRESENT_REVALIDATE')
        self.assertEqual(report['flow_gate']['memory_sources'], ['PROJECT.md', 'STATUS.md'])
        self.assertEqual(report['flow_gate']['handoff_sources'], ['docs/HANDOFF.md'])
        self.assertEqual(
            report['flow_gate']['next_gate'],
            'READ_AND_REVALIDATE_CANONICAL_MEMORY_AND_HANDOFF',
        )

    def test_scan_reports_empty_directory_as_fresh_without_writing(self):
        p = self.home / 'empty-project'; p.mkdir()
        before = list(p.iterdir())
        result = json.loads(run(self.home, 'scan', str(p)).stdout)
        self.assertEqual(result['classification'], 'NEW')
        self.assertEqual(result['project_lifecycle'], 'FRESH')
        self.assertEqual(result['lifecycle_evidence'], 'target_empty')
        self.assertTrue(result['workspace_available'])
        self.assertEqual(result['flow_gate']['status'], 'READY_FOR_NEXT_GATE')
        self.assertEqual(result['flow_gate']['project_memory_status'], 'NOT_REQUIRED_BEFORE_REQUIREMENTS')
        self.assertEqual(
            result['flow_gate']['requirements_status'],
            'USER_APPROVED_REQUIREMENTS_AND_ACCEPTANCE_REQUIRED',
        )
        self.assertEqual(
            result['flow_gate']['next_gate'],
            'CAPTURE_USER_APPROVED_REQUIREMENTS_AND_ACCEPTANCE',
        )
        self.assertEqual(list(p.iterdir()), before)

    def test_scan_rejects_missing_parent_for_new_project_target(self):
        p = self.home / 'unmounted' / 'fresh-project'
        result = run(self.home, 'scan', str(p))
        self.assertEqual(result.returncode, 2)
        self.assertIn('Parent directory for the project path is not available', result.stderr)
        self.assertFalse(p.exists())

    def test_profile_generation_and_existing_content_preservation(self):
        p = self.home / 'new'; p.mkdir()
        r = run(self.home, 'init', str(p), '--profile', 'enterprise')
        self.assertEqual(r.returncode, 0, r.stderr)
        agents = (p / 'AGENTS.md').read_text(encoding="utf-8")
        self.assertIn('<!-- AEC PROJECT MEMORY BEGIN -->', agents)
        self.assertIn('<!-- AEC PROJECT MEMORY END -->', agents)
        self.assertTrue((p / 'docs/00-product/PRD.md').exists())
        self.assertTrue((p / 'docs/01-requirements/REQUIREMENTS_TRACEABILITY.md').exists())
        existing = self.home / 'existing'; existing.mkdir()
        (existing / 'README.md').write_text('user content\n')
        (existing / 'package.json').write_text('{"name":"existing"}')
        r = run(self.home, 'adopt', str(existing), '--profile', 'standard')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((existing / 'README.md').read_text(encoding="utf-8"), 'user content\n')
        self.assertTrue((existing / 'docs/PRD.md').exists())
        projects = json.loads((self.root / 'registry/projects.json').read_text(encoding="utf-8"))['projects']
        self.assertEqual(sum(x['path'] == str(existing.resolve()) for x in projects), 1)

    def test_init_seeds_project_memory_habit(self):
        project = self.home / 'new-standard'; project.mkdir()
        result = run(self.home, 'init', str(project), '--profile', 'standard')

        self.assertEqual(result.returncode, 0, result.stderr)
        agents = (project / 'AGENTS.md').read_text(encoding="utf-8")
        self.assertIn('<!-- AEC PROJECT MEMORY BEGIN -->', agents)
        self.assertIn('<!-- AEC PROJECT MEMORY END -->', agents)
        self.assertIn('before substantial implementation', agents.lower())
        self.assertIn('docs/PROJECT_INDEX.md', agents)
        self.assertIn('docs/HANDOFF.md', agents)

    def test_adopt_appends_memory_habit_preserving_user_text_and_mode(self):
        project = self.home / 'adopted'; project.mkdir()
        (project / 'pyproject.toml').write_text('[project]\nname = "demo"\n')
        agents = project / 'AGENTS.md'
        agents.write_text('# Team rules\nKeep this custom rule.\n')
        agents.chmod(0o640)

        result = run(self.home, 'adopt', str(project), '--profile', 'minimal')

        self.assertEqual(result.returncode, 0, result.stderr)
        text = agents.read_text(encoding="utf-8")
        self.assertTrue(text.startswith('# Team rules\nKeep this custom rule.\n'))
        self.assertEqual(text.count('<!-- AEC PROJECT MEMORY BEGIN -->'), 1)
        self.assertEqual(text.count('<!-- AEC PROJECT MEMORY END -->'), 1)
        self.assertIn('before substantial implementation', text.lower())
        if os.name != 'nt':
            self.assertEqual(agents.stat().st_mode & 0o777, 0o640)

    def test_adopt_refreshes_stale_memory_block_and_preserves_surrounding_text(self):
        project = self.home / 'refresh-memory'; project.mkdir()
        (project / 'package.json').write_text('{"name":"demo"}')
        agents = project / 'AGENTS.md'
        agents.write_text(
            '# User rules\nKeep this heading.\n'
            '<!-- AEC PROJECT MEMORY BEGIN -->\nOld AEC memory instructions.\n'
            '<!-- AEC PROJECT MEMORY END -->\n'
            'Keep this footer.\n'
        )
        agents.chmod(0o640)

        result = run(self.home, 'adopt', str(project), '--profile', 'minimal')

        self.assertEqual(result.returncode, 0, result.stderr)
        updated = agents.read_text(encoding="utf-8")
        self.assertIn('# User rules\nKeep this heading.\n', updated)
        self.assertIn('Keep this footer.\n', updated)
        self.assertNotIn('Old AEC memory instructions.', updated)
        self.assertIn('desired outcome', updated.lower())
        self.assertEqual(updated.count('<!-- AEC PROJECT MEMORY BEGIN -->'), 1)
        if os.name != 'nt':
            self.assertEqual(agents.stat().st_mode & 0o777, 0o640)

    def test_adopt_project_memory_block_is_idempotent(self):
        project = self.home / 'repeat-adopt'; project.mkdir()
        (project / 'package.json').write_text('{"name":"demo"}')

        first = run(self.home, 'adopt', str(project), '--profile', 'minimal')
        self.assertEqual(first.returncode, 0, first.stderr)
        agents = project / 'AGENTS.md'
        first_bytes = agents.read_bytes()
        second = run(self.home, 'adopt', str(project), '--profile', 'minimal')

        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(agents.read_bytes(), first_bytes)
        self.assertEqual(agents.read_text(encoding="utf-8").count('<!-- AEC PROJECT MEMORY BEGIN -->'), 1)

    def test_read_only_and_dry_run_adopt_do_not_write_memory(self):
        for mode in ('--read-only', '--dry-run'):
            with self.subTest(mode=mode):
                project = self.home / mode.lstrip('-')
                project.mkdir()
                (project / 'package.json').write_text('{"name":"demo"}')
                agents = project / 'AGENTS.md'
                agents.write_text('# Keep this file\n')
                before = agents.read_bytes()

                result = run(self.home, 'adopt', str(project), '--profile', 'minimal', mode)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(agents.read_bytes(), before)
                self.assertFalse((self.root / 'registry/projects.json').exists())

    def test_adopt_rejects_partial_memory_markers_without_replacing_agents(self):
        project = self.home / 'partial-markers'; project.mkdir()
        (project / 'pyproject.toml').write_text('[project]\nname = "demo"\n')
        agents = project / 'AGENTS.md'
        original = '# User rules\n<!-- AEC PROJECT MEMORY BEGIN -->\n'
        agents.write_text(original)

        result = run(self.home, 'adopt', str(project), '--profile', 'minimal')

        self.assertEqual(result.returncode, 2)
        self.assertEqual(agents.read_text(encoding="utf-8"), original)
        self.assertIn('partial', result.stderr.lower())
        self.assertFalse((project / 'PROJECT.md').exists())
        self.assertFalse((self.root / 'registry/projects.json').exists())

    def test_adopt_skips_symlinked_agents_with_message(self):
        project = self.home / 'symlinked-agents'; project.mkdir()
        (project / 'pyproject.toml').write_text('[project]\nname = "demo"\n')
        source = self.home / 'outside-agents.md'
        source.write_text('# External shared instructions\n')
        agents = project / 'AGENTS.md'
        agents.symlink_to(source)

        result = run(self.home, 'adopt', str(project), '--profile', 'minimal')

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(agents.is_symlink())
        self.assertEqual(source.read_text(encoding="utf-8"), '# External shared instructions\n')
        self.assertIn('skipped', result.stdout.lower())

    def test_init_refuses_nonempty_project_and_dry_run_writes_nothing(self):
        p = self.home / 'nonempty'; p.mkdir(); f = p / 'keep'; f.write_text('keep')
        r = run(self.home, 'init', str(p), '--profile', 'standard')
        self.assertEqual(r.returncode, 2)
        self.assertEqual(list(p.iterdir()), [f])
        q = self.home / 'dry-run-target'
        r = run(self.home, 'init', str(q), '--profile', 'minimal', '--dry-run')
        self.assertEqual(r.returncode, 0)
        self.assertFalse(q.exists())

    def test_backup_rollback_restores_modified_and_deleted_file(self):
        f = self.codex / 'AGENTS.md'; f.write_text('original\n')
        r = run(self.home, 'backup')
        self.assertEqual(r.returncode, 0, r.stderr)
        f.write_text('changed\n'); f.unlink()
        r = run(self.home, 'rollback')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(f.read_text(encoding="utf-8"), 'original\n')

    def test_uninstall_preserves_project_and_framework_data(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        project = self.home / 'project'; project.mkdir(); marker = project / 'keep'; marker.write_text('keep')
        self.assertEqual(run(self.home, 'uninstall').returncode, 2)
        r = run(self.home, 'uninstall', '--confirm')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(marker.read_text(encoding="utf-8"), 'keep')
        self.assertFalse(self.root.exists())
        archive = Path(r.stdout.split('archived backups/reports at ', 1)[1].split(';', 1)[0])
        self.assertTrue((archive / 'installation/registry.json').is_file())
        self.assertFalse((self.home / '.local/bin/aec').exists())
        self.assertNotIn('<!-- AEC BEGIN -->', (self.codex / 'AGENTS.md').read_text(encoding="utf-8"))
        self.assertEqual(len(list((self.codex / 'skills').glob('aec-*'))), 0)
        self.assertEqual(len(list(self.agents_skills.glob('aec-*'))), 0)

    def test_setup_conflict_does_not_overwrite_user_skill_path(self):
        skill = self.codex / 'skills/aec-architecture'
        skill.parent.mkdir(parents=True); skill.mkdir()
        (skill / 'user.txt').write_text('preserve')
        r = run(self.home, 'setup')
        self.assertEqual(r.returncode, 3)
        self.assertEqual((skill / 'user.txt').read_text(encoding="utf-8"), 'preserve')
        self.assertFalse((self.codex / 'AGENTS.md').exists())

    def test_setup_conflict_in_official_global_skill_path_is_preserved(self):
        skill=self.agents_skills/'aec-implementation'
        skill.parent.mkdir(parents=True);skill.mkdir()
        (skill/'user.txt').write_text('preserve')
        r=run(self.home,'setup')
        self.assertEqual(r.returncode,3)
        self.assertEqual((skill/'user.txt').read_text(encoding="utf-8"),'preserve')
        self.assertFalse((self.codex/'AGENTS.md').exists())

    def test_uninstall_preserves_non_aec_skills(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        personal=self.home/'personal-skill';personal.mkdir()
        other=self.agents_skills/'personal-skill';other.symlink_to(personal,target_is_directory=True)
        r=run(self.home,'uninstall','--confirm')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertTrue(other.is_symlink())
        self.assertEqual(other.resolve(),personal.resolve())

    def test_backup_manifest_rebases_after_state_directory_moves(self):
        agents = self.codex / 'AGENTS.md'
        agents.write_text('original user instructions\n')
        backup_result = run(self.home, 'backup')
        self.assertEqual(backup_result.returncode, 0, backup_result.stderr)
        old_state = self.root
        backup_dir = Path(backup_result.stdout.strip())
        manifest = json.loads((backup_dir / 'manifest.json').read_text(encoding="utf-8"))
        self.assertEqual(manifest['schema_version'], 3)
        self.assertEqual(manifest['items'][0]['original_ref']['root'], 'codex')
        moved_state = self.home / 'new state location'
        moved_state.mkdir()
        import shutil as _shutil
        (moved_state / 'backups').mkdir()
        moved_backup = moved_state / 'backups' / backup_dir.name
        _shutil.move(str(backup_dir), moved_backup)
        agents.write_text('changed after migration\n')
        restored = run(self.home, 'rollback', str(moved_backup), state_home=moved_state)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertEqual(agents.read_text(encoding="utf-8"), 'original user instructions\n')

    def test_backup_tracks_absent_managed_path_and_rollback_removes_it(self):
        f = self.codex / 'AGENTS.md'
        r = run(self.home, 'backup')
        self.assertEqual(r.returncode, 0, r.stderr)
        f.write_text('created after backup')
        r = run(self.home, 'rollback')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(f.exists())

    def test_rollback_honors_selected_backup_and_rejects_external_manifest(self):
        f=self.codex/'AGENTS.md';f.write_text('first state\n')
        first=Path(run(self.home,'backup').stdout.strip())
        f.write_text('second state\n')
        run(self.home,'backup')
        f.write_text('current state\n')
        preview=run(self.home,'rollback',str(first),'--dry-run')
        self.assertEqual(preview.returncode,0,preview.stderr)
        preview_manifest=json.loads(preview.stdout)
        first_manifest=json.loads((first/'manifest.json').read_text(encoding="utf-8"))
        self.assertEqual(preview_manifest['items'][0]['backup'],first_manifest['items'][0]['backup'])
        self.assertEqual(f.read_text(encoding="utf-8"),'current state\n')
        restored=run(self.home,'rollback',str(first))
        self.assertEqual(restored.returncode,0,restored.stderr)
        self.assertEqual(f.read_text(encoding="utf-8"),'first state\n')
        external=self.home/'external-backup';external.mkdir()
        (external/'manifest.json').write_text(json.dumps({'items':[{'original':str(f),'existed':True,'kind':'file','backup':str(f)}]}))
        refused=run(self.home,'rollback',str(external))
        self.assertEqual(refused.returncode,2)
        self.assertIn('inside',refused.stderr)

    def test_report_does_not_mutate_acceptance_status(self):
        self.root.mkdir(parents=True, exist_ok=True)
        reg = self.root / 'installation/registry.json'; reg.parent.mkdir(parents=True, exist_ok=True)
        initial = {'version':'1.0','checkpoint':{'state':'TEST_PHASE','updated_at':'2026-12-07T12:00:00+00:00','resume':'continue tests'},'requirements':[{'id':'AEC-R0001','original_reference':'§ test','description':'test','dependencies':[],'implementation_location':'test','expected_result':'test result','verification_procedure':'test procedure','status':'BLOCKED','evidence':'','blocker':'sandbox','exit_code':None}]}
        reg.write_text(json.dumps(initial))
        r = run(self.home, 'report')
        self.assertEqual(r.returncode, 0, r.stderr)
        after = json.loads(reg.read_text(encoding="utf-8"))
        self.assertEqual(after, initial)
        final_status=(self.root/'reports/FINAL_STATUS.md').read_text(encoding="utf-8")
        self.assertIn('Last recorded checkpoint: TEST_PHASE (updated 2026-12-07T12:00:00+00:00); details: installation/registry.json',final_status)
        self.assertNotIn('resume: continue tests',final_status)
        self.assertNotIn("{'state': 'TEST_PHASE'",final_status)

    def test_skill_manifests_and_enterprise_markdown_heading_quality(self):
        skills = Path(__file__).resolve().parents[1] / 'skills'
        for p in skills.glob('*/SKILL.md'):
            text = p.read_text(encoding="utf-8")
            self.assertTrue(text.startswith('---\nname: '), p)
            self.assertIn('\ndescription: ', text, p)
            if p.parent.name.startswith('aec-'):
                for heading in ('Activation conditions','Required inputs','Scope','Procedure','Expected outputs','Quality criteria and verification','Failure handling','Context loading restrictions'):
                    self.assertIn(f'## {heading}', text, p)
            else:
                self.assertRegex(text, r'(?m)^# .+', str(p))
        for p in (Path(__file__).resolve().parents[1]/'templates/enterprise').rglob('*.md'):
            text = p.read_text(encoding="utf-8")
            self.assertRegex(text, r'(?m)^# .+', str(p))

    def make_skill_source(self, name, description='Reusable workflow for focused engineering tasks.', body='Do the work carefully.'):
        source=self.home/('source-'+name+'-'+str(len(list(self.home.glob('source-'+name+'-*'))))); source.mkdir()
        (source/'SKILL.md').write_text(f'---\nname: {name}\ndescription: {description}\n---\n\n# Workflow\n\n{body}\n')
        (source/'references').mkdir(); (source/'references/notes.md').write_text('supporting content\n')
        return source

    def test_global_skill_add_integrates_clients_and_lists_managed_skill(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('aec-mobile-review')
        preview=run(self.home,'skill','add','aec-mobile-review',str(source),'--dry-run')
        self.assertEqual(preview.returncode,0,preview.stderr)
        self.assertFalse((self.external_skills/'aec-mobile-review').exists())
        added=run(self.home,'skill','add','aec-mobile-review',str(source))
        self.assertEqual(added.returncode,0,added.stderr)
        self.assertTrue((self.codex/'skills/aec-mobile-review').is_symlink())
        self.assertTrue((self.agents_skills/'aec-mobile-review').is_symlink())
        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(x for x in listing['skills'] if x['name']=='aec-mobile-review')
        self.assertEqual(row['management_scope'],'aec_managed_external')
        self.assertNotIn('owner',row)
        self.assertTrue(row['managed_lifecycle'])
        self.assertEqual(row['rights_handling'],'authorship_unresolved')
        self.assertEqual(row['agents_link'],'linked')
        self.assertFalse((self.root/'skills/aec-mobile-review').exists())
        self.assertEqual((self.agents_skills/'aec-mobile-review').resolve(),
                         (self.external_skills/'aec-mobile-review').resolve())
        self.assertEqual((self.external_skills/'aec-mobile-review/references/notes.md').read_text(encoding="utf-8"),'supporting content\n')
        routed=json.loads(run(self.home,'skill','route','--project',str(self.root),
                              '--task','Use aec-mobile-review for a mobile interface review.').stdout)
        recommendation=next(item for item in routed['recommendations'] if item['name']=='aec-mobile-review')
        self.assertEqual(recommendation['component_scope'],'aec_managed_external')
        self.assertEqual(Path(recommendation['path']).resolve().parent,
                         (self.external_skills/'aec-mobile-review').resolve())
        catalog=(self.root/'reports/SKILLS_CATALOG.md').read_text(encoding="utf-8")
        self.assertIn('aec-mobile-review',catalog)
        self.assertIn('| Rights handling |',catalog)
        self.assertIn('| authorship unresolved |',catalog)

    def test_global_skill_lifecycle_integrates_claude_native_path_override(self):
        claude_home=self.home/'Claude Config With Spaces'
        source=self.make_skill_source('aec-claude-review')
        added=run(self.home,'skill','add','aec-claude-review',str(source),
                  claude_config_dir=claude_home)
        self.assertEqual(added.returncode,0,added.stderr)
        self.assertEqual((claude_home/'skills/aec-claude-review').resolve(),
                         (self.external_skills/'aec-claude-review').resolve())
        payload=json.loads(added.stdout)
        self.assertIn('.claude/skills',payload['integrated_clients'])
        listing=json.loads(run(self.home,'skill','list',claude_config_dir=claude_home).stdout)
        row=next(item for item in listing['skills'] if item['name']=='aec-claude-review')
        self.assertEqual(row['claude_link'],'linked')
        self.assertEqual(row['activation'],'not_checked')
        updated_source=self.make_skill_source('aec-claude-review',body='Updated Claude workflow.')
        updated=run(self.home,'skill','update','aec-claude-review',str(updated_source),
                    claude_config_dir=claude_home)
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertEqual((claude_home/'skills/aec-claude-review/SKILL.md').read_text(encoding="utf-8"),
                         (self.external_skills/'aec-claude-review/SKILL.md').read_text(encoding="utf-8"))
        removed=run(self.home,'skill','remove','aec-claude-review',claude_config_dir=claude_home)
        self.assertEqual(removed.returncode,0,removed.stderr)
        self.assertFalse((claude_home/'skills/aec-claude-review').exists())

    def test_global_skill_add_preserves_unmanaged_claude_skill_conflict(self):
        claude_home=self.home/'custom-claude-config'
        existing=claude_home/'skills/aec-conflict-review'
        existing.mkdir(parents=True)
        (existing/'SKILL.md').write_text('User-managed skill stays untouched.\n')
        source=self.make_skill_source('aec-conflict-review')
        added=run(self.home,'skill','add','aec-conflict-review',str(source),
                  claude_config_dir=claude_home)
        self.assertEqual(added.returncode,2)
        self.assertIn('global skill path belongs to another skill',added.stderr)
        self.assertEqual((existing/'SKILL.md').read_text(encoding="utf-8"),'User-managed skill stays untouched.\n')
        self.assertFalse((self.external_skills/'aec-conflict-review').exists())

    def test_claude_only_skill_is_visible_with_unverified_client_activation(self):
        claude_home=self.home/'custom-claude-config'
        external=claude_home/'skills/claude-only-review'
        external.mkdir(parents=True)
        (external/'SKILL.md').write_text(
            '---\nname: claude-only-review\ndescription: A personal Claude Code skill.\n---\n\nReview safely.\n')
        listing=json.loads(run(self.home,'skill','list',claude_config_dir=claude_home).stdout)
        row=next(item for item in listing['skills'] if item['name']=='claude-only-review')
        self.assertEqual(row['management_scope'],'client_external')
        self.assertIn(str(external.resolve()),row['source'])
        self.assertEqual(row['claude_link'],'present')
        self.assertEqual(row['activation'],'not_checked')

    def test_disable_skill_only_suppresses_aec_recommendations_and_enable_restores_them(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        disabled=run(self.home,'skill','disable','aec-implementation')
        self.assertEqual(disabled.returncode,0,disabled.stderr)
        disabled_payload=json.loads(disabled.stdout)
        self.assertEqual(disabled_payload['status'],'DISABLED')
        self.assertEqual(disabled_payload['native_client_activation'],'client controlled and unchanged')
        route=json.loads(run(self.home,'skill','route','--project',str(self.home),
                             '--task','Implement a feature.').stdout)
        self.assertNotIn('aec-implementation',[item['name'] for item in route['recommendations']])
        explicit=json.loads(run(self.home,'skill','route','--project',str(self.home),
                                 '--task','Use aec-implementation.').stdout)
        self.assertEqual(explicit['status'],'ASK_CLIENT')
        self.assertIn('aec-implementation',explicit['disabled_requested_skills'])
        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(item for item in listing['skills'] if item['name']=='aec-implementation')
        self.assertEqual(row['aec_routing_status'],'DISABLED')
        self.assertEqual(row['activation'],'not_checked')
        checked=json.loads(run(self.home,'skill','check').stdout)
        self.assertIn('client-controlled',checked['routing_control'])
        self.assertIn('not performed',checked['activation_checks'])
        enabled=run(self.home,'skill','enable','aec-implementation')
        self.assertEqual(enabled.returncode,0,enabled.stderr)
        restored=json.loads(run(self.home,'skill','route','--project',str(self.home),
                                 '--task','Implement a feature.').stdout)
        self.assertIn('aec-implementation',[item['name'] for item in restored['recommendations']])

    def test_setup_installs_builtin_skills_into_claude_native_path(self):
        result=run(self.home,'setup')
        self.assertEqual(result.returncode,0,result.stderr)
        payload=json.loads(result.stdout)
        claude_skills=self.home/'.claude/skills'
        link=claude_skills/'aec-implementation'
        self.assertEqual(link.resolve(), (self.root/'skills/aec-implementation').resolve())
        self.assertEqual(payload['claude_skill_links'],payload['skill_count'])
        status=json.loads(run(self.home,'skill','check').stdout)
        row=next(item for item in status['skills'] if item['name']=='aec-implementation')
        self.assertEqual(row['claude_link'],'linked')

    def test_skill_inventory_separates_authorship_from_upstream_license_evidence(self):
        self.make_installed_external_skill()
        listing=json.loads(run(self.home,'skill','list').stdout)
        rows={row['name']:row for row in listing['skills']}
        project_created={name for name,row in rows.items()
                         if row['rights_handling']=='project_created_rights_pending'}
        self.assertEqual(project_created,set())
        for name in {'aec-career-profile','aec-context-efficiency'}:
            self.assertEqual(rows[name]['rights_scope'],'generated_output')
            self.assertEqual(rows[name]['creation_origin'],'assistant_generated')
            self.assertEqual(rows[name]['rights_handling'],'generated_output_no_license_grant')
        self.assertEqual(rows['aec-architecture']['rights_handling'],'generated_output_no_license_grant')
        self.assertEqual(rows['aec-architecture']['distribution_scope'],'aec_local_only')
        self.assertEqual(rows['aec-desktop-bridge']['rights_handling'],'generated_output_no_license_grant')
        self.assertEqual(rows['aec-desktop-bridge']['distribution_scope'],'aec_local_only')
        self.assertEqual(rows['brainstorming']['rights_handling'],'license_file_source_unverified')
        self.assertTrue((self.external_skills/'brainstorming/LICENSE').is_file())
        self.assertFalse((self.root/'skills/brainstorming').exists())

        external=self.codex/'skills'/'graphify'
        external.mkdir(parents=True)
        (external/'SKILL.md').write_text('---\nname: graphify\ndescription: Test skill.\n---\n')
        listing=json.loads(run(self.home,'skill','list').stdout)
        graphify=next(row for row in listing['skills'] if row['name']=='graphify')
        self.assertEqual(graphify['rights_handling'],'upstream_license_unresolved')

    def test_assistant_generated_skill_cannot_be_reclassified_without_rights_evidence(self):
        manifest_path=self.root/'manifest.json'
        manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
        component=next(row for row in manifest['components']
                       if row.get('name')=='aec-context-efficiency' and row.get('type')=='skill')
        component['rights_scope']='aec_authored'
        manifest_path.write_text(json.dumps(manifest,indent=2)+'\n')

        listing=run(self.home,'skill','list')

        self.assertEqual(listing.returncode,2)
        self.assertIn('assistant-generated skill aec-context-efficiency must declare generated_output rights_scope',
                      listing.stderr)

    def test_skill_inventory_reports_assistant_generated_output_without_claiming_an_owner(self):
        generated_names = {
            'aec-architecture', 'aec-desktop-bridge', 'aec-engineering-governance',
            'aec-image-generation', 'aec-implementation', 'aec-product-requirements',
            'aec-project-discovery', 'aec-quality-assurance', 'aec-release-readiness',
            'aec-security-performance', 'aec-uiux-browser', 'aec-career-profile',
            'aec-context-efficiency',
        }
        listing = json.loads(run(self.home, 'skill', 'list').stdout)
        rows = {row['name']: row for row in listing['skills']}

        for name in generated_names:
            with self.subTest(skill=name):
                self.assertEqual(rows[name]['creation_origin'], 'assistant_generated')
                self.assertEqual(rows[name]['rights_scope'], 'generated_output')
                self.assertEqual(rows[name]['rights_handling'], 'generated_output_no_license_grant')

    def test_skill_inventory_requires_pinned_source_and_hash_matched_license_for_retained_status(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('licensed-managed')
        (source/'LICENSE').write_text('MIT text from a pinned upstream component.\n')
        self.assertEqual(run(self.home,'skill','add','licensed-managed',str(source)).returncode,0)
        registry=self.root/'installation/skills.json'
        state=json.loads(registry.read_text(encoding="utf-8"))
        entry=state['managed']['licensed-managed']
        revision='a'*40
        entry.update({'source':f'https://github.com/example/skills/tree/{revision}/skills/licensed-managed',
                      'source_revision':revision,'license':'MIT'})
        registry.write_text(json.dumps(state,indent=2)+'\n')

        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(x for x in listing['skills'] if x['name']=='licensed-managed')
        self.assertEqual(row['rights_handling'],'upstream_license_retained')
        self.assertEqual(row['license'],'MIT')
        self.assertEqual(row['source_revision'],revision)

        (self.external_skills/'licensed-managed/LICENSE').write_text('Changed local license text.\n')
        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(x for x in listing['skills'] if x['name']=='licensed-managed')
        self.assertEqual(row['rights_handling'],'license_file_source_unverified')

        license_file=self.external_skills/'licensed-managed/LICENSE'
        original_license=self.root/'external-original-license.txt'
        original_license.write_text('MIT text from a pinned upstream component.\n')
        license_file.unlink()
        try:
            license_file.symlink_to(original_license)
        except OSError as exc:
            self.skipTest('symlink creation is unavailable on this platform: '+str(exc))
        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(x for x in listing['skills'] if x['name']=='licensed-managed')
        self.assertEqual(row['rights_handling'],'license_file_source_unverified')

    def test_skill_inventory_rejects_mutable_source_revision_for_retained_status(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('licensed-managed')
        (source/'LICENSE').write_text('MIT text from a pinned upstream component.\n')
        self.assertEqual(run(self.home,'skill','add','licensed-managed',str(source)).returncode,0)
        registry=self.root/'installation/skills.json'
        state=json.loads(registry.read_text(encoding="utf-8"))
        entry=state['managed']['licensed-managed']
        entry.update({'source':'https://github.com/example/skills/tree/main/skills/licensed-managed',
                      'source_revision':'main','license':'MIT'})
        registry.write_text(json.dumps(state,indent=2)+'\n')

        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(x for x in listing['skills'] if x['name']=='licensed-managed')
        self.assertEqual(row['rights_handling'],'license_file_source_unverified')
        self.assertEqual(row['license'],'MIT')
        self.assertEqual(row['source_revision'],'main')

        (self.external_skills/'licensed-managed/LICENSE').write_text('Changed local license text.\n')
        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(x for x in listing['skills'] if x['name']=='licensed-managed')
        self.assertEqual(row['rights_handling'],'license_file_source_unverified')

    def test_skill_inventory_rejects_source_url_and_revision_mismatch(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('licensed-managed')
        (source/'LICENSE').write_text('MIT text from a pinned upstream component.\n')
        self.assertEqual(run(self.home,'skill','add','licensed-managed',str(source)).returncode,0)
        registry=self.root/'installation/skills.json'
        state=json.loads(registry.read_text(encoding="utf-8"))
        entry=state['managed']['licensed-managed']
        url_revision='a'*40
        recorded_revision='b'*40
        entry.update({'source':f'https://github.com/example/skills/tree/{url_revision}/skills/licensed-managed',
                      'source_revision':recorded_revision,'license':'MIT'})
        registry.write_text(json.dumps(state,indent=2)+'\n')

        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(x for x in listing['skills'] if x['name']=='licensed-managed')
        self.assertEqual(row['rights_handling'],'license_file_source_unverified')
        self.assertEqual(row['source_revision'],recorded_revision)

    def test_manifest_pins_local_external_sources_without_packaging_them(self):
        manifest=json.loads((self.root/'manifest.json').read_text(encoding="utf-8"))
        external=[row for row in manifest['components']
                  if row.get('distribution_scope')=='local_external']
        self.assertEqual(len(external),19)
        for row in external:
            with self.subTest(skill=row['name']):
                revision=row.get('source_revision','')
                self.assertRegex(revision,r'^[0-9a-f]{40}$')
                self.assertIn(f'/tree/{revision}/',row.get('source',''))
                self.assertEqual(row.get('rights_scope'),'third_party')
                self.assertEqual(row.get('rights_review_status'),'upstream_license_retained')
                self.assertTrue(row.get('rights_holder'))
                self.assertTrue(row.get('license'))
                self.assertNotIn('files',row)

    def test_global_skill_update_detects_local_edits_and_force_updates(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        first=self.make_skill_source('review-flow')
        self.assertEqual(run(self.home,'skill','add','review-flow',str(first)).returncode,0)
        installed=self.external_skills/'review-flow/SKILL.md'
        installed.write_text(installed.read_text(encoding="utf-8")+'\nlocal edit\n')
        newer=self.make_skill_source('review-flow',body='Updated approved workflow.')
        blocked=run(self.home,'skill','update','review-flow',str(newer))
        self.assertEqual(blocked.returncode,2)
        self.assertIn('local edits',blocked.stderr)
        updated=run(self.home,'skill','update','review-flow',str(newer),'--force')
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertIn('Updated approved workflow.',installed.read_text(encoding="utf-8"))
        self.assertTrue((self.agents_skills/'review-flow').is_symlink())
        manifests=list((self.external_skills.parent/'backups').glob('*/manifest.json'))
        self.assertTrue(any(json.loads(p.read_text(encoding="utf-8")).get('label')=='skill-update' for p in manifests))

    def test_global_skill_update_reuses_saved_local_source(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('saved-source')
        self.assertEqual(run(self.home,'skill','add','saved-source',str(source)).returncode,0)
        (source/'SKILL.md').write_text((source/'SKILL.md').read_text(encoding="utf-8").replace('Do the work carefully.','Updated from saved source.'))
        updated=run(self.home,'skill','update','saved-source')
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertIn('Updated from saved source.',(self.external_skills/'saved-source/SKILL.md').read_text(encoding="utf-8"))

    def test_global_skill_update_preserves_registered_metadata(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('metadata-skill')
        self.assertEqual(run(self.home,'skill','add','metadata-skill',str(source)).returncode,0)
        registry=self.root/'installation/skills.json'
        state=json.loads(registry.read_text(encoding="utf-8"))
        state['managed']['metadata-skill'].update({'license':'MIT','local_adaptation':'keep this note',
            'local_patches':[{'file':'SKILL.md','kind':'example'}]})
        registry.write_text(json.dumps(state))
        updated=run(self.home,'skill','update','metadata-skill')
        self.assertEqual(updated.returncode,0,updated.stderr)
        saved=json.loads(registry.read_text(encoding="utf-8"))['managed']['metadata-skill']
        self.assertEqual(saved['license'],'MIT')
        self.assertEqual(saved['local_adaptation'],'keep this note')
        self.assertEqual(saved['local_patches'],[{'file':'SKILL.md','kind':'example'}])

    def test_global_skill_update_preserves_recorded_license_when_source_omits_it(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('licensed-skill')
        (source/'LICENSE').write_text('Example license text\n')
        self.assertEqual(run(self.home,'skill','add','licensed-skill',str(source)).returncode,0)
        registry=self.root/'installation/skills.json'
        state=json.loads(registry.read_text(encoding="utf-8"))
        state['managed']['licensed-skill']['license']='MIT'
        registry.write_text(json.dumps(state))
        (source/'LICENSE').unlink()
        updated=run(self.home,'skill','update','licensed-skill')
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertEqual((self.external_skills/'licensed-skill/LICENSE').read_text(encoding="utf-8"),'Example license text\n')

    def test_global_skill_update_all_reuses_saved_sources_without_a_bundle_argument(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        for name in ('saved-one','saved-two'):
            source=self.make_skill_source(name)
            self.assertEqual(run(self.home,'skill','add',name,str(source)).returncode,0)
            (source/'SKILL.md').write_text((source/'SKILL.md').read_text(encoding="utf-8").replace('Do the work carefully.','Updated all from saved source.'))
        preview=run(self.home,'skill','update-all','--dry-run')
        self.assertEqual(preview.returncode,0,preview.stderr)
        result=json.loads(preview.stdout)
        self.assertEqual(result['count'],2)
        updated=run(self.home,'skill','update-all')
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertEqual(json.loads(updated.stdout)['status'],'UPDATED_ALL')
        self.assertIn('saved-one',(self.root/'reports/SKILLS_CATALOG.md').read_text(encoding="utf-8"))
        for name in ('saved-one','saved-two'):
            self.assertIn('Updated all from saved source.',(self.external_skills/name/'SKILL.md').read_text(encoding="utf-8"))

    def test_skill_update_all_reports_every_local_edit_before_writing(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        for name in ('dirty-one','dirty-two'):
            source=self.make_skill_source(name)
            self.assertEqual(run(self.home,'skill','add',name,str(source)).returncode,0)
            installed=self.external_skills/name/'SKILL.md'
            installed.write_text(installed.read_text(encoding="utf-8")+'\nlocal edit\n')
        dry_run=run(self.home,'skill','update-all','--dry-run')
        self.assertEqual(dry_run.returncode,2)
        self.assertIn('update-all preflight failed; no files changed',dry_run.stderr)
        self.assertIn('dirty-one',dry_run.stderr)
        self.assertIn('dirty-two',dry_run.stderr)
        for name in ('dirty-one','dirty-two'):
            self.assertIn('local edit',(self.external_skills/name/'SKILL.md').read_text(encoding="utf-8"))

    def test_global_skill_update_all_rolls_back_after_late_registry_write_failure(self):
        import importlib
        from unittest.mock import patch
        self.assertEqual(run(self.home,'setup').returncode,0)
        sources={}
        for name in ('rollback-one','rollback-two'):
            initial=self.make_skill_source(name,body='Original installed workflow.')
            self.assertEqual(run(self.home,'skill','add',name,str(initial)).returncode,0)
            sources[name]=self.make_skill_source(name,body='Replacement workflow.')
        registry=self.root/'installation/skills.json'
        original_registry=registry.read_bytes()
        original_files={name:(self.external_skills/name/'SKILL.md').read_bytes() for name in sources}
        original_links={path:os.readlink(path) for name in sources
                        for path in (self.agents_skills/name,self.codex/'skills'/name)}
        sys.path.insert(0,str(self.root/'scripts'))
        manager=importlib.import_module('skill_manager')
        real_atomic_json=manager._atomic_json
        writes=0

        def fail_second_registry_write(path,data):
            nonlocal writes
            writes+=1
            if writes==2:
                raise OSError('injected late registry write failure')
            return real_atomic_json(path,data)

        with patch('skill_manager._atomic_json',side_effect=fail_second_registry_write):
            result=manager.manage_registered_all(
                self.root,self.home,sources,{name:str(source) for name,source in sources.items()})

        self.assertEqual(result['status'],'ROLLED_BACK',result)
        self.assertEqual(result['failed_skill'],'rollback-two')
        self.assertEqual(registry.read_bytes(),original_registry)
        for name in sources:
            self.assertEqual((self.external_skills/name/'SKILL.md').read_bytes(),original_files[name])
            for path in (self.agents_skills/name,self.codex/'skills'/name):
                self.assertTrue(path.is_symlink())
                self.assertEqual(os.readlink(path),original_links[path])

    def test_bundle_skill_update_all_rolls_back_after_late_registry_write_failure(self):
        import importlib
        from unittest.mock import patch
        self.assertEqual(run(self.home,'setup').returncode,0)
        bundle=self.home/'bundle'; bundle.mkdir()
        names=('bundle-rollback-one','bundle-rollback-two')
        for name in names:
            initial=self.make_skill_source(name,body='Original installed workflow.')
            self.assertEqual(run(self.home,'skill','add',name,str(initial)).returncode,0)
            replacement=self.make_skill_source(name,body='Replacement workflow.')
            shutil.copytree(replacement,bundle/name)
        registry=self.root/'installation/skills.json'
        original_registry=registry.read_bytes()
        original_files={name:(self.external_skills/name/'SKILL.md').read_bytes() for name in names}
        sys.path.insert(0,str(self.root/'scripts'))
        manager=importlib.import_module('skill_manager')
        real_atomic_json=manager._atomic_json
        writes=0

        def fail_second_registry_write(path,data):
            nonlocal writes
            writes+=1
            if writes==2:
                raise OSError('injected late registry write failure')
            return real_atomic_json(path,data)

        with patch('skill_manager._atomic_json',side_effect=fail_second_registry_write):
            result=manager.manage_all(self.root,self.home,'update-all',bundle)

        self.assertEqual(result['status'],'ROLLED_BACK',result)
        self.assertEqual(result['failed_skill'],names[1])
        self.assertEqual(registry.read_bytes(),original_registry)
        for name in names:
            self.assertEqual((self.external_skills/name/'SKILL.md').read_bytes(),original_files[name])
        self.assertFalse(list((self.external_skills.parent/'skill-batch-transactions').glob('.aec-skill-batch-*')))

    def test_skill_update_all_preserves_recovery_snapshot_when_rollback_fails(self):
        import importlib
        from unittest.mock import patch
        self.assertEqual(run(self.home,'setup').returncode,0)
        sources={}
        for name in ('recovery-one','recovery-two'):
            initial=self.make_skill_source(name,body='Original installed workflow.')
            self.assertEqual(run(self.home,'skill','add',name,str(initial)).returncode,0)
            sources[name]=self.make_skill_source(name,body='Replacement workflow.')
        original=(self.external_skills/'recovery-two/SKILL.md').read_bytes()
        sys.path.insert(0,str(self.root/'scripts'))
        manager=importlib.import_module('skill_manager')
        real_atomic_json=manager._atomic_json
        real_replace=os.replace
        writes=0

        def fail_second_registry_write(path,data):
            nonlocal writes
            writes+=1
            if writes==2:
                raise OSError('injected late registry write failure')
            return real_atomic_json(path,data)

        def fail_second_snapshot_restore(source,destination):
            if Path(source).name=='recovery-two' and Path(source).parent.name.startswith('.aec-skill-batch-'):
                raise OSError('injected rollback restore failure')
            return real_replace(source,destination)

        with patch('skill_manager._atomic_json',side_effect=fail_second_registry_write):
            with patch('skill_manager.os.replace',side_effect=fail_second_snapshot_restore):
                result=manager.manage_registered_all(
                    self.root,self.home,sources,{name:str(source) for name,source in sources.items()})

        self.assertEqual(result['status'],'PARTIAL',result)
        recovery=Path(result['recovery_snapshot'])
        self.assertTrue((recovery/'.registry.json').is_file())
        self.assertEqual((recovery/'recovery-two/SKILL.md').read_bytes(),original)
        self.assertEqual((self.external_skills/'recovery-two/SKILL.md').read_bytes(),original)

    def test_cli_returns_failure_for_rolled_back_update_all(self):
        import importlib.machinery, importlib.util
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        self.assertEqual(run(self.home,'setup').returncode,0)
        sources={}
        for name in ('cli-rollback-one','cli-rollback-two'):
            source=self.make_skill_source(name,body='Original installed workflow.')
            self.assertEqual(run(self.home,'skill','add',name,str(source)).returncode,0)
            sources[name]=source
        registry=self.root/'installation/skills.json'
        original_registry=registry.read_bytes()
        original_files={name:(self.external_skills/name/'SKILL.md').read_bytes() for name in sources}
        for source in sources.values():
            manifest=source/'SKILL.md'
            manifest.write_text(manifest.read_text(encoding="utf-8").replace('Original installed workflow.','Replacement workflow.'))
        sys.path.insert(0,str(self.root/'scripts'))
        manager=importlib.import_module('skill_manager')
        real_atomic_json=manager._atomic_json
        writes=0

        def fail_second_registry_write(path,data):
            nonlocal writes
            writes+=1
            if writes==2:
                raise OSError('injected late registry write failure')
            return real_atomic_json(path,data)

        loader=importlib.machinery.SourceFileLoader('aec_cli_test',str(AEC))
        spec=importlib.util.spec_from_loader(loader.name,loader)
        cli=importlib.util.module_from_spec(spec)
        output=StringIO()
        with patch.dict(os.environ,{'HOME':str(self.home),'AEC_HOME':str(self.root),'CODEX_HOME':str(self.codex)}):
            loader.exec_module(cli)
            with patch.object(sys,'argv',['aec','skill','update-all']):
                with patch('skill_manager._atomic_json',side_effect=fail_second_registry_write):
                    with redirect_stdout(output):
                        self.assertEqual(cli.main(),3)
        self.assertIn('ROLLED_BACK',output.getvalue())
        self.assertEqual(registry.read_bytes(),original_registry)
        for name in sources:
            self.assertEqual((self.external_skills/name/'SKILL.md').read_bytes(),original_files[name])

    def test_global_skill_add_all_preflights_and_links_every_skill(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        bundle=self.home/'skill-bundle'; bundle.mkdir()
        for name in ('review-one','review-two'):
            source=self.make_skill_source(name)
            shutil.copytree(source,bundle/name)
        preview=run(self.home,'skill','add-all',str(bundle),'--dry-run')
        self.assertEqual(preview.returncode,0,preview.stderr)
        self.assertFalse((self.external_skills/'review-one').exists())
        added=run(self.home,'skill','add-all',str(bundle))
        self.assertEqual(added.returncode,0,added.stderr)
        result=json.loads(added.stdout)
        self.assertEqual(result['status'],'ADDED_ALL')
        for name in ('review-one','review-two'):
            self.assertTrue((self.external_skills/name/'SKILL.md').is_file())
            self.assertTrue((self.codex/'skills'/name).is_symlink())
            self.assertTrue((self.agents_skills/name).is_symlink())

    def test_global_skill_update_all_requires_complete_clean_bundle_before_writes(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        first={}
        for name in ('review-one','review-two'):
            source=self.make_skill_source(name)
            first[name]=source
            self.assertEqual(run(self.home,'skill','add',name,str(source)).returncode,0)
        bundle=self.home/'skill-bundle'; bundle.mkdir()
        for name in ('review-one','review-two'):
            source=self.make_skill_source(name,body='Updated approved workflow.')
            shutil.copytree(source,bundle/name)
        installed=self.external_skills/'review-two/SKILL.md'
        installed.write_text(installed.read_text(encoding="utf-8")+'\nlocal edit\n')
        blocked=run(self.home,'skill','update-all',str(bundle))
        self.assertEqual(blocked.returncode,2)
        self.assertIn('local edits',blocked.stderr)
        self.assertNotIn('Updated approved workflow.',(self.external_skills/'review-one/SKILL.md').read_text(encoding="utf-8"))
        installed.write_text(installed.read_text(encoding="utf-8").replace('\nlocal edit\n',''))
        missing=self.home/'incomplete-bundle'; missing.mkdir()
        shutil.copytree(bundle/'review-one',missing/'review-one')
        rejected=run(self.home,'skill','update-all',str(missing))
        self.assertEqual(rejected.returncode,2)
        self.assertIn('missing source',rejected.stderr)
        self.assertNotIn('Updated approved workflow.',(self.external_skills/'review-one/SKILL.md').read_text(encoding="utf-8"))
        updated=run(self.home,'skill','update-all',str(bundle))
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertEqual(json.loads(updated.stdout)['status'],'UPDATED_ALL')
        for name in ('review-one','review-two'):
            self.assertIn('Updated approved workflow.',(self.external_skills/name/'SKILL.md').read_text(encoding="utf-8"))
            self.assertTrue((self.agents_skills/name).is_symlink())

    def test_global_skill_remove_requires_confirmation_and_preserves_other_skills(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('temporary-review')
        self.assertEqual(run(self.home,'skill','add','temporary-review',str(source)).returncode,0)
        personal=self.home/'personal-skill'; personal.mkdir()
        personal_link=self.agents_skills/'personal-skill'; personal_link.symlink_to(personal,target_is_directory=True)
        preview=run(self.home,'skill','remove','temporary-review','--dry-run')
        self.assertEqual(preview.returncode,0,preview.stderr)
        self.assertTrue((self.external_skills/'temporary-review').exists())
        removed=run(self.home,'skill','remove','temporary-review')
        self.assertEqual(removed.returncode,0,removed.stderr)
        self.assertFalse((self.external_skills/'temporary-review').exists())
        self.assertFalse((self.agents_skills/'temporary-review').exists())
        self.assertTrue(personal_link.is_symlink())
        self.assertNotIn('temporary-review',(self.root/'reports/SKILLS_CATALOG.md').read_text(encoding="utf-8"))
        manifests=list((self.external_skills.parent/'backups').glob('*/manifest.json'))
        self.assertTrue(any(json.loads(p.read_text(encoding="utf-8")).get('label')=='skill-remove' for p in manifests))

    def test_global_skill_rejects_manifest_name_mismatch_and_built_in_delete(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('different-name')
        mismatch=run(self.home,'skill','add','requested-name',str(source))
        self.assertEqual(mismatch.returncode,2)
        self.assertIn('does not match',mismatch.stderr)
        builtin=run(self.home,'skill','remove','aec-implementation','--confirm')
        self.assertEqual(builtin.returncode,2)
        self.assertTrue((self.root/'skills/aec-implementation/SKILL.md').is_file())

    def test_global_skill_inventory_shows_external_skills_without_claiming_ownership(self):
        external=self.agents_skills/'graphify'; external.mkdir(parents=True)
        (external/'SKILL.md').write_text('---\nname: graphify\ndescription: Build and query a knowledge graph from a project corpus.\n---\n\n# Graphify\n')
        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(x for x in listing['skills'] if x['name']=='graphify')
        self.assertEqual(row['management_scope'],'client_external')
        self.assertNotIn('owner',row)
        self.assertFalse(row['managed_lifecycle'])
        self.assertEqual(row['rights_handling'],'upstream_license_unresolved')
        refused=run(self.home,'skill','remove','graphify','--confirm')
        self.assertEqual(refused.returncode,2)
        self.assertTrue((external/'SKILL.md').is_file())

    def test_global_skill_inventory_reports_verified_client_external_rights_evidence(self):
        external=self.agents_skills/'graphify'; external.mkdir(parents=True)
        skill_text='---\nname: graphify\ndescription: Build and query a knowledge graph from a project corpus.\n---\n\n# Graphify\n'
        (external/'SKILL.md').write_bytes(skill_text.encode("utf-8"))
        revision='a'*40
        source=f'https://github.com/Graphify-Labs/graphify/tree/{revision}/tools/skillgen/expected/graphify__skill-codex.md'
        evidence=self.root/'installation/client-external-rights/graphify'
        evidence.mkdir(parents=True)
        license_text='Apache license evidence\n'
        supplemental_license_text='Supplemental license evidence\n'
        notice_text='Upstream notice evidence\n'
        (evidence/'LICENSE').write_bytes(license_text.encode("utf-8"))
        (evidence/'LICENSE-MIT').write_bytes(supplemental_license_text.encode("utf-8"))
        (evidence/'NOTICE').write_bytes(notice_text.encode("utf-8"))
        registry=self.root/'installation/skills.json'
        registry.write_text(json.dumps({
            'schema_version':1,
            'managed':{},
            'client_external':{
                'graphify':{
                    'rights_scope':'third_party',
                    'license':'Apache-2.0',
                    'source':source,
                    'source_revision':revision,
                    'required_evidence_files':['LICENSE','LICENSE-MIT','NOTICE'],
                    'verified_files':{'SKILL.md':hashlib.sha256(skill_text.encode()).hexdigest()},
                    'evidence_files':{
                        'LICENSE':hashlib.sha256(license_text.encode()).hexdigest(),
                        'LICENSE-MIT':hashlib.sha256(supplemental_license_text.encode()).hexdigest(),
                        'NOTICE':hashlib.sha256(notice_text.encode()).hexdigest(),
                    },
                },
            },
        }))

        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(item for item in listing['skills'] if item['name']=='graphify')
        self.assertEqual(row['management_scope'],'client_external')
        self.assertEqual(row['rights_scope'],'third_party')
        self.assertEqual(row['rights_handling'],'upstream_license_retained')
        self.assertEqual(row['license'],'Apache-2.0')
        self.assertEqual(row['source_revision'],revision)

    def test_skill_inventory_reports_integrity_drift_and_check_fails_read_only(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('integrity-check')
        self.assertEqual(run(self.home,'skill','add','integrity-check',str(source)).returncode,0)
        skill=self.external_skills/'integrity-check'
        original=skill/'references/notes.md'
        original.unlink()
        (skill/'added.md').write_text('untracked local content\n')
        (skill/'SKILL.md').write_text((skill/'SKILL.md').read_text(encoding="utf-8")+'\nlocal edit\n')
        external=self.agents_skills/'handmade'; external.mkdir(parents=True)
        (external/'SKILL.md').write_text('---\nname: handmade\ndescription: External user skill for the inventory.\n---\n\nInstructions.\n')

        checked=run(self.home,'skill','check')
        self.assertEqual(checked.returncode,1,checked.stderr)
        report=json.loads(checked.stdout)
        self.assertEqual(report['summary']['format_passed'],report['count'])
        row=next(x for x in report['skills'] if x['name']=='integrity-check')
        self.assertEqual(row['integrity']['status'],'modified')
        self.assertEqual(row['integrity']['added_files'],['added.md'])
        self.assertEqual(row['integrity']['deleted_files'],['references/notes.md'])
        self.assertEqual(row['integrity']['modified_files'],['SKILL.md'])
        user_row=next(x for x in report['skills'] if x['name']=='handmade')
        self.assertEqual(user_row['integrity']['status'],'not_managed')
        self.assertTrue((skill/'added.md').is_file())

    def test_skill_update_guard_detects_added_symlink(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('symlink-check')
        self.assertEqual(run(self.home,'skill','add','symlink-check',str(source)).returncode,0)
        target=self.home/'outside'; target.write_text('outside content')
        (self.external_skills/'symlink-check/extra-link').symlink_to(target)
        newer=self.make_skill_source('symlink-check',body='Updated source.')
        refused=run(self.home,'skill','update','symlink-check',str(newer))
        self.assertEqual(refused.returncode,2)
        self.assertIn('local edits',refused.stderr)
        self.assertTrue((self.external_skills/'symlink-check/extra-link').is_symlink())

    def test_skill_lifecycle_refuses_symlinked_installed_root(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('root-symlink-check')
        self.assertEqual(run(self.home,'skill','add','root-symlink-check',str(source)).returncode,0)
        installed=self.external_skills/'root-symlink-check'
        outside=self.home/'outside-skill'
        os.replace(installed,outside)
        installed.symlink_to(outside,target_is_directory=True)

        checked=run(self.home,'skill','check')
        self.assertEqual(checked.returncode,1,checked.stderr)
        report=json.loads(checked.stdout)
        row=next(x for x in report['skills'] if x['name']=='root-symlink-check')
        self.assertEqual(row['integrity']['status'],'unsafe_symlink')
        self.assertFalse((outside/'SKILL.md').is_symlink())

        update_source=self.make_skill_source('root-symlink-check',body='Updated source.')
        update=run(self.home,'skill','update','root-symlink-check',str(update_source),'--force')
        self.assertEqual(update.returncode,2)
        self.assertIn('symlink',update.stderr.lower())

        refused=run(self.home,'skill','remove','root-symlink-check','--dry-run')
        self.assertEqual(refused.returncode,2)
        self.assertIn('symlink',refused.stderr.lower())
        forced_remove=run(self.home,'skill','remove','root-symlink-check','--confirm','--force')
        self.assertEqual(forced_remove.returncode,2)
        self.assertIn('symlink',forced_remove.stderr.lower())
        self.assertTrue((outside/'SKILL.md').is_file())

    def test_skill_lifecycle_refuses_symlinked_skills_parent(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('parent-symlink-check')
        self.assertEqual(run(self.home,'skill','add','parent-symlink-check',str(source)).returncode,0)
        skill_root=self.root/'skills'
        outside=self.home/'outside-skills'
        os.replace(skill_root,outside)
        skill_root.symlink_to(outside,target_is_directory=True)

        checked=run(self.home,'skill','check')
        self.assertEqual(checked.returncode,1,checked.stderr)
        report=json.loads(checked.stdout)
        row=next(x for x in report['skills'] if x['name']=='parent-symlink-check')
        self.assertEqual(row['integrity']['status'],'unsafe_symlink')

        add_source=self.make_skill_source('parent-symlink-add')
        add=run(self.home,'skill','add','parent-symlink-add',str(add_source))
        self.assertEqual(add.returncode,2)
        self.assertIn('symlink',add.stderr.lower())

        update_source=self.make_skill_source('parent-symlink-check',body='Updated source.')
        update=run(self.home,'skill','update','parent-symlink-check',str(update_source),'--force')
        self.assertEqual(update.returncode,2)
        self.assertIn('symlink',update.stderr.lower())
        update_all=run(self.home,'skill','update-all','--dry-run')
        self.assertEqual(update_all.returncode,2)
        self.assertIn('symlink',update_all.stderr.lower())
        remove=run(self.home,'skill','remove','parent-symlink-check','--confirm','--force')
        self.assertEqual(remove.returncode,2)
        self.assertIn('symlink',remove.stderr.lower())
        self.assertTrue((self.external_skills/'parent-symlink-check/SKILL.md').is_file())

    def test_skill_check_reports_missing_builtin_from_release_baseline(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        shutil.rmtree(self.root/'skills/aec-implementation')
        checked=run(self.home,'skill','check')
        self.assertEqual(checked.returncode,1,checked.stderr)
        report=json.loads(checked.stdout)
        row=next(x for x in report['skills'] if x['name']=='aec-implementation')
        self.assertEqual(row['integrity']['status'],'missing')
        self.assertEqual(row['qa']['status'],'format_failed')
        self.assertEqual(row['agents_link'],'missing')

    def test_skill_inventory_detects_conflicting_external_client_discoveries(self):
        for directory,body in ((self.agents_skills,'First installed copy.'),
                                (self.codex/'skills','Second installed copy.')):
            skill=directory/'duplicate-external'; skill.mkdir(parents=True)
            (skill/'SKILL.md').write_text('---\nname: duplicate-external\ndescription: External skill with conflicting copies.\n---\n\n'+body+'\n')
        checked=run(self.home,'skill','check')
        self.assertEqual(checked.returncode,1,checked.stderr)
        report=json.loads(checked.stdout)
        row=next(x for x in report['skills'] if x['name']=='duplicate-external')
        self.assertTrue(row['discovery_conflict'])
        self.assertIn('duplicate-external: client discovery paths point to different skill copies',report['issues'])

    def test_skill_inventory_flags_client_copy_that_conflicts_with_aec_source(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        client_copy=self.agents_skills/'aec-implementation'
        self.assertTrue(client_copy.is_symlink())
        client_copy.unlink()
        shutil.copytree(self.root/'skills/aec-implementation',client_copy)

        checked=run(self.home,'skill','check')

        self.assertEqual(checked.returncode,1,checked.stderr)
        report=json.loads(checked.stdout)
        row=next(x for x in report['skills'] if x['name']=='aec-implementation')
        self.assertTrue(row['discovery_conflict'])
        self.assertEqual(row['management_scope'],'aec_source_tree')
        self.assertEqual(row['rights_handling'],'generated_output_no_license_grant')
        self.assertTrue(any('AEC source and client discovery paths point to different skill copies' in issue
                            for issue in report['issues']))

    def test_skill_inventory_does_not_hide_missing_aec_skill_behind_client_copy(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        aec_copy=self.root/'skills/aec-implementation'
        client_copy=self.agents_skills/'aec-implementation'
        client_copy.unlink()
        shutil.copytree(aec_copy,client_copy)
        shutil.rmtree(aec_copy)

        checked=run(self.home,'skill','check')

        self.assertEqual(checked.returncode,1,checked.stderr)
        report=json.loads(checked.stdout)
        row=next(x for x in report['skills'] if x['name']=='aec-implementation')
        self.assertEqual(row['origin'],'aec_local_only')
        self.assertEqual(row['integrity']['status'],'missing')
        self.assertTrue(row['discovery_conflict'])
        self.assertEqual(row['management_scope'],'aec_source_tree')

    def test_skill_check_reports_healthy_baseline_after_setup(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        managed_path=self.root/'installation/managed-files.json'
        managed=json.loads(managed_path.read_text(encoding="utf-8"))
        self.assertTrue(all('\\' not in path for path in managed['files']))
        checked=run(self.home,'skill','check')
        self.assertEqual(checked.returncode,0,checked.stderr)
        report=json.loads(checked.stdout)
        self.assertEqual(report['status'],'HEALTHY')
        self.assertEqual(report['summary']['format_passed'],report['count'])
        self.assertEqual(report['summary']['integrity_drift'],0)
        self.assertEqual(report['rights_review']['status'],'NO_DISTRIBUTION_BLOCKERS')
        self.assertEqual(report['rights_review']['blocker_count'],0)
        self.assertTrue(any(row['name']=='aec-implementation'
                            and row['distribution_scope']=='aec_local_only'
                            and row['status']=='generated_output_no_license_grant'
                            for row in report['rights_review']['out_of_distribution_scope']))
        self.assertEqual(report['rights_review']['pending_count'], 0)

    def test_skill_check_does_not_fail_for_an_unconfigured_client_profile(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        shutil.rmtree(self.home/'.claude')

        checked=run(self.home,'skill','check')

        self.assertEqual(checked.returncode,0,checked.stderr)
        report=json.loads(checked.stdout)
        self.assertEqual(report['status'],'HEALTHY')
        row=next(item for item in report['skills'] if item['name']=='aec-implementation')
        self.assertEqual(row['agents_link'],'linked')
        self.assertEqual(row['codex_compat_link'],'linked')
        self.assertEqual(row['claude_link'],'not_configured')

    def test_skill_check_reports_external_rights_without_reclassifying_it_as_aec(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        external=self.codex/'skills'/'unresolved-external'
        external.mkdir(parents=True)
        (external/'SKILL.md').write_text(
            '---\nname: unresolved-external\ndescription: External skill with unresolved provenance.\n---\n\nExternal content.\n')

        checked=run(self.home,'skill','check')
        self.assertEqual(checked.returncode,0,checked.stderr)
        report=json.loads(checked.stdout)
        row=next(item for item in report['skills'] if item['name']=='unresolved-external')
        self.assertEqual(row['management_scope'],'client_external')
        self.assertEqual(row['rights_handling'],'authorship_unresolved')
        self.assertEqual(report['rights_review']['blocker_count'],0)
        self.assertIn({'name':'unresolved-external','management_scope':'client_external',
                       'distribution_scope':'','status':'authorship_unresolved'},
                      report['rights_review']['out_of_distribution_scope'])

    def test_skill_check_accepts_legacy_windows_separators_in_release_baseline(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        managed_path=self.root/'installation/managed-files.json'
        managed=json.loads(managed_path.read_text(encoding="utf-8"))
        managed['files']={path.replace('/','\\'):digest for path,digest in managed['files'].items()}
        managed_path.write_text(json.dumps(managed))
        checked=run(self.home,'skill','check')
        self.assertEqual(checked.returncode,0,checked.stderr)
        self.assertEqual(json.loads(checked.stdout)['status'],'HEALTHY')

    def test_skill_post_commit_cleanup_failure_is_reported_as_warning(self):
        import importlib
        from unittest.mock import patch
        sys.path.insert(0,str(self.root/'scripts'))
        manager=importlib.import_module('skill_manager')
        source=self.make_skill_source('cleanup-check')
        self.assertEqual(run(self.home,'skill','add','cleanup-check',str(source)).returncode,0)
        newer=self.make_skill_source('cleanup-check',body='Committed update.')
        real_rmtree=shutil.rmtree

        def fail_old_cleanup(path,*args,**kwargs):
            if Path(path).name.startswith('.aec-skill-old-'):
                raise PermissionError('injected old directory cleanup failure')
            return real_rmtree(path,*args,**kwargs)

        with patch('skill_manager.shutil.rmtree',side_effect=fail_old_cleanup):
            updated=manager.manage(self.root,self.home,'update','cleanup-check',newer,
                                   source_reference=str(newer))
        self.assertEqual(updated['status'],'UPDATED')
        self.assertIn('cleanup_warning',updated)
        self.assertIn('Committed update.',(self.external_skills/'cleanup-check/SKILL.md').read_text(encoding="utf-8"))
        self.assertTrue(any(p.name.startswith('.aec-skill-old-') for p in self.external_skills.iterdir()))

        def fail_retired_cleanup(path,*args,**kwargs):
            if Path(path).name.startswith('.aec-skill-remove-'):
                raise PermissionError('injected retired directory cleanup failure')
            return real_rmtree(path,*args,**kwargs)

        with patch('skill_manager.shutil.rmtree',side_effect=fail_retired_cleanup):
            removed=manager.manage(self.root,self.home,'remove','cleanup-check',
                                   confirm=True)
        self.assertEqual(removed['status'],'REMOVED')
        self.assertIn('cleanup_warning',removed)
        self.assertFalse((self.external_skills/'cleanup-check').exists())

    def test_global_skill_accepts_standard_folded_description_frontmatter(self):
        source=self.make_skill_source('folded-description')
        manifest=source/'SKILL.md'
        manifest.write_text(manifest.read_text(encoding="utf-8").replace(
            'description: Reusable workflow for focused engineering tasks.',
            'description: >\n  Reusable workflow for focused engineering tasks\n  with a folded YAML description.'))
        result=run(self.home,'skill','add','folded-description',str(source))
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue((self.agents_skills/'folded-description/SKILL.md').is_file())

    def test_global_skill_accepts_nonempty_markdown_body_without_heading(self):
        source=self.make_skill_source('body-without-heading')
        manifest=source/'SKILL.md'
        manifest.write_text(manifest.read_text(encoding="utf-8").replace('# Workflow\n\nDo the work carefully.','Do the work carefully.'))
        result=run(self.home,'skill','add','body-without-heading',str(source))
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue((self.agents_skills/'body-without-heading/SKILL.md').is_file())

    def test_global_skill_still_rejects_empty_markdown_body(self):
        source=self.make_skill_source('empty-body')
        manifest=source/'SKILL.md'
        manifest.write_text(manifest.read_text(encoding="utf-8").split('# Workflow',1)[0])
        result=run(self.home,'skill','add','empty-body',str(source))
        self.assertEqual(result.returncode,2)
        self.assertIn('nonempty Markdown body',result.stderr)
        self.assertFalse((self.root/'skills/empty-body').exists())
        self.assertFalse((self.external_skills/'empty-body').exists())

    def test_registration_is_idempotent(self):
        p = self.home / 'existing'; p.mkdir(); (p / 'package.json').write_text('{}')
        run(self.home, 'adopt', str(p), '--profile', 'minimal')
        run(self.home, 'adopt', str(p), '--profile', 'minimal')
        projects = json.loads((self.root / 'registry/projects.json').read_text(encoding="utf-8"))['projects']
        self.assertEqual(sum(x['path'] == str(p.resolve()) for x in projects), 1)

    def test_frontend_backend_utility_registered_and_legacy_classification(self):
        cases = [('frontend', {'package.json':'{"dependencies":{"react":"x"}}'}, 'EXISTING_UNFAMILIAR'),
                 ('backend', {'go.mod':'module example\n','Dockerfile':'FROM scratch\n'}, 'EXISTING_UNFAMILIAR'),
                 ('utility', {'tool.py':'print(1)\n'}, 'LIGHTWEIGHT'),
                 ('legacy', {'package.json':'{}','legacy/old.py':'pass\n'}, 'LEGACY')]
        for name, files, expected in cases:
            p=self.home/name; p.mkdir()
            for rel, body in files.items():
                dest=p/rel; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_text(body)
            result=json.loads(run(self.home,'scan',str(p)).stdout)
            self.assertEqual(result['classification'],expected,name)
            self.assertEqual(result['project_lifecycle'],'CONTINUING',name)
        p=self.home/'registered'; p.mkdir(); (p/'package.json').write_text('{}')
        self.assertEqual(run(self.home,'adopt',str(p),'--profile','minimal').returncode,0)
        result=json.loads(run(self.home,'scan',str(p)).stdout)
        self.assertEqual(result['classification'],'REGISTERED')
        self.assertEqual(result['project_lifecycle'],'CONTINUING')

    def test_python_backend_without_dependency_manifest_is_detected(self):
        p=self.home/'python-backend'; p.mkdir()
        (p/'app.py').write_text('def application(): return True\n')
        tests=p/'tests'; tests.mkdir(); (tests/'test_app.py').write_text('def test_placeholder(): assert True\n')
        result=json.loads(run(self.home,'scan',str(p)).stdout)
        self.assertEqual(result['classification'],'EXISTING_UNFAMILIAR')
        self.assertEqual(result['project_lifecycle'],'CONTINUING')
        self.assertEqual(result['stack'],['python'])

    def test_read_only_adoption_does_not_change_project_or_registry(self):
        p=self.home/'external'; p.mkdir(); (p/'package.json').write_text('{}')
        before={f.relative_to(p).as_posix():f.read_bytes() for f in p.rglob('*') if f.is_file()}
        result=run(self.home,'adopt',str(p),'--read-only')
        self.assertEqual(result.returncode,0,result.stderr)
        after={f.relative_to(p).as_posix():f.read_bytes() for f in p.rglob('*') if f.is_file()}
        self.assertEqual(before,after)
        self.assertFalse((self.root/'registry/projects.json').exists())

    def test_audit_detects_traceability_gaps_and_accepts_complete_fixture(self):
        import json
        decoder=json.JSONDecoder()
        def audit_json(result):
            _,end=decoder.raw_decode(result.stdout)
            return decoder.raw_decode(result.stdout[end:].lstrip())[0]
        for name in ('trace-good','trace-gaps'):
            p=self.home/name;(p/'docs').mkdir(parents=True)
            (p/'app.py').write_text('def run(): return True\n')
            for doc in ('PRD.md','SRS.md','ARCHITECTURE.md','TESTING_STRATEGY.md','HANDOFF.md'):
                (p/'docs'/doc).write_text('# '+doc+'\n')
            (p/'docs/TEST_PLAN.md').write_text('| ID | Test |\n|---|---|\n| TEST-001 | Basic behavior |\n')
        good=self.home/'trace-good';(good/'artifacts').mkdir();(good/'artifacts/evidence.txt').write_text('passed\n')
        header='| Objective | PRD | SRS | Architecture | Task | Source | Test | Acceptance | Evidence | Status |\n|---|---|---|---|---|---|---|---|---|---|\n'
        (good/'docs/REQUIREMENTS_TRACEABILITY.md').write_text(header+'| OBJ-1 | PRD-1 | FR-1 | ADR-1 | TASK-1 | app.py | TEST-001 | AC-1 | artifacts/evidence.txt | VERIFIED |\n')
        accepted=run(self.home,'audit',str(good))
        self.assertEqual(accepted.returncode,0,accepted.stdout+'\n'+accepted.stderr)
        self.assertTrue(audit_json(accepted)['accepted'])
        bad=self.home/'trace-gaps'
        (bad/'docs/REQUIREMENTS_TRACEABILITY.md').write_text(header+'| OBJ-1 | PRD-1 | FR-1 | ADR-1 | TASK-1 | missing.py | TEST-999 | - | artifacts/missing.txt | FAILED |\n|  |  |  |  | TASK-2 | app.py |  |  |  | PROPOSED |\n')
        rejected=run(self.home,'audit',str(bad))
        self.assertEqual(rejected.returncode,1,rejected.stdout+'\n'+rejected.stderr)
        report=audit_json(rejected);findings=report['traceability']['findings']
        for category in ('unimplemented_requirements','untested_requirements','orphan_tasks','missing_acceptance_criteria','failed_verification','unapproved_scope_changes','missing_evidence'):
            self.assertTrue(findings[category],category)
        self.assertFalse(report['accepted'])

    def test_doctor_detects_invalid_configuration(self):
        (self.root/'config.toml').parent.mkdir(parents=True,exist_ok=True)
        (self.root/'config.toml').write_text('invalid = [\n')
        result=run(self.home,'doctor')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('AEC config invalid',result.stdout)
        (self.root/'config.toml').write_text('valid = true\n')
        manifest=json.loads((self.root/'manifest.json').read_text(encoding="utf-8")); manifest['version']='0.0.0'
        (self.root/'manifest.json').write_text(json.dumps(manifest))
        result=run(self.home,'doctor')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('manifest version does not match',result.stdout)
        manifest['version']='1.0.0'; (self.root/'manifest.json').write_text(json.dumps(manifest))
        invalid=self.root/'installation/registry.json'; invalid.parent.mkdir(parents=True,exist_ok=True)
        invalid.write_text(json.dumps({'version':'1.0','checkpoint':'test','requirements':[{'id':'R-1','status':'BROKEN'}]}))
        result=run(self.home,'doctor')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Registry:',result.stdout)

    def test_local_update_conflict_force_backup_and_rollback(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        managed_path=self.root/'installation/managed-files.json'
        managed=json.loads(managed_path.read_text(encoding="utf-8"))
        managed['files']={path.replace('/','\\'):digest for path,digest in managed['files'].items()}
        managed_path.write_text(json.dumps(managed))
        src=self.home/'release'; src.mkdir()
        for name in ('core','skills','templates','adapters','integrations','schemas','scripts','defaults'):
            shutil.copytree(self.root/name,src/name)
        shutil.copy2(self.root/'README.md',src/'README.md')
        shutil.copy2(self.root/'VERSION',src/'VERSION')
        (src/'VERSION').write_text('1.1.0\n')
        manifest=json.loads((self.root/'manifest.json').read_text(encoding="utf-8")); manifest['version']='1.1.0'
        (src/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        self.mark_bundle_rights_verified_for_test(src)
        manifest=json.loads((src/'manifest.json').read_text(encoding="utf-8"))
        (src/'core/ENGINEERING_RULES.md').write_text((src/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8")+'\nUpdate fixture.\n')
        target=self.root/'core/ENGINEERING_RULES.md'; target.write_text(target.read_text(encoding="utf-8")+'\nLocal user edit.\n')
        before=target.read_text(encoding="utf-8")
        mismatched=json.loads((src/'manifest.json').read_text(encoding="utf-8")); mismatched['version']='9.9.9'
        (src/'manifest.json').write_text(json.dumps(mismatched))
        rejected=run(self.home,'update','--source',str(src))
        self.assertEqual(rejected.returncode,2)
        self.assertIn('manifest version must match VERSION',rejected.stderr)
        (src/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        r=run(self.home,'update','--source',str(src))
        self.assertEqual(r.returncode,3,r.stdout+'\n'+r.stderr); self.assertEqual(target.read_text(encoding="utf-8"),before)
        r=run(self.home,'update','--source',str(src),'--force','--dry-run')
        self.assertEqual(r.returncode,0); self.assertEqual(target.read_text(encoding="utf-8"),before)
        r=run(self.home,'update','--source',str(src),'--force')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn('Update fixture.',target.read_text(encoding="utf-8"))
        self.assertEqual((self.root/'VERSION').read_text(encoding="utf-8").strip(),'1.1.0')
        updated=json.loads(managed_path.read_text(encoding="utf-8"))
        self.assertTrue(all('\\' not in path for path in updated['files']))
        custom=self.root/'core/user-note.md'; custom.write_text('untracked but not deleted')
        # Rollback restores the previous managed state and leaves untracked files intact.
        r=run(self.home,'rollback')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"),before)
        self.assertEqual((self.root/'VERSION').read_text(encoding="utf-8").strip(),'1.0.0')
        self.assertEqual(custom.read_text(encoding="utf-8"),'untracked but not deleted')

    def _quality_fixture(self, module, root):
        import datetime, hashlib
        (root/'evidence').mkdir(parents=True,exist_ok=True)
        (root/'evidence/result.log').write_text('ALL_ASSERTIONS_PASSED\nexecution_metadata: {"command":"python3 -m unittest","exit_code":0,"expected":"behavior passes","actual":"ALL_ASSERTIONS_PASSED","timestamp":"2026-12-04T00:00:00Z"}\n')
        (root/'source.py').write_text('def behavior(): return True\n')
        evfiles=['evidence/result.log']; impl=['source.py']
        digest=lambda paths:{str((root/p).resolve()):hashlib.sha256((root/p).read_bytes()).hexdigest() for p in paths}
        criteria=[]
        for dim, rows in module.CRITERIA.items():
            for cid, maximum, method, expected, _, _ in rows:
                ev={'status':'PASSED','evidence_files':evfiles.copy(),'evidence_sha256':digest(evfiles),
                    'implementation_files':impl.copy(),'implementation_sha256':digest(impl),
                    'expected':expected,'actual':'ALL_ASSERTIONS_PASSED','exit_code':0,
                    'command':'python3 -m unittest','verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
                if method=='deterministic': ev['assertions']=[{'name':'result asserted','passed':True,'actual':'ALL_ASSERTIONS_PASSED','evidence_file':evfiles[0],'evidence_contains':'ALL_ASSERTIONS_PASSED'}]
                criteria.append({'id':cid,'dimension':dim,'method':method,'max_points':maximum,'earned_points':maximum,
                    'verification':ev,'justification':'Reviewed criterion behavior and source; observed contract matches expected outcome with adequate edge handling.',
                    'reviewer':'AEC current agent','review_mode':'self_review'})
        gates={g:False for g in module.GATES}
        mapped={}
        for rows in module.CRITERIA.values():
            for _,_,_,_,rid,cap in rows: mapped[rid]=cap
        registry={'requirements':[{'id':rid,'status':'VERIFIED','mandatory':True,'operational_capability_group':cap,'evidence':'verified fixture','verification_command':'python3 -m unittest','verification_timestamp':'2026-12-04T00:00:00Z','actual_result':'passed','exit_code':0} for rid,cap in mapped.items()]}
        return {'schema_version':2,'target':90,'gates':gates,'criteria':criteria},registry

    def test_quality_criterion_evidence_gates_and_staleness(self):
        import importlib.util
        qpath=self.root/'scripts/quality.py'
        spec=importlib.util.spec_from_file_location('aec_quality_test',qpath); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        data,registry=self._quality_fixture(module,self.root)
        result=module.calculate(data,registry=registry,evidence_root=self.root)
        self.assertEqual(result['score'],100); self.assertTrue(result['accepted'])
        self.assertEqual(module.calculate(data,registry=registry,evidence_root=self.root)['score'],result['score'])
        self.assertEqual(result['delivery_metrics']['verified_requirement_coverage'],100)
        self.assertEqual(sum(x['maximum'] for x in module.WEIGHTS and result['dimensions'].values()),100)
        # Content mutation in either evidence or implementation invalidates the scored criterion.
        (self.root/'source.py').write_text('def behavior(): return False\n')
        stale=module.calculate(data,registry=registry,evidence_root=self.root)
        self.assertIn('FC-01',stale['stale_criteria']); self.assertFalse(stale['accepted'])
        data,registry=self._quality_fixture(module,self.root)
        data['criteria'][0]['verification']['evidence_files']=['../outside.log']
        self.assertEqual(module.calculate(data,registry=registry,evidence_root=self.root)['score'],95)
        data,registry=self._quality_fixture(module,self.root)
        data['gates'].pop(module.GATES[0]); self.assertIn('invalid_gate_states',module.calculate(data,registry,self.root)['failed_gates'])
        data['gates']['unknown_mandatory_gate']=False; self.assertIn('invalid_gate_states',module.calculate(data,registry,self.root)['failed_gates'])
        data,registry=self._quality_fixture(module,self.root); data['target']=89
        with self.assertRaises(ValueError): module.calculate(data,registry,self.root)
        data,registry=self._quality_fixture(module,self.root); registry['requirements'][0]['status']='IMPLEMENTED'
        self.assertFalse(module.calculate(data,registry,self.root)['accepted'])
        data,registry=self._quality_fixture(module,self.root); registry['requirements'][0]['status']='FAILED'
        self.assertIn('broken_mandatory_functionality',module.calculate(data,registry,self.root)['failed_gates'])
        data,registry=self._quality_fixture(module,self.root)
        fc01=next(c for c in data['criteria'] if c['id']=='FC-01'); fc01['verification']['status']='FAILED'; fc01['verification']['exit_code']=1
        self.assertIn('broken_mandatory_functionality',module.calculate(data,registry,self.root)['failed_gates'])
        data,registry=self._quality_fixture(module,self.root); registry['requirements'][0]['status']='NOT_APPLICABLE'
        registry['requirements'][0]['not_applicable_reason']='n/a'
        self.assertTrue(module.validate_registry(registry))
        data,registry=self._quality_fixture(module,self.root)
        registry['requirements'][0]['operational_capability_group']='wrong group'
        self.assertTrue(any('capability mismatch' in x for x in module.validate_registry(registry)))
        data,registry=self._quality_fixture(module,self.root)
        row=registry['requirements'][0];row['status']='NOT_APPLICABLE';row['not_applicable_reason']='This fixture row is excluded because the explicitly scoped product has no such surface.';row['applicability_approved']=True
        result=module.calculate(data,registry,self.root)
        self.assertTrue(result['accepted']);self.assertNotIn(row['id'],result['incomplete_mandatory_requirements'])
        # A deterministic assertion must occur in the referenced evidence content.
        data,registry=self._quality_fixture(module,self.root)
        fc01=next(c for c in data['criteria'] if c['id']=='FC-01')
        fc01['verification']['assertions']=[{'name':'invented','passed':True,'actual':'not present','evidence_file':'evidence/result.log','evidence_contains':'NOT_PRESENT'}]
        fc=module.calculate(data,registry,self.root)['dimensions']['functional_correctness']['criteria'][0]
        self.assertEqual(fc['earned_points'],0)
        self.assertTrue(module.calculate(data,registry=None,evidence_root=self.root)['registry_errors'])
        data,registry=self._quality_fixture(module,self.root)
        data['criteria'][3]['verification']['exit_code']=1
        self.assertEqual(module.calculate(data,registry,self.root)['score'],95)
        data,registry=self._quality_fixture(module,self.root); data['security_findings']=[{'severity':'CRITICAL','status':'OPEN'}]
        self.assertIn('critical_security_findings',module.calculate(data,registry,self.root)['failed_gates'])
        data,registry=self._quality_fixture(module,self.root)
        before=module.calculate(data,registry,self.root)['score']
        first=data['criteria'][0]; first['verification']={'status':'NOT_APPLICABLE','applicability_rationale':'This criterion is excluded only for this isolated test fixture.'}
        after=module.calculate(data,registry,self.root)['score']
        self.assertEqual(before,100); self.assertEqual(after,95)
        report=module.render_report(module.calculate(data,registry,self.root),100)
        self.assertIn('previous score: 100',report.lower())
        data,registry=self._quality_fixture(module,self.root)
        (self.root/'evidence/new-proof.log').write_text('supplemental verified outcome\n')
        fc01=next(c for c in data['criteria'] if c['id']=='FC-01')
        fc01['verification']['evidence_files'].append('evidence/new-proof.log')
        queued=module.refresh_assessment(data,self.root)
        refreshed=module.calculate(queued,registry,self.root)
        self.assertEqual(queued['last_refresh']['affected_criteria'],['FC-01'])
        self.assertEqual(next(c for c in queued['criteria'] if c['id']=='FC-01')['earned_points'],0)
        self.assertEqual(refreshed['score'],95); self.assertNotIn('FC-01',refreshed['stale_criteria'])
        for gate in ('broken_mandatory_functionality','critical_security_findings'):
            data,registry=self._quality_fixture(module,self.root); data['gates'][gate]=True
            self.assertFalse(module.calculate(data,registry,self.root)['accepted'],gate)
        data,registry=self._quality_fixture(module,self.root); data['criteria'][0]['earned_points']=module.CRITERIA['product_concept_alignment'][0][1]+1
        self.assertEqual(module.calculate(data,registry,self.root)['dimensions']['product_concept_alignment']['criteria'][0]['earned_points'],0)

    def test_quality_dry_run_does_not_write_and_registry_blocks_acceptance(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('aec_quality_dry_run_test',self.root/'scripts/quality.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        assessment={'target':90,'gates':{g:False for g in module.GATES},'dimensions':{name:{'points':weight,'evidence':'old claim','evidence_verified':True,'evidence_files':['proof.log']} for name,weight in module.WEIGHTS.items()}}
        proof=self.root/'proof.log';proof.write_text('legacy proof\n')
        (self.root/'installation/quality-assessment.json').write_text(json.dumps(assessment))
        score_file=self.root/'installation/quality-score.json'
        registry_file=self.root/'installation/registry.json'
        _, registry = self._quality_fixture(module, self.root)
        for requirement in registry['requirements']:
            requirement['status'] = 'PENDING'
            for key in ('evidence','verification_command','verification_timestamp','actual_result','exit_code'):
                requirement.pop(key, None)
        registry_file.write_text(json.dumps(registry))
        before=registry_file.read_bytes()
        dry=run(self.home,'quality','--dry-run')
        self.assertEqual(dry.returncode,1,dry.stderr)
        self.assertFalse(score_file.exists())
        self.assertEqual(registry_file.read_bytes(),before)
        actual=run(self.home,'quality')
        self.assertEqual(actual.returncode,1,actual.stderr)
        score=json.loads(score_file.read_text(encoding="utf-8"))
        self.assertEqual(score['score'],0)
        self.assertFalse(score['accepted'])
        self.assertIn('unverified_mandatory_deliverables',score['failed_gates'])
        self.assertEqual(registry_file.read_bytes(),before)
        # Validated migration is explicit, recoverable and dry-run safe.
        before_assessment=(self.root/'installation/quality-assessment.json').read_bytes()
        dry=run(self.home,'quality','--migrate','--dry-run')
        self.assertEqual((self.root/'installation/quality-assessment.json').read_bytes(),before_assessment)
        self.assertEqual(json.loads(dry.stdout)['schema_version'],2)
        migrated=run(self.home,'quality','--migrate')
        self.assertEqual(migrated.returncode,1,migrated.stderr)
        self.assertEqual(json.loads((self.root/'installation/quality-assessment.json').read_text(encoding="utf-8"))['schema_version'],2)
        backups=list((self.root/'backups').glob('*/manifest.json'))
        self.assertTrue(any(json.loads(x.read_text(encoding="utf-8")).get('label')=='quality-v2-migration' for x in backups))
        migrated_bytes=(self.root/'installation/quality-assessment.json').read_bytes()
        refresh_dry=run(self.home,'quality','--refresh','--dry-run')
        self.assertEqual(refresh_dry.returncode,1,refresh_dry.stderr)
        self.assertEqual((self.root/'installation/quality-assessment.json').read_bytes(),migrated_bytes)
        refresh_live=run(self.home,'quality','--refresh')
        self.assertEqual(refresh_live.returncode,1,refresh_live.stderr)
        self.assertEqual(json.loads((self.root/'installation/quality-assessment.json').read_text(encoding="utf-8"))['last_refresh']['affected_criteria'],[])

class GraphifyGateInstructionTests(unittest.TestCase):
    def test_missing_graphify_cli_blocks_project_work_without_auto_install(self):
        root = Path(__file__).resolve().parents[1]
        rules = (root / 'core' / 'ENGINEERING_RULES.md').read_text(encoding='utf-8')
        discovery = (root / 'skills' / 'aec-project-discovery' / 'SKILL.md').read_text(encoding='utf-8')
        readme = (root / 'README.md').read_text(encoding='utf-8')

        self.assertIn('If the CLI is missing, stop project-specific work', rules)
        self.assertIn('do not install Graphify or skills automatically', rules)
        self.assertIn('Resolve Graphify conflicts locally before AI-assisted troubleshooting', rules)
        self.assertIn('If the CLI is missing, stop project-specific work', discovery)
        self.assertIn('do not install Graphify or skills automatically', discovery)
        self.assertIn('client Graphify skill is optional', readme)
        self.assertIn('do not install Graphify or skills automatically', readme)


if __name__ == '__main__':
    unittest.main(verbosity=2)

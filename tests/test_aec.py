"""Isolated unit/integration tests for AEC CLI behavior."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import shutil

AEC = Path(__file__).resolve().parents[1] / 'scripts' / 'aec'

def run(home: Path, *args, aec_home=None, codex_home=None, state_home=None):
    env = os.environ.copy()
    env['HOME'] = str(home)
    env['USERPROFILE'] = str(home)
    if aec_home is not False:
        env['AEC_HOME'] = str(aec_home or (home / '.config/ai-engineering'))
    else:
        env.pop('AEC_HOME', None)
    if codex_home is not None:
        env['CODEX_HOME'] = str(codex_home)
    if state_home is not None:
        env['AEC_STATE_HOME'] = str(state_home)
    else:
        # Keep integration-test state inside the isolated fixture installation.
        # Production installs use the normal per-user state directory.
        env['AEC_STATE_HOME'] = str(home / '.config/ai-engineering')
    env['PATH'] = str(Path.home() / '.local/bin') + os.pathsep + env.get('PATH', '')
    return subprocess.run([sys.executable, str(AEC), *args], cwd=home,
                          env=env, capture_output=True, text=True, timeout=30)

class AECTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='aec-test-')
        self.home = Path(self.tmp.name)
        self.root = self.home / '.config/ai-engineering'
        self.codex = self.home / '.codex'
        self.codex.mkdir()
        self.agents_skills = self.home / '.agents/skills'
        source_root=Path(__file__).resolve().parents[1]
        for name in ('core','skills','templates','adapters','integrations','schemas','scripts','defaults'):
            shutil.copytree(source_root/name,self.root/name)
        (self.root/'installation').mkdir(parents=True,exist_ok=True)
        shutil.copy2(self.root/'defaults/registry.json',self.root/'installation/registry.json')
        shutil.copy2(self.root/'defaults/config.toml',self.root/'config.toml')
        shutil.copy2(source_root/'README.md',self.root/'README.md')
        shutil.copy2(source_root/'VERSION',self.root/'VERSION')
        shutil.copy2(source_root/'manifest.json',self.root/'manifest.json')
    def test_setup_seeds_clean_state_when_mutable_files_are_absent(self):
        state = self.home / 'new-state'
        result = run(self.home, 'setup', state_home=state)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((state / 'config.toml').read_text(), (self.root / 'defaults/config.toml').read_text())
        self.assertEqual(json.loads((state / 'installation/registry.json').read_text()),
                         json.loads((self.root / 'defaults/registry.json').read_text()))
        self.assertEqual(json.loads((state / 'installation/registry.json').read_text())['requirements'], [])

    def tearDown(self):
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
        self.assertIn('<!-- AEC BEGIN -->', (custom_codex / 'AGENTS.md').read_text())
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
        text = agents.read_text()
        self.assertTrue(text.startswith('# Existing\nKeep me.'))
        self.assertEqual(text.count('<!-- AEC BEGIN -->'), 1)
        expected_names={p.parent.name for p in (self.root/'skills').glob('*/SKILL.md')}
        self.assertEqual({p.name for p in (self.codex/'skills').iterdir()}, expected_names)
        self.assertEqual({p.name for p in self.agents_skills.iterdir()}, expected_names)
        self.assertTrue(all((self.agents_skills/name).is_symlink() and ((self.agents_skills/name)/'SKILL.md').is_file() for name in expected_names))
        second = run(self.home, 'setup')
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(agents.read_text(), text)
        self.assertEqual(text.count('<!-- AEC BEGIN -->'), 1)
        managed=json.loads((self.root/'installation/managed-files.json').read_text())
        self.assertIn('manifest.json',managed['files'])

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
        self.assertNotIn('.env', report['evidence_files'])
        self.assertNotIn('node_modules/secret.js', report['evidence_files'])
        after = {x.relative_to(p).as_posix(): x.read_bytes() for x in p.rglob('*') if x.is_file()}
        self.assertEqual(before, after)

    def test_scan_rejects_missing_path_instead_of_reporting_empty_new_project(self):
        p = self.home / 'registered-but-unmounted-project'
        r = run(self.home, 'scan', str(p))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, '')
        self.assertIn('does not exist or is not a directory in this session', r.stderr)
        self.assertFalse(p.exists())

    def test_profile_generation_and_existing_content_preservation(self):
        p = self.home / 'new'; p.mkdir()
        r = run(self.home, 'init', str(p), '--profile', 'enterprise')
        self.assertEqual(r.returncode, 0, r.stderr)
        agents = (p / 'AGENTS.md').read_text()
        self.assertIn('<!-- AEC PROJECT MEMORY BEGIN -->', agents)
        self.assertIn('<!-- AEC PROJECT MEMORY END -->', agents)
        self.assertTrue((p / 'docs/00-product/PRD.md').exists())
        self.assertTrue((p / 'docs/01-requirements/REQUIREMENTS_TRACEABILITY.md').exists())
        existing = self.home / 'existing'; existing.mkdir()
        (existing / 'README.md').write_text('user content\n')
        (existing / 'package.json').write_text('{"name":"existing"}')
        r = run(self.home, 'adopt', str(existing), '--profile', 'standard')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((existing / 'README.md').read_text(), 'user content\n')
        self.assertTrue((existing / 'docs/PRD.md').exists())
        projects = json.loads((self.root / 'registry/projects.json').read_text())['projects']
        self.assertEqual(sum(x['path'] == str(existing.resolve()) for x in projects), 1)

    def test_init_seeds_project_memory_habit(self):
        project = self.home / 'new-standard'; project.mkdir()
        result = run(self.home, 'init', str(project), '--profile', 'standard')

        self.assertEqual(result.returncode, 0, result.stderr)
        agents = (project / 'AGENTS.md').read_text()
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
        text = agents.read_text()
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
        updated = agents.read_text()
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
        self.assertEqual(agents.read_text().count('<!-- AEC PROJECT MEMORY BEGIN -->'), 1)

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
        self.assertEqual(agents.read_text(), original)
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
        self.assertEqual(source.read_text(), '# External shared instructions\n')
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
        self.assertEqual(f.read_text(), 'original\n')

    def test_uninstall_preserves_project_and_framework_data(self):
        self.assertEqual(run(self.home, 'setup').returncode, 0)
        project = self.home / 'project'; project.mkdir(); marker = project / 'keep'; marker.write_text('keep')
        self.assertEqual(run(self.home, 'uninstall').returncode, 2)
        r = run(self.home, 'uninstall', '--confirm')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(marker.read_text(), 'keep')
        self.assertFalse(self.root.exists())
        archive = Path(r.stdout.split('archived backups/reports at ', 1)[1].split(';', 1)[0])
        self.assertTrue((archive / 'installation/registry.json').is_file())
        self.assertFalse((self.home / '.local/bin/aec').exists())
        self.assertNotIn('<!-- AEC BEGIN -->', (self.codex / 'AGENTS.md').read_text())
        self.assertEqual(len(list((self.codex / 'skills').glob('aec-*'))), 0)
        self.assertEqual(len(list(self.agents_skills.glob('aec-*'))), 0)

    def test_setup_conflict_does_not_overwrite_user_skill_path(self):
        skill = self.codex / 'skills/aec-architecture'
        skill.parent.mkdir(parents=True); skill.mkdir()
        (skill / 'user.txt').write_text('preserve')
        r = run(self.home, 'setup')
        self.assertEqual(r.returncode, 3)
        self.assertEqual((skill / 'user.txt').read_text(), 'preserve')
        self.assertFalse((self.codex / 'AGENTS.md').exists())

    def test_setup_conflict_in_official_global_skill_path_is_preserved(self):
        skill=self.agents_skills/'aec-implementation'
        skill.parent.mkdir(parents=True);skill.mkdir()
        (skill/'user.txt').write_text('preserve')
        r=run(self.home,'setup')
        self.assertEqual(r.returncode,3)
        self.assertEqual((skill/'user.txt').read_text(),'preserve')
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
        manifest = json.loads((backup_dir / 'manifest.json').read_text())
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
        self.assertEqual(agents.read_text(), 'original user instructions\n')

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
        first_manifest=json.loads((first/'manifest.json').read_text())
        self.assertEqual(preview_manifest['items'][0]['backup'],first_manifest['items'][0]['backup'])
        self.assertEqual(f.read_text(),'current state\n')
        restored=run(self.home,'rollback',str(first))
        self.assertEqual(restored.returncode,0,restored.stderr)
        self.assertEqual(f.read_text(),'first state\n')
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
        after = json.loads(reg.read_text())
        self.assertEqual(after, initial)
        final_status=(self.root/'reports/FINAL_STATUS.md').read_text()
        self.assertIn('Last recorded checkpoint: TEST_PHASE (updated 2026-12-07T12:00:00+00:00); details: installation/registry.json',final_status)
        self.assertNotIn('resume: continue tests',final_status)
        self.assertNotIn("{'state': 'TEST_PHASE'",final_status)

    def test_skill_manifests_and_enterprise_markdown_heading_quality(self):
        skills = Path(__file__).resolve().parents[1] / 'skills'
        for p in skills.glob('*/SKILL.md'):
            text = p.read_text()
            self.assertTrue(text.startswith('---\nname: '), p)
            self.assertIn('\ndescription: ', text, p)
            if p.parent.name.startswith('aec-'):
                for heading in ('Activation conditions','Required inputs','Scope','Procedure','Expected outputs','Quality criteria and verification','Failure handling','Context loading restrictions'):
                    self.assertIn(f'## {heading}', text, p)
            else:
                self.assertRegex(text, r'(?m)^# .+', str(p))
        for p in (Path(__file__).resolve().parents[1]/'templates/enterprise').rglob('*.md'):
            text = p.read_text()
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
        self.assertFalse((self.root/'skills/aec-mobile-review').exists())
        added=run(self.home,'skill','add','aec-mobile-review',str(source))
        self.assertEqual(added.returncode,0,added.stderr)
        self.assertTrue((self.codex/'skills/aec-mobile-review').is_symlink())
        self.assertTrue((self.agents_skills/'aec-mobile-review').is_symlink())
        listing=json.loads(run(self.home,'skill','list').stdout)
        row=next(x for x in listing['skills'] if x['name']=='aec-mobile-review')
        self.assertEqual(row['owner'],'AEC')
        self.assertTrue(row['managed_lifecycle'])
        self.assertEqual(row['rights_handling'],'third_party_handling')
        self.assertEqual(row['agents_link'],'linked')
        self.assertEqual((self.root/'skills/aec-mobile-review/references/notes.md').read_text(),'supporting content\n')
        catalog=(self.root/'reports/SKILLS_CATALOG.md').read_text()
        self.assertIn('aec-mobile-review',catalog)
        self.assertIn('| Rights handling |',catalog)
        self.assertIn('| third party handling |',catalog)

    def test_skill_inventory_separates_aec_focus_from_third_party_handling(self):
        listing=json.loads(run(self.home,'skill','list').stdout)
        first_party={row['name'] for row in listing['skills']
                     if row['rights_handling']=='aec_first_party_focus'}
        self.assertEqual(first_party,{'aec-career-profile','aec-context-efficiency'})
        self.assertTrue(all(row['rights_handling']=='third_party_handling'
                            for row in listing['skills'] if row['name'] not in first_party))

    def test_global_skill_update_detects_local_edits_and_force_updates(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        first=self.make_skill_source('review-flow')
        self.assertEqual(run(self.home,'skill','add','review-flow',str(first)).returncode,0)
        installed=self.root/'skills/review-flow/SKILL.md'
        installed.write_text(installed.read_text()+'\nlocal edit\n')
        newer=self.make_skill_source('review-flow',body='Updated approved workflow.')
        blocked=run(self.home,'skill','update','review-flow',str(newer))
        self.assertEqual(blocked.returncode,2)
        self.assertIn('local edits',blocked.stderr)
        updated=run(self.home,'skill','update','review-flow',str(newer),'--force')
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertIn('Updated approved workflow.',installed.read_text())
        self.assertTrue((self.agents_skills/'review-flow').is_symlink())
        manifests=list((self.root/'backups').glob('*/manifest.json'))
        self.assertTrue(any(json.loads(p.read_text()).get('label')=='skill-update' for p in manifests))

    def test_global_skill_update_reuses_saved_local_source(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('saved-source')
        self.assertEqual(run(self.home,'skill','add','saved-source',str(source)).returncode,0)
        (source/'SKILL.md').write_text((source/'SKILL.md').read_text().replace('Do the work carefully.','Updated from saved source.'))
        updated=run(self.home,'skill','update','saved-source')
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertIn('Updated from saved source.',(self.root/'skills/saved-source/SKILL.md').read_text())

    def test_global_skill_update_preserves_registered_metadata(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('metadata-skill')
        self.assertEqual(run(self.home,'skill','add','metadata-skill',str(source)).returncode,0)
        registry=self.root/'installation/skills.json'
        state=json.loads(registry.read_text())
        state['managed']['metadata-skill'].update({'license':'MIT','local_adaptation':'keep this note',
            'local_patches':[{'file':'SKILL.md','kind':'example'}]})
        registry.write_text(json.dumps(state))
        updated=run(self.home,'skill','update','metadata-skill')
        self.assertEqual(updated.returncode,0,updated.stderr)
        saved=json.loads(registry.read_text())['managed']['metadata-skill']
        self.assertEqual(saved['license'],'MIT')
        self.assertEqual(saved['local_adaptation'],'keep this note')
        self.assertEqual(saved['local_patches'],[{'file':'SKILL.md','kind':'example'}])

    def test_global_skill_update_preserves_recorded_license_when_source_omits_it(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('licensed-skill')
        (source/'LICENSE').write_text('Example license text\n')
        self.assertEqual(run(self.home,'skill','add','licensed-skill',str(source)).returncode,0)
        registry=self.root/'installation/skills.json'
        state=json.loads(registry.read_text())
        state['managed']['licensed-skill']['license']='MIT'
        registry.write_text(json.dumps(state))
        (source/'LICENSE').unlink()
        updated=run(self.home,'skill','update','licensed-skill')
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertEqual((self.root/'skills/licensed-skill/LICENSE').read_text(),'Example license text\n')

    def test_global_skill_update_all_reuses_saved_sources_without_a_bundle_argument(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        for name in ('saved-one','saved-two'):
            source=self.make_skill_source(name)
            self.assertEqual(run(self.home,'skill','add',name,str(source)).returncode,0)
            (source/'SKILL.md').write_text((source/'SKILL.md').read_text().replace('Do the work carefully.','Updated all from saved source.'))
        preview=run(self.home,'skill','update-all','--dry-run')
        self.assertEqual(preview.returncode,0,preview.stderr)
        result=json.loads(preview.stdout)
        self.assertEqual(result['count'],2)
        updated=run(self.home,'skill','update-all')
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertEqual(json.loads(updated.stdout)['status'],'UPDATED_ALL')
        self.assertIn('saved-one',(self.root/'reports/SKILLS_CATALOG.md').read_text())
        for name in ('saved-one','saved-two'):
            self.assertIn('Updated all from saved source.',(self.root/'skills'/name/'SKILL.md').read_text())

    def test_skill_update_all_reports_every_local_edit_before_writing(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        for name in ('dirty-one','dirty-two'):
            source=self.make_skill_source(name)
            self.assertEqual(run(self.home,'skill','add',name,str(source)).returncode,0)
            installed=self.root/'skills'/name/'SKILL.md'
            installed.write_text(installed.read_text()+'\nlocal edit\n')
        dry_run=run(self.home,'skill','update-all','--dry-run')
        self.assertEqual(dry_run.returncode,2)
        self.assertIn('update-all preflight failed; no files changed',dry_run.stderr)
        self.assertIn('dirty-one',dry_run.stderr)
        self.assertIn('dirty-two',dry_run.stderr)
        for name in ('dirty-one','dirty-two'):
            self.assertIn('local edit',(self.root/'skills'/name/'SKILL.md').read_text())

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
        original_files={name:(self.root/'skills'/name/'SKILL.md').read_bytes() for name in sources}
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
            self.assertEqual((self.root/'skills'/name/'SKILL.md').read_bytes(),original_files[name])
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
        original_files={name:(self.root/'skills'/name/'SKILL.md').read_bytes() for name in names}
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
            self.assertEqual((self.root/'skills'/name/'SKILL.md').read_bytes(),original_files[name])
        self.assertFalse(list((self.root/'skills').glob('.aec-skill-batch-*')))

    def test_skill_update_all_preserves_recovery_snapshot_when_rollback_fails(self):
        import importlib
        from unittest.mock import patch
        self.assertEqual(run(self.home,'setup').returncode,0)
        sources={}
        for name in ('recovery-one','recovery-two'):
            initial=self.make_skill_source(name,body='Original installed workflow.')
            self.assertEqual(run(self.home,'skill','add',name,str(initial)).returncode,0)
            sources[name]=self.make_skill_source(name,body='Replacement workflow.')
        original=(self.root/'skills/recovery-two/SKILL.md').read_bytes()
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
        self.assertEqual((self.root/'skills/recovery-two/SKILL.md').read_bytes(),original)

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
        original_files={name:(self.root/'skills'/name/'SKILL.md').read_bytes() for name in sources}
        for source in sources.values():
            manifest=source/'SKILL.md'
            manifest.write_text(manifest.read_text().replace('Original installed workflow.','Replacement workflow.'))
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
            self.assertEqual((self.root/'skills'/name/'SKILL.md').read_bytes(),original_files[name])

    def test_global_skill_add_all_preflights_and_links_every_skill(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        bundle=self.home/'skill-bundle'; bundle.mkdir()
        for name in ('review-one','review-two'):
            source=self.make_skill_source(name)
            shutil.copytree(source,bundle/name)
        preview=run(self.home,'skill','add-all',str(bundle),'--dry-run')
        self.assertEqual(preview.returncode,0,preview.stderr)
        self.assertFalse((self.root/'skills/review-one').exists())
        added=run(self.home,'skill','add-all',str(bundle))
        self.assertEqual(added.returncode,0,added.stderr)
        result=json.loads(added.stdout)
        self.assertEqual(result['status'],'ADDED_ALL')
        for name in ('review-one','review-two'):
            self.assertTrue((self.root/'skills'/name/'SKILL.md').is_file())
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
        installed=self.root/'skills/review-two/SKILL.md'
        installed.write_text(installed.read_text()+'\nlocal edit\n')
        blocked=run(self.home,'skill','update-all',str(bundle))
        self.assertEqual(blocked.returncode,2)
        self.assertIn('local edits',blocked.stderr)
        self.assertNotIn('Updated approved workflow.',(self.root/'skills/review-one/SKILL.md').read_text())
        installed.write_text(installed.read_text().replace('\nlocal edit\n',''))
        missing=self.home/'incomplete-bundle'; missing.mkdir()
        shutil.copytree(bundle/'review-one',missing/'review-one')
        rejected=run(self.home,'skill','update-all',str(missing))
        self.assertEqual(rejected.returncode,2)
        self.assertIn('missing source',rejected.stderr)
        self.assertNotIn('Updated approved workflow.',(self.root/'skills/review-one/SKILL.md').read_text())
        updated=run(self.home,'skill','update-all',str(bundle))
        self.assertEqual(updated.returncode,0,updated.stderr)
        self.assertEqual(json.loads(updated.stdout)['status'],'UPDATED_ALL')
        for name in ('review-one','review-two'):
            self.assertIn('Updated approved workflow.',(self.root/'skills'/name/'SKILL.md').read_text())
            self.assertTrue((self.agents_skills/name).is_symlink())

    def test_global_skill_remove_requires_confirmation_and_preserves_other_skills(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('temporary-review')
        self.assertEqual(run(self.home,'skill','add','temporary-review',str(source)).returncode,0)
        personal=self.home/'personal-skill'; personal.mkdir()
        personal_link=self.agents_skills/'personal-skill'; personal_link.symlink_to(personal,target_is_directory=True)
        preview=run(self.home,'skill','remove','temporary-review','--dry-run')
        self.assertEqual(preview.returncode,0,preview.stderr)
        self.assertTrue((self.root/'skills/temporary-review').exists())
        removed=run(self.home,'skill','remove','temporary-review')
        self.assertEqual(removed.returncode,0,removed.stderr)
        self.assertFalse((self.root/'skills/temporary-review').exists())
        self.assertFalse((self.agents_skills/'temporary-review').exists())
        self.assertTrue(personal_link.is_symlink())
        self.assertNotIn('temporary-review',(self.root/'reports/SKILLS_CATALOG.md').read_text())
        manifests=list((self.root/'backups').glob('*/manifest.json'))
        self.assertTrue(any(json.loads(p.read_text()).get('label')=='skill-remove' for p in manifests))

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
        self.assertEqual(row['owner'],'external')
        self.assertFalse(row['managed_lifecycle'])
        self.assertEqual(row['rights_handling'],'third_party_handling')
        refused=run(self.home,'skill','remove','graphify','--confirm')
        self.assertEqual(refused.returncode,2)
        self.assertTrue((external/'SKILL.md').is_file())

    def test_skill_inventory_reports_integrity_drift_and_check_fails_read_only(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('integrity-check')
        self.assertEqual(run(self.home,'skill','add','integrity-check',str(source)).returncode,0)
        skill=self.root/'skills/integrity-check'
        original=skill/'references/notes.md'
        original.unlink()
        (skill/'added.md').write_text('untracked local content\n')
        (skill/'SKILL.md').write_text((skill/'SKILL.md').read_text()+'\nlocal edit\n')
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
        (self.root/'skills/symlink-check/extra-link').symlink_to(target)
        newer=self.make_skill_source('symlink-check',body='Updated source.')
        refused=run(self.home,'skill','update','symlink-check',str(newer))
        self.assertEqual(refused.returncode,2)
        self.assertIn('local edits',refused.stderr)
        self.assertTrue((self.root/'skills/symlink-check/extra-link').is_symlink())

    def test_skill_lifecycle_refuses_symlinked_installed_root(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        source=self.make_skill_source('root-symlink-check')
        self.assertEqual(run(self.home,'skill','add','root-symlink-check',str(source)).returncode,0)
        installed=self.root/'skills/root-symlink-check'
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
        self.assertTrue((outside/'parent-symlink-check/SKILL.md').is_file())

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
        self.assertIn('duplicate-external: client discovery paths point to different skills',report['issues'])

    def test_skill_check_reports_healthy_baseline_after_setup(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        managed_path=self.root/'installation/managed-files.json'
        managed=json.loads(managed_path.read_text())
        self.assertTrue(all('\\' not in path for path in managed['files']))
        checked=run(self.home,'skill','check')
        self.assertEqual(checked.returncode,0,checked.stderr)
        report=json.loads(checked.stdout)
        self.assertEqual(report['status'],'HEALTHY')
        self.assertEqual(report['summary']['format_passed'],report['count'])
        self.assertEqual(report['summary']['integrity_drift'],0)

    def test_skill_check_accepts_legacy_windows_separators_in_release_baseline(self):
        self.assertEqual(run(self.home,'setup').returncode,0)
        managed_path=self.root/'installation/managed-files.json'
        managed=json.loads(managed_path.read_text())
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
        self.assertIn('Committed update.',(self.root/'skills/cleanup-check/SKILL.md').read_text())
        self.assertTrue(any(p.name.startswith('.aec-skill-old-') for p in (self.root/'skills').iterdir()))

        def fail_retired_cleanup(path,*args,**kwargs):
            if Path(path).name.startswith('.aec-skill-remove-'):
                raise PermissionError('injected retired directory cleanup failure')
            return real_rmtree(path,*args,**kwargs)

        with patch('skill_manager.shutil.rmtree',side_effect=fail_retired_cleanup):
            removed=manager.manage(self.root,self.home,'remove','cleanup-check',
                                   confirm=True)
        self.assertEqual(removed['status'],'REMOVED')
        self.assertIn('cleanup_warning',removed)
        self.assertFalse((self.root/'skills/cleanup-check').exists())

    def test_global_skill_accepts_standard_folded_description_frontmatter(self):
        source=self.make_skill_source('folded-description')
        manifest=source/'SKILL.md'
        manifest.write_text(manifest.read_text().replace(
            'description: Reusable workflow for focused engineering tasks.',
            'description: >\n  Reusable workflow for focused engineering tasks\n  with a folded YAML description.'))
        result=run(self.home,'skill','add','folded-description',str(source))
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue((self.agents_skills/'folded-description/SKILL.md').is_file())

    def test_global_skill_accepts_nonempty_markdown_body_without_heading(self):
        source=self.make_skill_source('body-without-heading')
        manifest=source/'SKILL.md'
        manifest.write_text(manifest.read_text().replace('# Workflow\n\nDo the work carefully.','Do the work carefully.'))
        result=run(self.home,'skill','add','body-without-heading',str(source))
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue((self.agents_skills/'body-without-heading/SKILL.md').is_file())

    def test_global_skill_still_rejects_empty_markdown_body(self):
        source=self.make_skill_source('empty-body')
        manifest=source/'SKILL.md'
        manifest.write_text(manifest.read_text().split('# Workflow',1)[0])
        result=run(self.home,'skill','add','empty-body',str(source))
        self.assertEqual(result.returncode,2)
        self.assertIn('nonempty Markdown body',result.stderr)
        self.assertFalse((self.root/'skills/empty-body').exists())

    def test_registration_is_idempotent(self):
        p = self.home / 'existing'; p.mkdir(); (p / 'package.json').write_text('{}')
        run(self.home, 'adopt', str(p), '--profile', 'minimal')
        run(self.home, 'adopt', str(p), '--profile', 'minimal')
        projects = json.loads((self.root / 'registry/projects.json').read_text())['projects']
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
        p=self.home/'registered'; p.mkdir(); (p/'package.json').write_text('{}')
        self.assertEqual(run(self.home,'adopt',str(p),'--profile','minimal').returncode,0)
        result=json.loads(run(self.home,'scan',str(p)).stdout)
        self.assertEqual(result['classification'],'REGISTERED')

    def test_python_backend_without_dependency_manifest_is_detected(self):
        p=self.home/'python-backend'; p.mkdir()
        (p/'app.py').write_text('def application(): return True\n')
        tests=p/'tests'; tests.mkdir(); (tests/'test_app.py').write_text('def test_placeholder(): assert True\n')
        result=json.loads(run(self.home,'scan',str(p)).stdout)
        self.assertEqual(result['classification'],'EXISTING_UNFAMILIAR')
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
        manifest=json.loads((self.root/'manifest.json').read_text()); manifest['version']='0.0.0'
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
        managed=json.loads(managed_path.read_text())
        managed['files']={path.replace('/','\\'):digest for path,digest in managed['files'].items()}
        managed_path.write_text(json.dumps(managed))
        src=self.home/'release'; src.mkdir()
        for name in ('core','skills','templates','adapters','integrations','schemas','scripts','defaults'):
            shutil.copytree(self.root/name,src/name)
        shutil.copy2(self.root/'README.md',src/'README.md')
        shutil.copy2(self.root/'VERSION',src/'VERSION')
        (src/'VERSION').write_text('1.1.0\n')
        manifest=json.loads((self.root/'manifest.json').read_text()); manifest['version']='1.1.0'
        (src/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        (src/'core/ENGINEERING_RULES.md').write_text((src/'core/ENGINEERING_RULES.md').read_text()+'\nUpdate fixture.\n')
        target=self.root/'core/ENGINEERING_RULES.md'; target.write_text(target.read_text()+'\nLocal user edit.\n')
        before=target.read_text()
        mismatched=json.loads((src/'manifest.json').read_text()); mismatched['version']='9.9.9'
        (src/'manifest.json').write_text(json.dumps(mismatched))
        rejected=run(self.home,'update','--source',str(src))
        self.assertEqual(rejected.returncode,2)
        self.assertIn('manifest version must match VERSION',rejected.stderr)
        (src/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        r=run(self.home,'update','--source',str(src))
        self.assertEqual(r.returncode,3,r.stdout+'\n'+r.stderr); self.assertEqual(target.read_text(),before)
        r=run(self.home,'update','--source',str(src),'--force','--dry-run')
        self.assertEqual(r.returncode,0); self.assertEqual(target.read_text(),before)
        r=run(self.home,'update','--source',str(src),'--force')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn('Update fixture.',target.read_text())
        self.assertEqual((self.root/'VERSION').read_text().strip(),'1.1.0')
        updated=json.loads(managed_path.read_text())
        self.assertTrue(all('\\' not in path for path in updated['files']))
        custom=self.root/'core/user-note.md'; custom.write_text('untracked but not deleted')
        # Rollback restores the previous managed state and leaves untracked files intact.
        r=run(self.home,'rollback')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(target.read_text(),before)
        self.assertEqual((self.root/'VERSION').read_text().strip(),'1.0.0')
        self.assertEqual(custom.read_text(),'untracked but not deleted')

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
        score=json.loads(score_file.read_text())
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
        self.assertEqual(json.loads((self.root/'installation/quality-assessment.json').read_text())['schema_version'],2)
        backups=list((self.root/'backups').glob('*/manifest.json'))
        self.assertTrue(any(json.loads(x.read_text()).get('label')=='quality-v2-migration' for x in backups))
        migrated_bytes=(self.root/'installation/quality-assessment.json').read_bytes()
        refresh_dry=run(self.home,'quality','--refresh','--dry-run')
        self.assertEqual(refresh_dry.returncode,1,refresh_dry.stderr)
        self.assertEqual((self.root/'installation/quality-assessment.json').read_bytes(),migrated_bytes)
        refresh_live=run(self.home,'quality','--refresh')
        self.assertEqual(refresh_live.returncode,1,refresh_live.stderr)
        self.assertEqual(json.loads((self.root/'installation/quality-assessment.json').read_text())['last_refresh']['affected_criteria'],[])

if __name__ == '__main__':
    unittest.main(verbosity=2)

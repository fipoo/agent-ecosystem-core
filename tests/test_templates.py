"""Structural acceptance checks for installed AEC templates and skill contracts."""
from pathlib import Path
import json
import re
import unittest
ROOT=Path(__file__).resolve().parents[1]
T=ROOT/'templates'
class TemplateTests(unittest.TestCase):
    def test_every_template_markdown_has_heading_and_nonempty_body(self):
        files=list(T.rglob('*.md'))
        self.assertGreaterEqual(len(files),100)
        for p in files:
            text=p.read_text(encoding="utf-8")
            self.assertRegex(text,r'(?m)^# .+',str(p))
            self.assertGreater(len(text.strip()),40,str(p))
    def test_markdown_relative_links_resolve(self):
        broken=[]
        for p in T.rglob('*.md'):
            for target in re.findall(r'\[[^]]*\]\(([^)]+)\)',p.read_text(encoding="utf-8")):
                if target.startswith(('http:','https:','#','mailto:')):continue
                path=target.split('#',1)[0]
                if path and not (p.parent/path).exists():broken.append(f'{p}: {target}')
        self.assertEqual(broken,[])
    def test_enterprise_structure_contains_all_required_documents(self):
        expected=['AGENTS.md','CLAUDE.md','README.md','docs/PROJECT_INDEX.md']
        sections={
          '00-product':['VISION','CONCEPT','PRD','BUSINESS_REQUIREMENTS','USER_PERSONAS','USER_JOURNEYS','SCOPE','SUCCESS_METRICS','ASSUMPTIONS','OPEN_QUESTIONS'],
          '01-requirements':['SRS','FUNCTIONAL_REQUIREMENTS','NON_FUNCTIONAL_REQUIREMENTS','BUSINESS_RULES','ACCEPTANCE_CRITERIA','REQUIREMENTS_TRACEABILITY'],
          '02-architecture':['ARCHITECTURE','TECH_STACK','SYSTEM_CONTEXT','COMPONENT_DESIGN','DATA_MODEL','API_CONTRACTS','INTEGRATION_DESIGN','DEPLOYMENT_ARCHITECTURE','SCALABILITY'],
          '03-design':['DESIGN_SYSTEM','UI_UX_SPEC','INFORMATION_ARCHITECTURE','USER_FLOWS','COMPONENT_SPECIFICATIONS','ACCESSIBILITY','RESPONSIVE_DESIGN'],
          '04-engineering':['CODING_STANDARDS','DEVELOPMENT_WORKFLOW','ERROR_HANDLING','LOGGING_OBSERVABILITY','DEPENDENCY_POLICY','TESTING_STRATEGY','DEFINITION_OF_DONE'],
          '05-security':['SECURITY_REQUIREMENTS','THREAT_MODEL','PRIVACY','SECURITY_TESTING','RISK_REGISTER'],
          '06-planning':['ROADMAP','MASTER_STATUS','BACKLOG','RELEASE_PLAN'],
          '07-operations':['ENVIRONMENT_SETUP','DEPLOYMENT','CI_CD','MONITORING','RUNBOOK','DISASTER_RECOVERY'],
          '08-quality':['QUALITY_RUBRIC','TEST_PLAN','REGRESSION_PLAN','PERFORMANCE_BASELINE','RELEASE_READINESS'],
          '09-context':['HANDOFF','KNOWN_ISSUES','CHANGELOG','DECISION_LOG']}
        for section,names in sections.items():expected += [f'docs/{section}/{n}.md' for n in names]
        expected += ['docs/02-architecture/decisions/ADR-template.md','docs/03-design/references/README.md']
        for name in ['PLAN','TASKS','ACCEPTANCE','TEST_PLAN','RISKS','REPORT','HANDOFF']:
            expected.append(f'docs/06-planning/phases/phase-template/{name}.md')
        expected += [f'artifacts/{d}/README.md' for d in ['screenshots','test-results','coverage','audit-reports','performance','acceptance']]
        missing=[p for p in expected if not (T/'enterprise'/p).is_file()]
        self.assertEqual(missing,[])
    def test_complete_prd_and_srs_section_coverage(self):
        prd=(T/'standard/docs/PRD.md').read_text(encoding="utf-8").lower()
        sections=['document control','executive summary','original product concept','vision','problem statement','business objectives','product objectives','target users','personas','user needs','pain points','user journeys','value proposition','solution','principles','functional requirements','feature specifications','prioritization','business rules','user stories','acceptance criteria','non-functional requirements','ux','accessibility','security','privacy','performance','reliability','scalability','compatibility','integration','data requirements','analytics','observability','dependencies','constraints','assumptions','scope','risks','success metrics','release strategy','milestones','traceability','open questions','proposed improvements','rejected alternatives','approval and change history']
        self.assertEqual([x for x in sections if x not in prd],[])
        srs=(T/'standard/docs/SRS.md').read_text(encoding="utf-8").lower()
        sections2=['purpose','system scope','definitions','system context','actors','operating environment','functional requirements','non-functional requirements','external interfaces','api requirements','data requirements','business rules','state transitions','error handling','security','privacy','performance','reliability','compatibility','constraints','acceptance criteria','verification','traceability']
        self.assertEqual([x for x in sections2 if x not in srs],[])
    def test_bundled_skill_manifests_have_required_format_and_scope_fields(self):
        manifest=json.loads((ROOT/'manifest.json').read_text(encoding="utf-8"))
        declared_aec={
            item['path'] for item in manifest['components']
            if item.get('type')=='skill' and Path(item['path']).parent.name.startswith('aec-')
        }
        bundled_aec={
            p.relative_to(ROOT).as_posix() for p in (ROOT/'skills').glob('aec-*/SKILL.md')
        }
        # AEC-named skills are the bundled skill set. Third-party additions and
        # installation/skills.json are per-user state and are absent from clean
        # source checkouts, even though the install manifest may describe them.
        self.assertEqual(declared_aec,bundled_aec)
        for path in sorted(bundled_aec):
            p=ROOT/path
            text=p.read_text(encoding="utf-8")
            self.assertTrue(text.startswith('---\nname: '),str(p))
            fields=['description:']
            if p.parent.name.startswith('aec-'):
                fields += ['## Activation conditions','## Required inputs','## Scope','## Procedure','## Expected outputs','## Quality criteria and verification','## Failure handling','## Context loading restrictions']
            else:
                fields += ['\n# ']
            for field in fields:
                self.assertIn(field,text,str(p))

    def test_automatic_task_store_provenance_is_explicit_and_no_license_grant(self):
        manifest=json.loads((ROOT/'manifest.json').read_text(encoding="utf-8"))
        component=next(item for item in manifest['components']
                       if item.get('name')=='AEC per-project automatic task store')
        self.assertEqual(component['path'],'scripts/task_store.py')
        self.assertTrue((ROOT/component['path']).is_file())
        self.assertEqual(component['creation_origin'],'assistant_generated')
        self.assertEqual(component['rights_scope'],'generated_output')
        self.assertEqual(component['rights_review_status'],'generated_output_no_license_grant')
        self.assertEqual(component['distribution_scope'],'aec_repository_source')
    def test_first_party_skill_metadata_stays_compact_and_trigger_specific(self):
        expectations={
            'aec-context-efficiency': ('context','tokens','repeated discovery','long or repetitive sessions'),
            'aec-career-profile': ('resume/cv','career profile','technical portfolio'),
        }
        for name, required_triggers in expectations.items():
            with self.subTest(skill=name):
                text=(ROOT/'skills'/name/'SKILL.md').read_text(encoding="utf-8")
                match=re.search(r'(?m)^description:\s*(.+)$',text)
                self.assertIsNotNone(match)
                description=match.group(1).strip().lower()
                self.assertTrue(description.startswith('use when '))
                self.assertLessEqual(len(description),120)
                for trigger in required_triggers:
                    self.assertIn(trigger,description)
    def test_implementation_skill_uses_root_cause_debugging_and_final_verification(self):
        text=(ROOT/'skills/aec-implementation/SKILL.md').read_text(encoding="utf-8")
        for phrase in ['reproduce the failure before editing','earliest point where actual behavior diverges','one falsifiable root-cause hypothesis at a time','against the final changed files','do not present a speculative patch as root-cause repair']:
            self.assertIn(phrase,text.lower())
    def test_desktop_skill_checks_target_app_accessibility_and_fallback(self):
        text=(ROOT/'skills/aec-desktop-bridge/SKILL.md').read_text(encoding="utf-8").lower()
        for phrase in ['scoped accessibility tree for the target app or window',
                       'empty or truncated tree',
                       'app-specific limitation',
                       "prefer the app's own test suite",
                       'record the target, node count, truncation state, and fallback']:
            self.assertIn(phrase,text)
    def test_browser_testing_distinguishes_user_chrome_from_isolated_runs(self):
        guide=(ROOT/'integrations/browser-testing.md').read_text(encoding="utf-8").lower()
        for phrase in ['--auto-connect','chrome://inspect/#remote-debugging',
                       'per-session prompt','about:blank','temporary profile',
                       'do not enable chrome remote debugging','bounded page listings']:
            self.assertIn(phrase,guide)
        rules=(ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower()
        for phrase in ['already-open chrome','live page list','do not navigate an ambiguous tab',
                       'aec test run']:
            self.assertIn(phrase,rules)
    def test_qa_skill_defines_evidence_led_skill_activation_review(self):
        text=(ROOT/'skills/aec-quality-assurance/SKILL.md').read_text(encoding="utf-8").lower()
        for phrase in ['aec skill review','skill routing/activation evaluation','## skill review and activation checks','casual/implicit phrasing','unrelated negative control','false activations and missed activations','mark live activation blocked','label it self-review']:
            self.assertIn(phrase.lower(),text)
    def test_skill_order_is_dynamic_per_task_not_persistently_ranked(self):
        text=(ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower()
        for phrase in ['re-evaluate skill selection and order for each prompt',
                       'order applicable skills by governing instructions and required workflow dependencies',
                       'do not use a fixed global skill ranking',
                       'or change installation order, links, or skill files to represent per-prompt priority']:
            self.assertIn(phrase,text)
    def test_project_context_preflight_and_memory_habit_is_documented(self):
        rules=(ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower()
        for phrase in ['before substantial code work','context packet','task-critical unknowns',
                       'canonical project memory','revalidate it against current sources']:
            self.assertIn(phrase,rules)
        discovery=(ROOT/'skills/aec-project-discovery/SKILL.md').read_text(encoding="utf-8").lower()
        for phrase in ['before code changes','project memory','revalidate','acceptance/verification evidence']:
            self.assertIn(phrase,discovery)

    def test_capability_negotiation_requires_fresh_host_report_and_safe_fallback(self):
        rules=(ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower()
        for phrase in ['aec capability list','aec capability resolve','current host-visible tools',
                       'caller-provided and negotiation-only','do not infer live activation',
                       'missing, stale, denied, or unverified capability']:
            self.assertIn(phrase,rules)

    def test_focused_memory_loop_bootstraps_context_and_avoids_repeated_work(self):
        rules=(ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower()
        discovery=(ROOT/'skills/aec-project-discovery/SKILL.md').read_text(encoding="utf-8").lower()
        managed=(ROOT/'templates/minimal/AGENTS.md').read_text(encoding="utf-8").lower()
        for source in (rules,discovery,managed):
            for phrase in ['desired outcome','acceptance evidence','reuse prior answers',
                           'do not repeat the same failed attempt','no usable memory',
                           'create a concise baseline','before implementation']:
                self.assertIn(phrase,source)
        for source in (rules,discovery):
            for phrase in ['same user task','when evidence is sufficient',
                           'do not promise one-pass success','focused query',
                           'verify graphify claims against primary sources',
                           'only affected indexed sources']:
                self.assertIn(phrase,source)

    def test_graphify_first_gate_is_consistent_across_aec_project_entries(self):
        paths = [
            ROOT/'core/ENGINEERING_RULES.md',
            ROOT/'core/EXECUTION_POLICY.md',
            ROOT/'core/PROJECT_DISCOVERY.md',
            ROOT/'skills/aec-project-discovery/SKILL.md',
            ROOT/'templates/minimal/AGENTS.md',
            ROOT/'templates/standard/AGENTS.md',
            ROOT/'templates/enterprise/AGENTS.md',
        ]
        for path in paths:
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8").lower()
                for phrase in [
                    'every aec-handled project task',
                    'before project-flow analysis, planning, or dispatch',
                    'missing or stale',
                    "never substitute another project's graph",
                ]:
                    self.assertIn(phrase, source)

    def test_coordinator_decomposition_and_worker_packet_are_defined(self):
        core_and_templates = [
            ROOT/'core/ENGINEERING_RULES.md',
            ROOT/'templates/minimal/AGENTS.md',
            ROOT/'templates/standard/AGENTS.md',
            ROOT/'templates/enterprise/AGENTS.md',
        ]
        packet_fields = [
            'requested outcome', 'acceptance evidence', 'coordinator-only',
            'parallel', 'sequential', 'dependencies', 'ownership',
            'expected output', 'risks', 'reconcile', 'tests',
        ]
        for path in core_and_templates:
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8").lower()
                for phrase in packet_fields:
                    self.assertIn(phrase, source)
        self.assertIn('proposed focused tests', core_and_templates[0].read_text(encoding="utf-8").lower())
        self.assertIn("verify and record each item before preparing the next",
                      core_and_templates[0].read_text(encoding="utf-8").lower())
        for path in core_and_templates[1:]:
            with self.subTest(path=path):
                self.assertIn('proposed tests', path.read_text(encoding="utf-8").lower())
                self.assertIn('focused test results before preparing the next task',
                              path.read_text(encoding="utf-8").lower())

        for path in (ROOT/'adapters/codex/README.md', ROOT/'adapters/claude/README.md'):
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8").lower()
                for phrase in ['acceptance evidence', 'independent parallel',
                               'sequential work', 'reconciles bounded worker proposals']:
                    self.assertIn(phrase, source)

    def test_just_in_time_skill_rerouting_and_worker_scope_are_documented(self):
        coordinator_sources = [
            ROOT/'core/ENGINEERING_RULES.md',
            ROOT/'ARCHITECTURE.md',
            ROOT/'adapters/codex/README.md',
            ROOT/'adapters/claude/README.md',
            ROOT/'templates/minimal/AGENTS.md',
            ROOT/'templates/standard/AGENTS.md',
            ROOT/'templates/enterprise/AGENTS.md',
        ]
        for path in coordinator_sources:
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8").lower()
                self.assertIn('troubleshooting', source)
                self.assertIn('new skill need', source)
                self.assertIn('rights metadata', source)
                self.assertIn('workflow order', source)
                self.assertTrue('do not install automatically' in source
                                or 'do not install skills automatically' in source
                                or 'do not install graphify or skills automatically' in source)

        worker_sources = [
            ROOT/'adapters/codex/agents/aec-worker.toml',
            ROOT/'adapters/claude/agents/aec-worker.md',
        ]
        for path in worker_sources:
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8").lower()
                self.assertIn('only the full skill instructions the coordinator explicitly supplies', source)
                self.assertIn('report the scoped need', source)
                self.assertIn('do not load unrelated skill bodies', source)
                self.assertIn('infer rights from a route label', source)

    def test_worker_response_contract_is_bounded_and_preserves_evidence(self):
        worker_sources = [
            ROOT/'adapters/codex/agents/aec-worker.toml',
            ROOT/'adapters/claude/agents/aec-worker.md',
        ]
        for path in worker_sources:
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8").lower()
                for phrase in (
                    'at most 250 words', 'conclusion/status', 'changed files',
                    'tests (ran, proposed, or not run)', 'evidence (up to five source pointers)',
                    'risk/blocker', 'next action/context request',
                    'native client output caps remain client-controlled',
                ):
                    self.assertIn(phrase, source)

    def test_docs_explain_bounded_graphify_and_retrievable_test_logs(self):
        graph_docs = (ROOT/'README.md').read_text(encoding="utf-8").lower() + (ROOT/'core/PROJECT_DISCOVERY.md').read_text(encoding="utf-8").lower()
        for phrase in ('depth 1', 'native default', 'path::symbol', 'same-file symbol', 'task-matching node seed', '--json', 'truncation state'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, graph_docs)
        install = (ROOT/'docs/INSTALLATION.md').read_text(encoding="utf-8").lower()
        for phrase in ('stdout.log', 'stderr.log', '8 mib',
                       'excess output is drained but not retained'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, install)

    def test_graphify_cli_gate_blocks_when_missing_without_auto_install(self):
        core=(ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower()
        discovery=(ROOT/'core/PROJECT_DISCOVERY.md').read_text(encoding="utf-8").lower()
        skill=(ROOT/'skills/aec-project-discovery/SKILL.md').read_text(encoding="utf-8").lower()
        templates=[(T/name/'AGENTS.md').read_text(encoding="utf-8").lower()
                   for name in ('minimal','standard','enterprise')]
        for source in (core,*templates):
            self.assertIn('graphify',source)
            self.assertIn('external',source)
        details='\n'.join([discovery, skill, *templates])
        for phrase in ['graphify cli', 'record its version',
                       'client graphify skill is optional',
                       'stop project-specific work',
                       'do not install graphify or skills automatically',
                       'application dependency', 'lightweight']:
            self.assertIn(phrase,details)
        for phrase in ['no graph','corpus warning','scope-choice']:
            self.assertIn(phrase,details)

    def test_graphify_store_stays_in_aec_data_and_project_rules_remain_canonical(self):
        policy_sources=[
            (ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8"),
            (ROOT/'core/PROJECT_DISCOVERY.md').read_text(encoding="utf-8"),
            (ROOT/'skills/aec-project-discovery/SKILL.md').read_text(encoding="utf-8"),
            (ROOT/'templates/minimal/AGENTS.md').read_text(encoding="utf-8"),
            (ROOT/'templates/standard/AGENTS.md').read_text(encoding="utf-8"),
            (ROOT/'templates/enterprise/AGENTS.md').read_text(encoding="utf-8"),
        ]
        for source in policy_sources:
            for phrase in ['outside the product repository',
                           'project-specific instructions remain authoritative']:
                self.assertIn(phrase,source.lower())
        for source in policy_sources[1:3]:
            for phrase in ['aec_graph_home','user data directory',
                           'project key','external graph workspace',
                           'client graphify skill is optional',
                           'do not install graphify or skills automatically', 'aec graph sync',
                           'read-only', 'membership edge']:
                self.assertIn(phrase,source.lower())
            self.assertIn('graphify query',source.lower())
            self.assertIn('--graph',source.lower())
        for source in policy_sources[3:]:
            self.assertIn('agents.md',source.lower())
            self.assertIn('claude.md',source.lower())

    def test_feature_and_schema_changes_refresh_or_create_external_graph_safely(self):
        sources=[
            (ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower(),
            (ROOT/'core/PROJECT_DISCOVERY.md').read_text(encoding="utf-8").lower(),
            (ROOT/'skills/aec-project-discovery/SKILL.md').read_text(encoding="utf-8").lower(),
            (ROOT/'templates/minimal/AGENTS.md').read_text(encoding="utf-8").lower(),
            (ROOT/'templates/standard/AGENTS.md').read_text(encoding="utf-8").lower(),
            (ROOT/'templates/enterprise/AGENTS.md').read_text(encoding="utf-8").lower(),
        ]
        combined='\n'.join(sources)
        for phrase in ['feature or schema change','create the graph in external aec storage',
                       'only affected indexed sources','exclude secrets and sensitive files',
                       'without authorization']:
            self.assertIn(phrase,combined)

    def test_aec_architecture_change_records_are_scoped_to_aec_testing_branch(self):
        rules=(ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower()
        for phrase in [
            'for changes to aec itself', '`testing-ai`', '`main` as a separate publication target',
            'does not impose aec\'s branch or documentation process on selected external projects',
            '`architecture.md` as the current-state parent', '`docs/architecture-updates/`',
            '`index.md`', 'mermaid delta', 'focused test result', 'graphify state/hash/query',
            'hosted ci state including `not run`', 'rights/provenance impact',
            'before marking its task accepted', 'before the final affected-source graphify refresh',
            '`docs/architecture-updates/*.md` in the aec shard',
        ]:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rules)

    def test_aec_pull_request_metadata_describes_the_complete_diff(self):
        rules=(ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower()
        publication=(ROOT/'docs/GITHUB_REPOSITORY.md').read_text(encoding="utf-8").lower()
        for phrase in [
            'before opening or updating an aec pull request',
            'inspect the complete diff against its target base',
            'title that summarizes the whole change',
            'describe every included feature and fix in the body',
            'exact head/base refs',
            'do not call a change documentation-only when code or tests are included',
            'does not authorize a merge or another git action',
        ]:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rules)
        self.assertIn('complete diff against the target base', publication)
        self.assertIn('describe every included feature and fix', publication)

    def test_readme_starts_with_plain_language_orientation_and_quick_start(self):
        readme=(ROOT/'README.md').read_text(encoding="utf-8")
        lower=readme.lower()
        headings=['## Core Features','## How It Works','## Quick Start','## Installation Guide',
                  '## Benchmarks & Verification','## Supported Platforms','## Documentation',
                  '## License & Development Status']
        positions=[readme.index(heading) for heading in headings]
        self.assertEqual(positions, sorted(positions))
        self.assertLess(positions[0], 500)
        prose_only=re.sub(r'(?ms)^```mermaid\s*\n.*?^```$', '', readme)
        self.assertLess(len(prose_only), 6000)
        self.assertLess(len(readme), 17500)
        for phrase in [
            '## Core Features',
            '## Quick Start',
            '## Installation Guide',
            'the client Graphify skill is optional',
            'python3 scripts/aec doctor',
            'core-developer-trio',
            'core-skills',
            'docs/CORE_SKILLS.md',
            'docs/INSTALLATION.md',
        ]:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase.lower(), lower)

    def test_aec_architecture_parent_index_and_update_record_are_linked(self):
        parent=ROOT/'ARCHITECTURE.md'
        index=ROOT/'docs/architecture-updates/INDEX.md'
        record=ROOT/'docs/architecture-updates/2026-12-29-aec-rules-lifecycle.md'
        graphify_record=ROOT/'docs/architecture-updates/2026-12-31-aec-graphify-incremental-isolation.md'
        mermaid_record=ROOT/'docs/architecture-updates/2027-01-01-aec-readme-mermaid-overview.md'
        split_record=ROOT/'docs/architecture-updates/2027-01-02-aec-mermaid-map-splitting.md'
        connection_record=ROOT/'docs/architecture-updates/2027-01-02-aec-mermaid-panel-connections.md'
        contrast_record=ROOT/'docs/architecture-updates/2027-01-02-aec-mermaid-arrow-contrast.md'
        readme=ROOT/'README.md'
        readme_text=readme.read_text(encoding="utf-8")
        parent_text=parent.read_text(encoding="utf-8")
        index_text=index.read_text(encoding="utf-8")
        record_text=record.read_text(encoding="utf-8")
        graphify_record_text=graphify_record.read_text(encoding="utf-8")
        self.assertIn('[System architecture and Mermaid flows](ARCHITECTURE.md)', readme_text)
        self.assertIn('[Architecture update index](docs/architecture-updates/INDEX.md)', readme_text)
        self.assertIn('[Core skills and setup profiles](docs/CORE_SKILLS.md)', readme_text)
        self.assertIn('AEC change, test, and documentation lifecycle', parent_text)
        self.assertIn('Incremental shard refresh and isolation', parent_text)
        self.assertIn('13 compact Mermaid panels', parent_text)
        self.assertIn('flowchart TD', parent_text)
        self.assertLess(parent_text.index('Update parent, index, Mermaid record and README'),
                        parent_text.index('Refresh affected AEC Graphify sources'))
        self.assertIn('[Open update record](2026-12-29-aec-rules-lifecycle.md)', index_text)
        self.assertIn('[Open update record](2026-12-31-aec-graphify-incremental-isolation.md)', index_text)
        self.assertIn('[Open update record](2027-01-01-aec-guided-skill-setup.md)', index_text)
        self.assertIn('[Open update record](2027-01-01-aec-readme-mermaid-overview.md)', index_text)
        self.assertIn('[Open update record](2027-01-02-aec-mermaid-map-splitting.md)', index_text)
        self.assertIn('[Open update record](2027-01-02-aec-mermaid-panel-connections.md)', index_text)
        self.assertIn('[Open update record](2027-01-02-aec-mermaid-arrow-contrast.md)', index_text)
        for phrase in ('AEC-RULES-01', 'AEC-RULES-06', 'Mermaid delta', 'Graphify evidence',
                       'Hosted CI', 'NO_NEW_COMPONENTS', 'Next action', '```mermaid'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, record_text)
        for phrase in ('GSFI-05', 'Mermaid delta', 'Graphify-registry suite passed **144/144**',
                       'Hosted CI', 'NO_NEW_COMPONENTS', '```mermaid'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, graphify_record_text)
        setup_record=ROOT/'docs/architecture-updates/2027-01-01-aec-guided-skill-setup.md'
        setup_text=setup_record.read_text(encoding='utf-8')
        for phrase in ('core-developer-trio', 'core-skills', '19/19', 'Graphify', 'Hosted CI', '```mermaid'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, setup_text)
        setup_index_target='[Open update record](2027-01-01-aec-guided-skill-setup.md)'
        self.assertIn(setup_index_target,index_text)
        mermaid_text=mermaid_record.read_text(encoding='utf-8')
        for phrase in ('AEC-MERMAID-README-01', 'Mermaid delta', 'Graphify state/hash/query',
                       'Hosted CI', 'NO_NEW_COMPONENTS', 'Next action', '```mermaid'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, mermaid_text)
        split_text=split_record.read_text(encoding='utf-8')
        for phrase in ('AEC-DIAGRAM-03', '12 smaller panels', 'Mermaid delta',
                       'Graphify state/hash/query', 'Hosted CI', 'NO_NEW_COMPONENTS',
                       'Next action', '```mermaid'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, split_text)
        connection_text=connection_record.read_text(encoding="utf-8")
        for phrase in ('AEC-DIAGRAM-04', 'GitHub\'s Mermaid renderer', 'P3 --> P4 --> P5 --> P6',
                       'Mermaid delta', 'Graphify state/hash/query', 'Hosted CI',
                       'NO_NEW_COMPONENTS', 'Next action', '```mermaid'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, connection_text)
        contrast_text=contrast_record.read_text(encoding='utf-8')
        for phrase in ('AEC-DIAGRAM-05', 'white canvas', '#FFFFFF', '#2563EB',
                       'All 13 Mermaid panels', 'Mermaid delta', 'Graphify state/hash/query',
                       'Hosted CI', 'NO_NEW_COMPONENTS', 'Next action', '```mermaid'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, contrast_text)
        for owner, markdown in ((readme, readme_text), (parent, parent_text),
                                (index, index_text), (record, record_text),
                                (graphify_record, graphify_record_text), (setup_record, setup_text),
                                (mermaid_record, mermaid_text), (split_record, split_text),
                                (connection_record, connection_text), (contrast_record, contrast_text)):
            for target in re.findall(r'\[[^]]*\]\(([^)]+)\)', markdown):
                if target.startswith(('http:', 'https:', '#', 'mailto:')):
                    continue
                path=target.split('#',1)[0]
                if path:
                    self.assertTrue((owner.parent/path).exists(), f'{owner}: {target}')

    def test_readme_has_small_connected_mermaid_panels_and_complete_skill_map(self):
        readme=(ROOT/'README.md').read_text(encoding='utf-8')
        blocks=re.findall(r'(?ms)^```mermaid\s*\n(.*?)^```$',readme)
        self.assertEqual(len(blocks),13)
        for diagram_index,diagram in enumerate(blocks):
            style_statements=[line.strip() for line in diagram.splitlines()
                              if line.lstrip().startswith(('classDef ', 'class ', 'style '))]
            self.assertTrue(style_statements, f'diagram {diagram_index} has style statements')
            for statement in style_statements:
                with self.subTest(diagram=diagram_index,statement=statement):
                    self.assertTrue(statement.startswith(('classDef ', 'class ')),
                                    f'use standard class declarations: {statement}')
                    self.assertTrue(statement.endswith(';'),
                                    f'Mermaid class declaration needs an explicit terminator: {statement}')
            self.assertIn("fontSize: '18px'",diagram)
            node_count=len(re.findall(r'\b[A-Z][A-Z0-9_]*\s*\[',diagram))
            self.assertLessEqual(node_count,14, f'diagram {diagram_index} has {node_count} nodes')
            self.assertLessEqual(len(diagram),1200, f'diagram {diagram_index} is too large')
            self.assertIn("background: '#FFFFFF'", diagram,
                          f'diagram {diagram_index} must render on white in all host themes')
            self.assertIn("lineColor: '#2563EB'", diagram,
                          f'diagram {diagram_index} must use the shared bright-blue edge color')
            self.assertIn('linkStyle default stroke:#2563EB,stroke-width:2.5px;', diagram,
                          f'diagram {diagram_index} must explicitly style every connection')
            self.assertNotIn('linkStyle default stroke:#334155', diagram)

        before,connections,gate,route,work,closeout=blocks[:6]
        native='\n'.join(blocks[6:9])
        external='\n'.join(blocks[9:13])
        self.assertIn('BEFORE — broad summary',before)
        self.assertIn('AFTER — explicit AEC gates',before)
        self.assertIn('P3 --> P4',connections)
        self.assertIn('P4["4 Intent and SHARED_SHORTLIST"] --> P5',connections)
        self.assertIn('P5["5 Work mode"] --> P6',connections)
        self.assertIn('linkStyle default stroke:#2563EB,stroke-width:2.5px;',connections)
        for panel in range(7,14):
            with self.subTest(panel=panel):
                self.assertRegex(connections,rf'P{panel}\[".*?"\] --> P4')
        for style in ('classDef cGraph fill:#CCFBF1,stroke:#0F766E;',
                      'classDef cDecision fill:#FEF3C7,stroke:#A16207;',
                      'classDef cQA fill:#DCFCE7,stroke:#15803D;',
                      'classDef cClient fill:#FFEDD5,stroke:#C2410C;'):
            with self.subTest(style=style):
                self.assertIn(style,connections)
        self.assertIn('Graphify CLI and root registration available?',gate)
        self.assertIn('Bounded native refresh and requery',gate)
        self.assertIn('READY/CURRENT',gate)
        self.assertIn('Compact intent packet',route)
        self.assertIn('max 5',route)
        self.assertIn('Client activates a recommendation?',route)
        self.assertIn('max 3 workers',work)
        self.assertIn('test proposal',work)
        self.assertIn('Coordinator reconciles',work)
        self.assertIn('Refresh affected Graphify sources',closeout)
        self.assertIn('PARTIAL/BLOCKED',closeout)
        for diagram in blocks[6:]:
            self.assertIn('SHARED_SHORTLIST',diagram)
        self.assertIn('documentation',readme.lower())
        skills=(
            'aec-architecture','aec-career-profile','aec-context-efficiency','aec-desktop-bridge',
            'aec-dev-environment','aec-engineering-governance','aec-image-generation',
            'aec-implementation','aec-linux-diagnostics','aec-product-requirements',
            'aec-project-discovery','aec-quality-assurance','aec-release-readiness',
            'aec-security-performance','aec-skill-gap','aec-uiux-browser',
            'antislop','brainstorming','design-taste-frontend','diagnosing-superpowers',
            'dispatching-parallel-agents','executing-plans','finishing-a-development-branch',
            'mattpocock-diagnosing-bugs','ponytail','receiving-code-review',
            'requesting-code-review','subagent-driven-development','systematic-debugging',
            'test-driven-development','using-git-worktrees','using-superpowers',
            'verification-before-completion','writing-plans','writing-skills',
            'technical-writing-pro-max','readme-and-release-writer','prose-editor',
            'docs-humanizer','accuracy-verifier',
            'cli-hub-meta-skill','graphify','linkedin-profile-editor',
        )
        for skill in skills:
            with self.subTest(skill=skill):
                self.assertEqual(native.count(skill)+external.count(skill),1)
        self.assertEqual(len(skills),43)

    def test_aec_architecture_skill_has_task_specific_evidence_handoff(self):
        skill=(ROOT/'skills/aec-architecture/SKILL.md').read_text(encoding="utf-8").lower()
        self.assertIn('## aec architecture evidence handoff',skill)
        section=skill.split('## aec architecture evidence handoff',1)[1].split('\n## ',1)[0]
        for phrase in [
            '`architecture.md` as the current state',
            '`docs/architecture-updates/`',
            '`docs/architecture-updates/index.md`',
            'mermaid delta or why the flow is unchanged',
            'source pointers',
            'trust boundaries',
            'follow `core/engineering_rules.md`',
            'the coordinator owns tests and graphify closeout',
            'does not authorize commit, push, merge, or publish, including `main`',
        ]:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase,section)

    def test_aec_qa_skill_has_coordinator_verified_acceptance_packet(self):
        skill=(ROOT/'skills/aec-quality-assurance/SKILL.md').read_text(encoding="utf-8").lower()
        self.assertIn('## aec acceptance evidence handoff',skill)
        section=skill.split('## aec acceptance evidence handoff',1)[1].split('\n## ',1)[0]
        for phrase in [
            'follow `core/engineering_rules.md`',
            'worker test proposals are not test results',
            'route recommendations are not proof of live skill activation',
            'actual command, environment, expected and observed outcome, counts, exit code, and evidence pointer',
            'graphify status, hash, query, and freshness',
            'a pre-change graphify result cannot close acceptance',
            'hosted ci as `not run`',
            'rights/provenance impact',
            'the coordinator owns acceptance',
            'prepare a dependent task only after the current task passes',
        ]:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase,section)

    def test_each_project_profile_routes_to_existing_memory_sources(self):
        profiles={
            'minimal':('PROJECT.md','STATUS.md'),
            'standard':('docs/PROJECT_INDEX.md','docs/HANDOFF.md'),
            'enterprise':('docs/PROJECT_INDEX.md','docs/09-context/HANDOFF.md'),
        }
        for profile,paths in profiles.items():
            agents=T/profile/'AGENTS.md'
            self.assertTrue(agents.is_file(),f'{profile} must seed AGENTS.md')
            instructions=agents.read_text(encoding="utf-8")
            self.assertIn('<!-- AEC PROJECT MEMORY BEGIN -->',instructions,profile)
            self.assertIn('<!-- AEC PROJECT MEMORY END -->',instructions,profile)
            for relative in paths:
                self.assertTrue((T/profile/relative).is_file(),f'{profile}: {relative}')
                self.assertIn(relative,instructions,profile)
        memory_fields={
            'minimal':[(T/'minimal/PROJECT.md','User problem and desired outcome'),
                       (T/'minimal/PROJECT.md','Acceptance evidence'),
                       (T/'minimal/STATUS.md','Attempts and observations')],
            'standard':[(T/'standard/docs/PROJECT_INDEX.md','User problem and desired outcome'),
                        (T/'standard/docs/PROJECT_INDEX.md','Acceptance evidence'),
                        (T/'standard/docs/HANDOFF.md','Attempts and observations')],
            'enterprise':[(T/'enterprise/docs/PROJECT_INDEX.md','User problem and desired outcome'),
                          (T/'enterprise/docs/PROJECT_INDEX.md','Acceptance evidence'),
                          (T/'enterprise/docs/09-context/HANDOFF.md','Attempts and observations')],
        }
        for profile,fields in memory_fields.items():
            for path,field in fields:
                self.assertIn(field,path.read_text(encoding="utf-8"),profile)

    def test_project_task_state_templates_capture_compact_resume_fields(self):
        state_files={
            'minimal':T/'minimal/STATUS.md',
            'standard':T/'standard/docs/HANDOFF.md',
            'enterprise':T/'enterprise/docs/09-context/HANDOFF.md',
        }
        required_fields=[
            'desired outcome','acceptance evidence','task/dependency states',
            'approved decisions','graphify revision and focused query',
            'skills/models used','changed files','verification',
            'open issues/blockers','next action',
        ]
        for profile,path in state_files.items():
            with self.subTest(profile=profile):
                source=path.read_text(encoding="utf-8").lower()
                for field in required_fields:
                    self.assertIn(field,source)
                self.assertIn('attempts and observations',source)
                self.assertIn('raw tool logs',source)

    def test_closeout_status_is_compact_idempotent_and_evidence_linked(self):
        state_files=(
            T/'minimal/STATUS.md',
            T/'standard/docs/HANDOFF.md',
            T/'enterprise/docs/09-context/HANDOFF.md',
        )
        required_fields=(
            'task result', 'focused test outcome', 'graphify status/hash',
            'evidence pointer', 'blocker', 'next task',
        )
        for path in state_files:
            with self.subTest(path=path):
                source=path.read_text(encoding="utf-8").lower()
                for field in required_fields:
                    self.assertIn(field,source)
                self.assertIn('update its existing entry in place',source)
                self.assertIn('do not create duplicate task/status sections',source)

        for profile in ('minimal','standard','enterprise'):
            instructions=(T/profile/'AGENTS.md').read_text(encoding="utf-8").lower()
            self.assertIn('refresh only affected indexed graphify sources',instructions,profile)
            self.assertIn('leave the next task unprepared',instructions,profile)

        rules=(ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower()
        self.assertIn('update the existing task entry in place',rules)
        self.assertIn('graphify remains stale, blocked, pending, or quota-blocked',rules)
        self.assertIn('graphify readiness and query status use `ready` or `blocked`',rules)
        self.assertIn('leave the next task unprepared',rules)

    def test_resume_reloads_project_graph_and_validates_sources_without_trusting_memory(self):
        context=(ROOT/'core/CONTEXT_POLICY.md').read_text(encoding="utf-8").lower()
        rules=(ROOT/'core/ENGINEERING_RULES.md').read_text(encoding="utf-8").lower()
        for phrase in ['resume after compaction','re-query that project\'s current external graph',
                       'validate changed-file pointers','untrusted references']:
            self.assertIn(phrase,context)
        for phrase in ['selected project\'s existing','current graph',
                       'raw tool logs are not the default progress record',
                       'do not repeat the same failed attempt','does not prove that a client enforced']:
            self.assertIn(phrase,rules)
        for profile in ('minimal','standard','enterprise'):
            source=(T/profile/'AGENTS.md').read_text(encoding="utf-8").lower()
            self.assertIn("never substitute another project's graph",source,profile)

    def test_master_status_templates_route_to_detailed_handoff(self):
        handoffs={
            T/'standard/docs/MASTER_STATUS.md':'[HANDOFF.md](HANDOFF.md)',
            T/'enterprise/docs/06-planning/MASTER_STATUS.md':'[HANDOFF.md](../09-context/HANDOFF.md)',
        }
        for path,link in handoffs.items():
            with self.subTest(path=path):
                source=path.read_text(encoding="utf-8")
                self.assertIn(link,source)
                self.assertIn('task/dependency states',source.lower())
                self.assertIn('graphify revision',source.lower())
                self.assertIn('skills/models used',source.lower())
if __name__=='__main__':unittest.main(verbosity=2)

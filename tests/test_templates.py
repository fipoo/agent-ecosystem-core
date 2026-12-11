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
            text=p.read_text()
            self.assertRegex(text,r'(?m)^# .+',str(p))
            self.assertGreater(len(text.strip()),40,str(p))
    def test_markdown_relative_links_resolve(self):
        broken=[]
        for p in T.rglob('*.md'):
            for target in re.findall(r'\[[^]]*\]\(([^)]+)\)',p.read_text()):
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
        prd=(T/'standard/docs/PRD.md').read_text().lower()
        sections=['document control','executive summary','original product concept','vision','problem statement','business objectives','product objectives','target users','personas','user needs','pain points','user journeys','value proposition','solution','principles','functional requirements','feature specifications','prioritization','business rules','user stories','acceptance criteria','non-functional requirements','ux','accessibility','security','privacy','performance','reliability','scalability','compatibility','integration','data requirements','analytics','observability','dependencies','constraints','assumptions','scope','risks','success metrics','release strategy','milestones','traceability','open questions','proposed improvements','rejected alternatives','approval and change history']
        self.assertEqual([x for x in sections if x not in prd],[])
        srs=(T/'standard/docs/SRS.md').read_text().lower()
        sections2=['purpose','system scope','definitions','system context','actors','operating environment','functional requirements','non-functional requirements','external interfaces','api requirements','data requirements','business rules','state transitions','error handling','security','privacy','performance','reliability','compatibility','constraints','acceptance criteria','verification','traceability']
        self.assertEqual([x for x in sections2 if x not in srs],[])
    def test_bundled_skill_manifests_have_required_format_and_scope_fields(self):
        manifest=json.loads((ROOT/'manifest.json').read_text())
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
            text=p.read_text()
            self.assertTrue(text.startswith('---\nname: '),str(p))
            fields=['description:']
            if p.parent.name.startswith('aec-'):
                fields += ['## Activation conditions','## Required inputs','## Scope','## Procedure','## Expected outputs','## Quality criteria and verification','## Failure handling','## Context loading restrictions']
            else:
                fields += ['\n# ']
            for field in fields:
                self.assertIn(field,text,str(p))
    def test_implementation_skill_uses_root_cause_debugging_and_final_verification(self):
        text=(ROOT/'skills/aec-implementation/SKILL.md').read_text()
        for phrase in ['reproduce the failure before editing','earliest point where actual behavior diverges','one falsifiable root-cause hypothesis at a time','against the final changed files','do not present a speculative patch as root-cause repair']:
            self.assertIn(phrase,text.lower())
    def test_desktop_skill_checks_target_app_accessibility_and_fallback(self):
        text=(ROOT/'skills/aec-desktop-bridge/SKILL.md').read_text().lower()
        for phrase in ['scoped accessibility tree for the target app or window',
                       'empty or truncated tree',
                       'app-specific limitation',
                       "prefer the app's own test suite",
                       'record the target, node count, truncation state, and fallback']:
            self.assertIn(phrase,text)
    def test_qa_skill_defines_evidence_led_skill_activation_review(self):
        text=(ROOT/'skills/aec-quality-assurance/SKILL.md').read_text().lower()
        for phrase in ['aec skill review','skill routing/activation evaluation','## skill review and activation checks','casual/implicit phrasing','unrelated negative control','false activations and missed activations','mark live activation blocked','label it self-review']:
            self.assertIn(phrase.lower(),text)
    def test_skill_order_is_dynamic_per_task_not_persistently_ranked(self):
        text=(ROOT/'core/ENGINEERING_RULES.md').read_text().lower()
        for phrase in ['re-evaluate skill selection and order for each prompt',
                       'order applicable skills by governing instructions and required workflow dependencies',
                       'do not use a fixed global skill ranking',
                       'or change installation order, links, or skill files to represent per-prompt priority']:
            self.assertIn(phrase,text)
    def test_project_context_preflight_and_memory_habit_is_documented(self):
        rules=(ROOT/'core/ENGINEERING_RULES.md').read_text().lower()
        for phrase in ['before substantial code work','context packet','task-critical unknowns',
                       'canonical project memory','revalidate it against current sources']:
            self.assertIn(phrase,rules)
        discovery=(ROOT/'skills/aec-project-discovery/SKILL.md').read_text().lower()
        for phrase in ['before code changes','project memory','revalidate','acceptance/verification evidence']:
            self.assertIn(phrase,discovery)

    def test_focused_memory_loop_bootstraps_context_and_avoids_repeated_work(self):
        rules=(ROOT/'core/ENGINEERING_RULES.md').read_text().lower()
        discovery=(ROOT/'skills/aec-project-discovery/SKILL.md').read_text().lower()
        managed=(ROOT/'templates/minimal/AGENTS.md').read_text().lower()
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

    def test_graphify_is_installed_from_official_source_when_required_and_missing(self):
        sources=[
            (ROOT/'core/ENGINEERING_RULES.md').read_text().lower(),
            (ROOT/'core/PROJECT_DISCOVERY.md').read_text().lower(),
            (ROOT/'skills/aec-project-discovery/SKILL.md').read_text().lower(),
            (ROOT/'templates/minimal/AGENTS.md').read_text().lower(),
            (ROOT/'templates/standard/AGENTS.md').read_text().lower(),
            (ROOT/'templates/enterprise/AGENTS.md').read_text().lower(),
        ]
        for source in sources:
            for phrase in ['graphify cli','active-client skill','graphify-labs/graphify',
                           'uv tool install graphifyy','graphify install --platform codex',
                           'never use `graphify install --project`',
                           'bare `graphify install`','defaults to claude code',
                           'application dependency','lightweight']:
                self.assertIn(phrase,source)
            self.assertIn('network',source)
            self.assertIn('permissions',source)
        discovery=sources[2]
        for phrase in ['no graph','corpus warning','scope-choice']:
            self.assertIn(phrase,discovery)

    def test_graphify_store_stays_in_aec_data_and_project_rules_remain_canonical(self):
        policy_sources=[
            (ROOT/'core/ENGINEERING_RULES.md').read_text(),
            (ROOT/'core/PROJECT_DISCOVERY.md').read_text(),
            (ROOT/'skills/aec-project-discovery/SKILL.md').read_text(),
            (ROOT/'templates/minimal/AGENTS.md').read_text(),
            (ROOT/'templates/standard/AGENTS.md').read_text(),
            (ROOT/'templates/enterprise/AGENTS.md').read_text(),
        ]
        for source in policy_sources:
            for phrase in ['~/.local/share/ai-engineering/graphs',
                           'project-key','external graph workspace',
                           'outside the product repository',
                           'project-specific instructions remain authoritative',
                           'graphify install --platform codex']:
                self.assertIn(phrase,source.lower())
        for source in policy_sources[:3]:
            self.assertIn('graphify query',source.lower())
            self.assertIn('--graph',source.lower())
        for source in policy_sources[3:]:
            self.assertIn('agents.md',source.lower())
            self.assertIn('claude.md',source.lower())

    def test_feature_and_schema_changes_refresh_or_create_external_graph_safely(self):
        sources=[
            (ROOT/'core/ENGINEERING_RULES.md').read_text().lower(),
            (ROOT/'core/PROJECT_DISCOVERY.md').read_text().lower(),
            (ROOT/'skills/aec-project-discovery/SKILL.md').read_text().lower(),
            (ROOT/'templates/minimal/AGENTS.md').read_text().lower(),
            (ROOT/'templates/standard/AGENTS.md').read_text().lower(),
            (ROOT/'templates/enterprise/AGENTS.md').read_text().lower(),
        ]
        for source in sources:
            for phrase in ['feature or schema change','create the graph in external aec storage',
                           'only affected indexed sources','exclude secrets and sensitive files',
                           'without authorization']:
                self.assertIn(phrase,source)

    def test_each_project_profile_routes_to_existing_memory_sources(self):
        profiles={
            'minimal':('PROJECT.md','STATUS.md'),
            'standard':('docs/PROJECT_INDEX.md','docs/HANDOFF.md'),
            'enterprise':('docs/PROJECT_INDEX.md','docs/09-context/HANDOFF.md'),
        }
        for profile,paths in profiles.items():
            agents=T/profile/'AGENTS.md'
            self.assertTrue(agents.is_file(),f'{profile} must seed AGENTS.md')
            instructions=agents.read_text()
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
                self.assertIn(field,path.read_text(),profile)
if __name__=='__main__':unittest.main(verbosity=2)

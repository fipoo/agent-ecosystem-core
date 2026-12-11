"""Criterion-based AEC quality assessment with evidence validation.

The scorer deliberately separates reproducible checks from semantic review. A
legacy v1 assessment remains readable for migration, but its claimed points are
never accepted as formal evidence.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

WEIGHTS = {
    'product_concept_alignment': 15, 'functional_correctness': 15,
    'architecture_consistency': 10, 'maintainability': 10, 'ui_ux_quality': 10,
    'automated_testing': 10, 'security': 10, 'performance': 5,
    'regression_prevention': 5, 'documentation_accuracy': 5,
    'verification_evidence': 5,
}
GATES = ('broken_mandatory_functionality', 'failed_mandatory_acceptance',
         'critical_security_findings', 'fabricated_evidence',
         'unapproved_destructive_changes', 'significant_regression',
         'unverified_mandatory_deliverables')

# Stable criterion IDs and allocations preserve the approved dimension weights.
# Mapping links criteria to existing requirement IDs/capability groups; this does
# not add rows to the 585-row registry.
CRITERIA = {
 'product_concept_alignment': [('PCA-01', 5, 'semantic', 'Concept preservation and approval boundaries', 'AEC-R0114', 'Engineering skill activation'), ('PCA-02', 5, 'semantic', 'User, problem and journey coverage', 'AEC-R0196', 'New project onboarding'), ('PCA-03', 5, 'semantic', 'Measurable scope and acceptance criteria', 'AEC-R0201', 'PRD and SRS generation')],
 'functional_correctness': [('FC-01', 5, 'deterministic', 'AEC CLI behavior and exit codes', 'AEC-R0078', 'Global installation'), ('FC-02', 5, 'deterministic', 'Representative project behavior', 'AEC-R0342', 'Implementation governance'), ('FC-03', 5, 'semantic', 'Global CLI and IDE activation behavior', 'AEC-R0088', 'Agent integration')],
 'architecture_consistency': [('AC-01', 4, 'semantic', 'Requirements-to-architecture fit', 'AEC-R0326', 'Architecture engineering'), ('AC-02', 3, 'semantic', 'Alternatives, tradeoffs and decisions', 'AEC-R0198', 'Architecture engineering'), ('AC-03', 3, 'semantic', 'Boundaries, data flow and failure handling', 'AEC-R0329', 'Architecture engineering')],
 'maintainability': [('MA-01', 4, 'semantic', 'Module boundaries and readability', 'AEC-R0342', 'Implementation governance'), ('MA-02', 3, 'semantic', 'Error handling and dependency boundaries', 'AEC-R0078', 'Global installation'), ('MA-03', 3, 'deterministic', 'CLI maintainability regression suite', 'AEC-R0047', 'Global installation')],
 'ui_ux_quality': [('UX-01', 3, 'semantic', 'Visual hierarchy and interaction states', 'AEC-R0360', 'UI/UX and browser verification'), ('UX-02', 3, 'deterministic', 'Browser interaction and responsive assertions', 'AEC-R0374', 'UI/UX and browser verification'), ('UX-03', 2, 'deterministic', 'Accessibility DOM and keyboard contract assertions', 'AEC-R0375', 'UI/UX and browser verification'), ('UX-04', 2, 'deterministic', 'Browser console and network inspection', 'AEC-R0371', 'UI/UX and browser verification')],
 'automated_testing': [('AT-01', 4, 'deterministic', 'Behavioral suite exit and assertions', 'AEC-R0382', 'Quality assurance'), ('AT-02', 3, 'deterministic', 'Integration and acceptance assertions', 'AEC-R0383', 'Quality assurance'), ('AT-03', 3, 'semantic', 'Negative tests target meaningful failure modes', 'AEC-R0384', 'Quality assurance')],
 'security': [('SE-01', 4, 'semantic', 'Security boundaries and secret handling', 'AEC-R0326', 'Architecture engineering'), ('SE-02', 3, 'deterministic', 'Dependency advisory and secret scan outcomes', 'AEC-R0395', 'Security and performance'), ('SE-03', 3, 'deterministic', 'Security boundary regression outcomes', 'AEC-R0399', 'Security and performance')],
 'performance': [('PE-01', 3, 'deterministic', 'Representative operation measurement', 'AEC-R0387', 'Quality assurance'), ('PE-02', 2, 'semantic', 'Resource profile and overhead suitability', 'AEC-R0329', 'Architecture engineering')],
 'regression_prevention': [('RP-01', 3, 'deterministic', 'Regression suite remains green', 'AEC-R0317', 'PRD and SRS generation'), ('RP-02', 2, 'deterministic', 'Backup, rollback and dry-run restoration', 'AEC-R0066', 'Configuration safety')],
 'documentation_accuracy': [('DA-01', 3, 'semantic', 'Requirements, architecture and implementation agree', 'AEC-R0319', 'PRD and SRS generation'), ('DA-02', 2, 'semantic', 'Operational instructions match observed behavior', 'AEC-R0470', 'Reporting and acceptance')],
 'verification_evidence': [('VE-01', 3, 'deterministic', 'Evidence metadata and registry integrity', 'AEC-R0389', 'Quality assurance'), ('VE-02', 2, 'semantic', 'Evidence is sufficient and limitations disclosed', 'AEC-R0424', 'Reporting and acceptance')],
}

def _contained_files(refs, root):
    if not isinstance(refs, list) or not refs:
        return [], False
    root = Path(root).resolve(); checked = []
    for ref in refs:
        if not isinstance(ref, str) or not ref.strip() or Path(ref).is_absolute():
            return checked, False
        p = (root / ref).resolve()
        try: p.relative_to(root)
        except ValueError: return checked, False
        if not p.is_file() or p.stat().st_size == 0: return checked, False
        checked.append((ref, p))
    return checked, True

def _fingerprints(paths):
    return {str(p): sha256(p.read_bytes()).hexdigest() for p in paths}

def _execution_metadata(files):
    """Extract an actual recorded process result from a structured artifact."""
    for _, path in files:
        text = path.read_text(errors='replace')
        try:
            whole=json.loads(text)
            if isinstance(whole,dict) and {'command','exit_code','actual','timestamp'} <= whole.keys(): return whole
        except (ValueError,TypeError): pass
        for line in text.splitlines():
            candidate = line.split('execution_metadata:',1)[1].strip() if 'execution_metadata:' in line else line.strip()
            if not candidate.startswith('{'): continue
            try: data=json.loads(candidate)
            except (ValueError,TypeError): continue
            if isinstance(data,dict) and {'command','exit_code','actual','timestamp'} <= data.keys(): return data
    return None

def fingerprint_evidence(refs, evidence_root):
    """Capture current file digests for a criterion evidence list."""
    files, valid = _contained_files(refs, evidence_root)
    if not valid: raise ValueError('evidence files must be nonempty and contained by the evidence root')
    return _fingerprints([p for _, p in files])

def delivery_metrics(registry, root):
    reqs=registry.get('requirements',[]) if isinstance(registry,dict) else []
    applicable=[q for q in reqs if isinstance(q,dict) and q.get('status')!='NOT_APPLICABLE']
    verified=sum(q.get('status')=='VERIFIED' for q in applicable)
    implemented=sum(q.get('status') in {'VERIFIED','IMPLEMENTED'} for q in applicable)
    readiness=None; readiness_groups=None
    matrix=Path(root)/'reports/CAPABILITY_VERIFICATION_MATRIX.md'
    if matrix.is_file():
        weights={'PASS':1.0,'PARTIAL':0.5,'FAIL':0.0,'BLOCKED':0.0}; points=0.0; n=0
        for line in matrix.read_text(errors='replace').splitlines():
            if not line.startswith('|'): continue
            cells=[x.strip() for x in line.strip('|').split('|')]
            if len(cells)>=3 and cells[2] in weights:
                points+=weights[cells[2]]; n+=1
        if n: readiness=round(100*points/n,1); readiness_groups=n
    return {'implementation_coverage':round(100*implemented/len(applicable),1) if applicable else 0,
            'implementation_covered':implemented,'applicable_requirements':len(applicable),
            'verified_requirement_coverage':round(100*verified/len(applicable),1) if applicable else 0,
            'verified_requirements':verified,'operational_capability_readiness':readiness,
            'capability_groups':readiness_groups}

def validate_registry(registry):
    errors = []
    reqs = registry.get('requirements') if isinstance(registry, dict) else None
    if not isinstance(reqs, list) or not reqs: return ['requirement registry is missing or empty']
    ids = set()
    for i, q in enumerate(reqs):
        if not isinstance(q, dict): errors.append(f'requirement[{i}] is not an object'); continue
        rid, status = q.get('id'), q.get('status')
        if not isinstance(rid, str) or not __import__('re').fullmatch(r'AEC-R[0-9]{4}', rid) or rid in ids: errors.append(f'requirement[{i}] has missing, malformed, or duplicate id')
        ids.add(rid)
        if not isinstance(q.get('mandatory', True), bool): errors.append(f'{rid}: mandatory must be boolean')
        mandatory = q.get('mandatory', True)
        if status == 'NOT_APPLICABLE':
            rationale = q.get('not_applicable_reason')
            if not isinstance(rationale, str) or len(rationale.strip()) < 20:
                errors.append(f'{rid}: NOT_APPLICABLE requires a specific rationale')
            if mandatory and q.get('applicability_approved') is not True:
                errors.append(f'{rid}: mandatory NOT_APPLICABLE requires explicit applicability approval')
        elif mandatory and status not in {'VERIFIED','FAILED','BLOCKED','PENDING','IN_PROGRESS','IMPLEMENTED'}:
            errors.append(f'{rid}: invalid mandatory status {status!r}')
        if status == 'VERIFIED':
            if not all(isinstance(q.get(k), str) and q[k].strip() for k in ('evidence','verification_command','verification_timestamp','actual_result')):
                errors.append(f'{rid}: VERIFIED status has malformed verification metadata')
            if q.get('exit_code') not in (None, 0): errors.append(f'{rid}: VERIFIED status has unsuccessful exit code')
        if status not in {'PENDING','IN_PROGRESS','IMPLEMENTED','VERIFIED','FAILED','BLOCKED','NOT_APPLICABLE'}:
            errors.append(f'{rid}: unknown requirement status {status!r}')
    indexed={q.get('id'):q for q in reqs if isinstance(q,dict)}
    for rows in CRITERIA.values():
        for _,_,_,_,rid,cap in rows:
            q=indexed.get(rid)
            if q is None: errors.append(f'quality criterion mapping references missing requirement {rid}')
            elif q.get('operational_capability_group')!=cap:
                errors.append(f'quality criterion mapping capability mismatch for {rid}: expected {cap!r}')
    return errors

def _verify_criterion(c, root):
    """Validate metadata, digests and deterministic evidence claims."""
    ev = c.get('verification')
    if not isinstance(ev, dict): return 'NOT_RUN', 0.0, 'missing verification object', []
    status = ev.get('status')
    if status not in {'PASSED','FAILED','BLOCKED','NOT_RUN','NOT_APPLICABLE'}:
        return 'INVALID', 0.0, 'unknown verification status', []
    if status in {'BLOCKED','NOT_RUN'}:
        reason = ev.get('limitation')
        return status, 0.0, reason if isinstance(reason,str) and reason.strip() else f'criterion {status.lower()}', []
    if status == 'NOT_APPLICABLE':
        rationale = ev.get('applicability_rationale')
        if not isinstance(rationale, str) or len(rationale.strip()) < 20: return 'INVALID', 0.0, 'N/A needs a specific applicability rationale', []
        return 'NOT_APPLICABLE', 0.0, rationale, []
    files, valid = _contained_files(ev.get('evidence_files'), root)
    if not valid: return 'INVALID', 0.0, 'missing, empty, or out-of-root evidence file', []
    actual = _fingerprints([p for _, p in files])
    recorded = ev.get('evidence_sha256')
    if not isinstance(recorded, dict) or recorded != actual:
        return 'STALE', 0.0, 'evidence content changed since assessment; reassessment required', [r for r,_ in files]
    impl, impl_valid = _contained_files(ev.get('implementation_files'), root)
    if not impl_valid:
        return 'INVALID', 0.0, 'implementation_files must identify nonempty in-root source artifacts', [r for r,_ in files]
    impl_hashes = _fingerprints([p for _,p in impl])
    if ev.get('implementation_sha256') != impl_hashes:
        return 'STALE', 0.0, 'implementation changed since assessment; affected criterion requires reassessment', [r for r,_ in files]
    if not isinstance(ev.get('expected'), str) or not ev['expected'].strip() or not isinstance(ev.get('actual'), str) or not ev['actual'].strip():
        return 'INVALID', 0.0, 'expected and actual outcomes are required', [r for r,_ in files]
    if not isinstance(ev.get('verified_at'), str) or not ev['verified_at'].strip():
        return 'INVALID', 0.0, 'verification timestamp is required', [r for r,_ in files]
    try: datetime.fromisoformat(ev['verified_at'].replace('Z', '+00:00'))
    except ValueError: return 'INVALID', 0.0, 'verification timestamp must be ISO-8601', [r for r,_ in files]
    if not isinstance(ev.get('command'), str) or not ev['command'].strip():
        return 'INVALID', 0.0, 'verification command is required', [r for r,_ in files]
    if ev.get('exit_code') != 0 or status != 'PASSED': return status, 0.0, 'verification did not pass with exit code 0', [r for r,_ in files]
    if c.get('method') == 'deterministic':
        execution = _execution_metadata(files)
        if not execution or execution.get('command') != ev.get('command') or execution.get('exit_code') != 0:
            return 'INVALID', 0.0, 'structured evidence does not confirm the declared command and zero exit code', [r for r,_ in files]
        assertions = ev.get('assertions')
        if not isinstance(assertions, list) or not assertions or any(not isinstance(a,dict) or a.get('passed') is not True or not a.get('name') or not a.get('actual') for a in assertions):
            return 'INVALID', 0.0, 'deterministic evidence requires named passing assertions', [r for r,_ in files]
        content = {ref:p.read_text(errors='replace') for ref,p in files}
        for a in assertions:
            ref, needle = a.get('evidence_file'), a.get('evidence_contains')
            if ref not in content or not isinstance(needle,str) or not needle or needle not in content[ref]:
                return 'INVALID', 0.0, f"assertion {a.get('name')} is not demonstrated by evidence content", [r for r,_ in files]
    else:
        rationale = c.get('justification')
        if not isinstance(rationale, str) or len(rationale.strip()) < 30:
            return 'INVALID', 0.0, 'semantic review requires explicit scoring justification', [r for r,_ in files]
        if not isinstance(c.get('reviewer'), str) or not c['reviewer'].strip() or c.get('review_mode') not in {'independent','self_review'}:
            return 'INVALID', 0.0, 'semantic review requires reviewer identity and independence disclosure', [r for r,_ in files]
    points = c.get('earned_points')
    try: points = float(points)
    except (TypeError, ValueError): return 'INVALID', 0.0, 'earned_points must be numeric', [r for r,_ in files]
    if not isfinite(points) or points < 0 or points > c.get('max_points', 0): return 'INVALID', 0.0, 'earned_points outside criterion allocation', [r for r,_ in files]
    return 'PASSED', points, c.get('justification') or ev['actual'], [r for r,_ in files]

def _legacy_to_criteria(data):
    """Validated v1 adapter: it preserves claims for display but awards no points."""
    return {'schema_version': 2, 'target': data.get('target', 90), 'gates': data.get('gates', {}),
            'criteria': [], 'migration': {'from_schema_version': 1, 'legacy_dimension_claims': data.get('dimensions', {}),
             'note': 'Legacy dimension totals are unverified claims; review and migrate criterion evidence before formal scoring.'}}

def migrate_v1(data):
    """Build a safe v2 skeleton. Legacy points are retained only as history."""
    if not isinstance(data,dict) or not isinstance(data.get('dimensions'),dict): raise ValueError('legacy assessment must contain a dimensions object')
    unknown=set(data['dimensions'])-set(WEIGHTS)
    if unknown: raise ValueError('legacy assessment has unknown dimensions: '+', '.join(sorted(unknown)))
    for name,item in data['dimensions'].items():
        if not isinstance(item,dict): raise ValueError(f'legacy dimension {name} must be an object')
        try: points=float(item.get('points',0))
        except (TypeError,ValueError): raise ValueError(f'legacy dimension {name} points must be numeric') from None
        if not isfinite(points) or points<0 or points>WEIGHTS[name]: raise ValueError(f'legacy dimension {name} points out of range')
    gates=data.get('gates')
    if not isinstance(gates,dict) or set(gates)!=set(GATES) or any(not isinstance(v,bool) for v in gates.values()):
        raise ValueError('legacy assessment requires every known boolean gate before migration')
    try: target=float(data.get('target',90))
    except (TypeError,ValueError): raise ValueError('legacy target must be numeric') from None
    if not isfinite(target) or target<90 or target>100: raise ValueError('legacy assessment target must be between 90 and 100')
    old = data['dimensions']
    return {'schema_version':2,'target':target,
            'previous_dimensions':{k:v.get('points') for k,v in old.items() if isinstance(v,dict)},
            'review_mode':'self_review','gates':gates,
            'source':'installation/quality-assessment.json','criteria':[],
            'migration':{'from_schema_version':1,'migrated_at':datetime.now(timezone.utc).isoformat(),
                         'note':'No legacy points were carried forward; each criterion needs current structured verification.'}}

def refresh_assessment(data, evidence_root):
    """Refresh changed digests and queue only affected criteria for reassessment."""
    if not isinstance(data,dict) or data.get('schema_version')!=2 or not isinstance(data.get('criteria'),list):
        raise ValueError('quality --refresh requires a schema version 2 assessment')
    updated=json.loads(json.dumps(data)); changed=[]; root=Path(evidence_root)
    for c in updated['criteria']:
        if not isinstance(c,dict) or not isinstance(c.get('verification'),dict): continue
        ev=c['verification']; status=ev.get('status')
        if status in {'BLOCKED','NOT_RUN','NOT_APPLICABLE'}: continue
        refs=ev.get('evidence_files'); impl=ev.get('implementation_files')
        try:
            evidence_hashes=fingerprint_evidence(refs,root)
            implementation_hashes=fingerprint_evidence(impl,root)
        except (ValueError,OSError):
            continue
        evidence_changed=ev.get('evidence_sha256')!=evidence_hashes
        implementation_changed=ev.get('implementation_sha256')!=implementation_hashes
        if evidence_changed or implementation_changed:
            c['previous_earned_points']=c.get('earned_points',0)
            c['earned_points']=0
            ev['status']='NOT_RUN'; ev['exit_code']=None
            ev['limitation']='Evidence or implementation changed; rerun deterministic verification or repeat semantic review.'
            ev['evidence_sha256']=evidence_hashes; ev['implementation_sha256']=implementation_hashes
            ev['verified_at']=datetime.now(timezone.utc).isoformat()
            changed.append(c.get('id','unknown'))
    updated['last_refresh']={'timestamp':datetime.now(timezone.utc).isoformat(),'affected_criteria':changed,
                             'reason':'Changed evidence/source fingerprints require reassessment; no points were carried forward.'}
    return updated

def calculate(data, registry=None, evidence_root=None):
    """Return reproducible criterion and dimension scores, retaining v1 read compatibility."""
    root = Path(evidence_root) if evidence_root is not None else Path(__file__).resolve().parent.parent
    if not isinstance(data, dict): raise ValueError('assessment must be a JSON object')
    if data.get('schema_version', 1) < 2: data = _legacy_to_criteria(data)
    if 'previous_dimensions' in data and not isinstance(data['previous_dimensions'],dict): raise ValueError('previous_dimensions must be an object')
    criteria = data.get('criteria')
    if not isinstance(criteria, list): raise ValueError('assessment criteria must be an array')
    by_id = {c.get('id'):c for c in criteria if isinstance(c,dict)}
    if len(by_id) != len(criteria): raise ValueError('criteria must be objects with unique IDs')
    known = {row[0] for rows in CRITERIA.values() for row in rows}
    if set(by_id) - known: raise ValueError('assessment contains unknown criterion IDs')
    dims = {}; total = 0.0
    for name, weight in WEIGHTS.items():
        rows = []
        for cid, maximum, method, expected, reqid, cap in CRITERIA[name]:
            c = by_id.get(cid)
            if c is None:
                result, points, reason, refs = 'NOT_RUN', 0.0, 'criterion assessment missing', []
            else:
                if c.get('dimension') != name or c.get('method') != method or c.get('max_points') != maximum:
                    result, points, reason, refs = 'INVALID', 0.0, 'criterion definition does not match approved rubric', []
                else: result, points, reason, refs = _verify_criterion(c, root)
            rows.append({'id':cid,'max_points':maximum,'method':method,'expected_behavior':expected,
                         'required_evidence':('command, zero exit, named assertions whose text is present in fresh evidence, implementation digest' if method=='deterministic' else 'fresh artifact and implementation digests, written justification, named reviewer and independence mode'),
                         'pass_condition':'PASSED, current fingerprints, valid outcome metadata, and points within allocation',
                         'failure_condition':'failed/missing/malformed/stale evidence earns zero; N/A requires a specific rationale',
                         'applicability':'Applicable to AEC framework or the relevant demonstration; exclusion requires criterion-level rationale',
                         'requirement_id':reqid,'capability_group':cap,'result':result,'earned_points':points,
                         'reason':reason,'evidence_files':refs})
        earned = sum(r['earned_points'] for r in rows); total += earned
        dims[name] = {'maximum':weight,'previous_points':data.get('previous_dimensions',{}).get(name),
                      'earned_points':round(earned,2),'criteria':rows}
    target = data.get('target',90)
    try: target=float(target)
    except (ValueError,TypeError): raise ValueError('target must be numeric') from None
    if not isfinite(target) or target < 90 or target > 100: raise ValueError('formal quality target must be between 90 and 100')
    gate_data = data.get('gates')
    if not isinstance(gate_data,dict): gate_data={}
    missing = sorted(set(GATES)-set(gate_data)); unknown = sorted(set(gate_data)-set(GATES))
    gate_errors = [f'missing gate state: {g}' for g in missing] + [f'unknown gate state: {g}' for g in unknown]
    gate_errors += [f'invalid gate state: {g}' for g in GATES if g in gate_data and not isinstance(gate_data[g],bool)]
    registry_errors = validate_registry(registry)
    if registry is None: registry_errors.append('requirement registry was not supplied')
    incomplete = []
    failed_mandatory = []
    if isinstance(registry,dict) and isinstance(registry.get('requirements'),list):
        incomplete=[q.get('id','?') for q in registry['requirements'] if isinstance(q,dict) and q.get('mandatory',True) and q.get('status')!='VERIFIED' and not (q.get('status')=='NOT_APPLICABLE' and q.get('applicability_approved') is True)]
        failed_mandatory=[q.get('id','?') for q in registry['requirements'] if isinstance(q,dict) and q.get('mandatory',True) and q.get('status')=='FAILED']
    failed = [g for g in GATES if gate_data.get(g) is not False]
    if incomplete and 'unverified_mandatory_deliverables' not in failed: failed.append('unverified_mandatory_deliverables')
    if failed_mandatory and 'broken_mandatory_functionality' not in failed: failed.append('broken_mandatory_functionality')
    failed_functional_criteria=[c['id'] for c in dims['functional_correctness']['criteria'] if c['result']=='FAILED']
    if failed_functional_criteria and 'broken_mandatory_functionality' not in failed: failed.append('broken_mandatory_functionality')
    security_findings=data.get('security_findings',[])
    if not isinstance(security_findings,list):
        gate_errors.append('security_findings must be an array'); security_findings=[{'severity':'CRITICAL','status':'UNRESOLVED'}]
    if any(not isinstance(x,dict) or not isinstance(x.get('severity'),str) or not isinstance(x.get('status'),str) for x in security_findings):
        gate_errors.append('security finding metadata is malformed')
        security_findings=[{'severity':'CRITICAL','status':'UNRESOLVED'}]
    critical=[x for x in security_findings if isinstance(x,dict) and str(x.get('severity','')).upper()=='CRITICAL' and x.get('status')!='RESOLVED']
    if critical and 'critical_security_findings' not in failed: failed.append('critical_security_findings')
    if registry_errors: failed.append('invalid_requirement_registry')
    if gate_errors: failed.append('invalid_gate_states')
    stale = [r['id'] for d in dims.values() for r in d['criteria'] if r['result']=='STALE']
    passed_all = all(r['result'] in {'PASSED','NOT_APPLICABLE'} for d in dims.values() for r in d['criteria'])
    accepted = total >= target and not failed and not stale and passed_all
    return {'schema_version':2,'score':round(total,2),'raw_points':round(total,2),'target':target,
            'accepted':accepted,'failed_gates':failed,'gate_errors':gate_errors,
            'registry_errors':registry_errors,'incomplete_mandatory_requirements':incomplete,
            'failed_mandatory_requirements':failed_mandatory,'failed_functional_criteria':failed_functional_criteria,
            'critical_security_findings':critical,
            'stale_criteria':stale,'dimensions':dims,
            'delivery_metrics':delivery_metrics(registry,root),
            'assessment_source':data.get('source','installation/quality-assessment.json'),
            'review_mode':data.get('review_mode','self_review')}

def render_report(result, previous_score=None):
    """Render criterion-level quality history without changing evidence or points."""
    old = previous_score if isinstance(previous_score,(int,float)) else None
    delta = result['score'] - old if old is not None else None
    lines=['# Quality Report','',
           f"Evidence-based engineering quality: **{result['score']:.2f}/100** (minimum target {result['target']:.0f}); acceptance **{'PASS' if result['accepted'] else 'INCOMPLETE'}**.",
           f"Previous score: {old if old is not None else 'not recorded'}; current score: {result['score']:.2f}; change: {f'{delta:+.2f}' if delta is not None else 'not comparable'}.",
           f"Assessment mode: `{result.get('review_mode','self_review')}`. Semantic criteria are agent self-review, not independent review.",
           '', '## Dimension scores','', '| Dimension | Max | Previous | Current | Gain | Criterion results | Evidence / deductions |','|---|---:|---:|---:|---:|---|---|']
    for name,row in result['dimensions'].items():
        prev=row.get('previous_points'); gain=(row['earned_points']-prev) if isinstance(prev,(int,float)) else None
        statuses=', '.join(f"{c['id']} {c['result']} {c['earned_points']:g}/{c['max_points']}" for c in row['criteria'])
        refs=sorted({f for c in row['criteria'] for f in c['evidence_files']})
        reasons='; '.join(f"{c['id']}: {c['reason']}" for c in row['criteria'] if c['result']!='PASSED')
        sources=', '.join(f'`{x}`' for x in refs) or 'none'
        if reasons: sources += '; deductions: '+reasons
        lines.append(f"| {name.replace('_',' ').title()} | {row['maximum']} | {prev if prev is not None else '—'} | {row['earned_points']:g} | {f'{gain:+g}' if gain is not None else '—'} | {statuses} | {sources} |")
    lines += ['', '## Acceptance and evidence status','',
              f"- Failed gates: {', '.join(result['failed_gates']) or 'none'}.",
              f"- Gate schema errors: {', '.join(result['gate_errors']) or 'none'}.",
              f"- Invalid registry entries: {len(result['registry_errors'])}; incomplete mandatory requirements: {len(result.get('incomplete_mandatory_requirements',[]))}.",
              f"- Stale criteria: {', '.join(result['stale_criteria']) or 'none'}.",
              '- Deterministic checks establish only the recorded behaviors; semantic judgments are self-reviewed in this session.',
              '- No score gain is inferred from test count or evidence-file presence alone.',
              '', '## Separate delivery metrics','',
              (f"- Implementation coverage: {result['delivery_metrics']['implementation_covered']}/{result['delivery_metrics']['applicable_requirements']} ({result['delivery_metrics']['implementation_coverage']}%)."),
              (f"- Verified requirement coverage: {result['delivery_metrics']['verified_requirements']}/{result['delivery_metrics']['applicable_requirements']} ({result['delivery_metrics']['verified_requirement_coverage']}%)."),
              (f"- Operational capability readiness: {result['delivery_metrics']['operational_capability_readiness']}% across {result['delivery_metrics']['capability_groups']} groups." if result['delivery_metrics']['operational_capability_readiness'] is not None else '- Operational capability readiness: not available; capability matrix missing or malformed.'),
              '- These delivery metrics are kept separate from engineering quality and do not alter the criterion score.',
              '', '## Limitations','',
              'Live Codex CLI and VS Code fresh-session behavior, installed MCP tool execution, browser runtime checks and a dependency advisory scan must be verified in the normal host session. The user reports host writability/network/npm/Chrome/VS Code and MCP configuration checks are already complete; those checks are not treated as verification of AEC client or tool behavior.',
              '']
    return '\n'.join(lines)

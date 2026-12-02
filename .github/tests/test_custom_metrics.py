"""Synthetic native carriers exercise admission; hosted oracle supplies execution evidence.

The staged and frozen controls use synthetic rewards. No provider, judge or
container is invoked here.
"""
import copy
from datetime import datetime, timezone
import importlib.util
from io import BytesIO
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import skill_evidence as evidence
import skill_analysis as analysis
import skill_report as report
import skill_reports as reports
import pester_evaluations as pester

ROOT = evidence.ROOT
NAME = pester.NAME


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(evidence.encoded(value))


def review_context(public, analysis_file, name, record_id):
    python = Path(os.environ['SKILL_REVIEW_CANDIDATE_PYTHON'])
    if not python.is_absolute() or not python.is_file():
        raise ValueError('Pinned private-review interpreter unavailable')
    with tempfile.TemporaryDirectory(prefix='custom-metric-review-') as scratch:
        output = Path(scratch) / 'prepared'
        environment = {'PATH': os.defpath, 'HOME': scratch, 'PYTHON_DOTENV_DISABLED': '1', 'GIT_NO_LAZY_FETCH': '1'}
        if 'TMPDIR' in os.environ:
            environment['TMPDIR'] = os.environ['TMPDIR']
        subprocess.run(
            [str(python), '-I', '-B', str(ROOT / '.github/scripts/skill_review.py'), 'prepare',
             '--input', str(public), '--analysis', str(analysis_file), '--skill', name, '--record-id', record_id,
             '--output', str(output)], env=environment, capture_output=True, check=True, timeout=120,
        )
        return evidence.read_json(output / 'review-context.json')


def synthetic_native(root, *, complete=False, prepared=None, revision=None):
    from skillevaluator.tier3.harbor.adapter import stage_native_harbor_tasks
    from harbor.models.task.task import Task
    purpose = 'benchmark'
    environment = 'docker'
    runtime = {'codex': reports.POLICY['codex'], 'powershell': '7.6.9'}
    versions = None
    agent = {'name': 'codex'}
    launch_profile = None
    if prepared is None:
        bundle = pester.stage(ROOT, root / 'bundle' / NAME)
    else:
        import benchmark_native

        bundle = prepared / 'bundle' / NAME
        environment = benchmark_native.DIAGNOSTIC_BACKEND
        versions = benchmark_native.native_versions()
        agent = {'import_path': benchmark_native.CODEX_AGENT}
        launch_profile = reports.read_json(benchmark_native.CODEX_PROFILE)
        purpose = benchmark_native.PESTER_CAPTURE_PURPOSES[versions['producer_profile']]
        runtime = {'codex': launch_profile['cli'], 'powershell': '7.7.0'}
    task_rows = []
    with patch.dict('os.environ', {'SKILLEVALUATOR_OUTPUT_PROVENANCE_KEY_FILE': str(root / 'key')}):
        for present in (True, False):
            tasks = stage_native_harbor_tasks(bundle, root / 'tasks' / str(present), with_skill=present, grading_mode='custom_only')
            if launch_profile is not None:
                for task in tasks:
                    benchmark_native.configure_pester_task(task, launch_profile)
            rows = evidence.capture_custom_tasks(ROOT, NAME, tasks, 'with_skill' if present else 'without_skill',
                                                 purpose=purpose)
            for task, row in zip(sorted(tasks), rows):
                assert Task(task).checksum == row['task_checksum'], 'Captured checksum must match pinned Harbor'
            task_rows.extend(rows)
    capture = evidence.custom_capture(ROOT, NAME, bundle, task_rows, purpose=purpose, attempts=3, agent='codex',
        producer_versions=versions, execution_policy={'environment': environment, 'concurrency': 2,
                                                     'timeout_multiplier': 2.0, 'stop_on_pass': False})
    native = prepared if prepared is not None else root / 'native'
    run_name = 'synthetic-control' if prepared is None else '20261127_000000'
    run = native / 'results' / NAME / run_name
    write(native / evidence.CUSTOM_CAPTURE, capture)
    config = {'grading': {'mode': 'custom_only'}, 'judge': {'enabled': False},
              'harbor': {'n_attempts': 3, 'stop_on_pass': False}, 'synthetic_control': True}
    if prepared is not None:
        config.update(provider={'name': 'openai', 'model': reports.POLICY['model']},
                      evaluated_source={'commit': revision}, task_source='native_harbor',
                      skill_workspace={'mode': 'isolated'})
        config['harbor'].update(environment={'value': environment}, n_concurrent=2, timeout_multiplier=2.0)
    write(run / 'run_config.json', config)
    conditions = {}
    for arm in ('with_skill', 'without_skill'):
        side = run / 'codex' / arm.replace('_', '-')
        count = 0; values = []; failures = []
        for task in (r for r in task_rows if r['arm'] == arm):
            case = task['case_id']
            statuses = {
                'pester-001': ('passed', 'failed', 'unsupported'),
                'pester-002': ('invalid', 'timeout', 'infrastructure_error'),
                'pester-003': ('interrupted', 'unknown', 'passed'),
                'pester-004': ('passed', 'passed', 'passed'),
                'pester-005': ('passed', 'failed', 'passed'),
            }[case]
            for ordinal in range(1, 4):
                outcome = 'passed' if complete else statuses[ordinal - 1]
                trial_name = case + '__attempt' + str(ordinal)
                trial = side / 'trials' / trial_name
                measured = outcome in evidence.CUSTOM_MEASURED
                details = {'classification': outcome, 'code': 'evaluated' if measured else 'fixture'}
                metrics = {}
                if measured:
                    count += 1
                    score = float(outcome == 'passed')
                    if case == 'pester-005':
                        metrics = {'negative_control_correct': score}
                        details['negative_control_correct'] = int(score)
                    else:
                        denominator = 4 if case == 'pester-004' else 2
                        metrics = {'pester_reference_pass': 1.0, 'pester_mutation_detection': score, 'pester_test_quality': score}
                        details.update(reference_pass=1, mutants_detected=int(score) * denominator,
                                       mutants_executed=denominator, tests_executed=3,
                                       pester_version='6.2.0', powershell_version=runtime['powershell'])
                numeric = {'overall': float(outcome == 'passed'), **metrics}
                reward = {**numeric, 'entry_id': case, 'trial_id': trial_name, 'has_skill': arm == 'with_skill',
                          'evaluation_status': 'complete' if measured else 'failed', 'details': {'outcome': details}}
                if metrics: reward['custom_metrics'] = metrics; values.append(metrics)
                if not measured: failures.append({'trial': trial_name, 'reason': 'Synthetic unscoreable carrier'})
                write(trial / 'reward.json', reward)
                write(trial / 'result.json', {'id': 'id-' + trial_name, 'trial_name': trial_name, 'task_name': case,
                    'task_checksum': task['task_checksum'], 'config': {'task': {'path': '/tasks/' + case}, 'agent': agent, 'timeout_multiplier': 2.0,
                               'environment': {'import_path': 'skillevaluator.tier3.harbor.secure_docker_environment:SkillEvaluatorSecureDockerEnvironment'}},
                    'agent_info': {'name': 'codex', 'version': runtime['codex']}, 'verifier_result': {'rewards': numeric},
                    'exception_info': None, 'started_at': '2026-10-26T00:00:00Z', 'finished_at': '2026-10-26T00:00:02Z',
                    'verifier': {'started_at': '2026-10-26T00:00:01Z', 'finished_at': '2026-10-26T00:00:02Z'},
                    'agent_result': {'n_input_tokens': None, 'n_cache_tokens': None, 'n_output_tokens': None}})
        condition = {'execution_status': 'succeeded' if complete else 'failed', 'execution_errors': [] if complete else ['Synthetic unscoreable fixtures'],
                     'expected_attempts': 15, 'scored_attempts': count}
        conditions[arm] = condition
        scores = {key: round(sum(v[key] for v in values if key in v) / sum(key in v for v in values), 4)
                  for key in {key for v in values for key in v}} if complete else {}
        write(side / 'summary.json', {**condition, 'num_trials': count, 'custom_scores': scores, 'pass_at_k': {}, 'trial_failures': failures})
    result = {'skill_name': NAME, 'report_status': 'complete' if complete else 'incomplete',
              'run_config': config, 'metric_set': 'custom-only',
              'agents': {'codex': {'conditions': conditions}}, 'synthetic_control': True}
    if prepared is not None:
        result['run_id'] = run.name
        result['execution_status'] = 'succeeded' if complete else 'failed'
        result['agents']['codex']['model'] = reports.POLICY['model']
        result['dataset_summary'] = {'total_tasks': len(capture['case_ids'])}
    write(run / 'result.json', result)
    return native, run


# Captured at 5bdc85e from synthetic rewards using the pinned 0.3.0 collector
# and original projection rules. The output-directory field in each raw run
# result was made portable and both projections were reproduced after that edit.
HISTORICAL_GH_CONTROLS = 'sha256:71eaf1f5ce018bb2bc90151baa04e66066343f4519d8c5ce6fe5ef4864f8169e'


def historical_gh_native(root, *, unscoreable=False):
    import gh_evaluations as gh

    path = Path(__file__).parent / 'fixtures/skill_evidence/gh-custom-controls-030.zip'
    raw = evidence.read_bytes(path)
    evidence.require(evidence.digest_bytes(raw) == HISTORICAL_GH_CONTROLS, 'Historical gh controls digest mismatch')
    prefix = 'partial/' if unscoreable else 'complete/'
    native = root / 'native'
    native.mkdir()
    with ZipFile(BytesIO(raw)) as archive:
        for member in archive.infolist():
            if not member.filename.startswith(prefix):
                continue
            relative = Path(member.filename.removeprefix(prefix))
            evidence.require(not relative.is_absolute() and '..' not in relative.parts and relative.suffix == '.json',
                             'Invalid historical gh control path')
            if relative == Path('public-report.json'):
                continue
            destination = native / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open('xb') as file:
                file.write(archive.read(member))
        expected = archive.read(prefix + 'public-report.json')
    run = native / 'results/gh/synthetic-gh'
    # Reproduce a filesystem traversal that differs from the frozen capture.
    competition = ROOT / '.agents/skills' / gh.COMPETING
    staged = evidence.read_json(run / 'dataset_snapshot.json')['dataset']
    skill_prefix = f'skills/{gh.COMPETING}/'
    order = [item.removeprefix(skill_prefix) for item in staged[0]['contract']['allowed_reads']
             if item.startswith(skill_prefix)]
    walk = gh.reports.regular_tree

    def reverse_walk(directory, **options):
        members = walk(directory, **options)
        if directory == competition:
            by_name = {member.relative_to(directory).as_posix(): member for member in members}
            evidence.require(len(order) == len(members) and set(order) == set(by_name),
                             'Historical gh competitor membership differs')
            return [by_name[item] for item in reversed(order)]
        return members

    with patch.object(gh.reports, 'regular_tree', reverse_walk):
        actual = evidence.encoded(evidence.project(evidence.normalize_behavioral(native, 'gh')))
    evidence.require(actual == expected, 'Historical gh projection differs from the original')
    return native, run


def synthetic_gh_native(root, *, unscoreable=False, candidate_metrics=None):
    """Pinned collector over synthetic default+custom rewards; no model inference."""
    import gh_evaluations as gh
    from skillevaluator.tier3.harbor.adapter import stage_native_harbor_tasks
    from skillevaluator.tier3.harbor.collector import collect_harbor_results
    from skillevaluator.tier3.harbor.report_data import build_dataset_snapshot
    from skillevaluator.tier3.dataset_utils import load_dataset_entries
    from evaluator_profiles import owning_candidate, candidate_versions
    profile = owning_candidate()
    candidate_policy = {**reports.benchmark_policy('gh', gh_revision=gh.UPSTREAM), 'evaluator_revision': profile['revision'],
                        'harbor': profile['harbor'], 'python': profile['python']}
    from gh_candidate import stage as candidate_stage
    bundle = candidate_stage(ROOT, root / 'bundle/gh')
    ids = sorted(entry['id'] for entry in gh.dataset(ROOT)); rows = []; jobs = root / 'jobs'
    with patch.dict('os.environ', {'SKILLEVALUATOR_OUTPUT_PROVENANCE_KEY_FILE': str(root / 'key')}):
        for present in (True, False):
            arm = 'with_skill' if present else 'without_skill'
            tasks = stage_native_harbor_tasks(bundle, root / 'tasks' / str(present), with_skill=present,
                                              grading_mode='default_plus_custom', workspace_mode='group')
            captured = evidence.capture_custom_tasks(ROOT, 'gh', tasks, arm); rows.extend(captured)
            job = jobs / ('gh-codex-with' if present else 'gh-codex-without')
            names = []
            for item in captured:
                name = item['case_id'] + '__attempt1'; trial = job / name
                failed = unscoreable and item['case_id'] == 'gh-001'
                if not failed: names.append(name)
                default = dict.fromkeys(('security', 'skill_execution', 'skill_efficiency', 'accuracy', 'goal_accuracy', 'behavior_check'), 1.0)
                custom = {'gh_' + key: 1.0 for key in evidence.GATE_FIELDS}
                if not present: custom.update(gh_activation=0.0, gh_gate=0.0)
                if candidate_metrics is not None:
                    custom = candidate_metrics[arm, item['case_id']]
                numeric = {**default, 'overall': 1.0, **custom}
                if not failed:
                    write(trial / 'verifier/reward.json', numeric)
                    write(trial / 'verifier/skill_evaluator_reward.json', {**default, 'overall': 1.0,
                        'metric_set': 'skill-evaluator-default-v2', 'entry_id': item['case_id'], 'has_skill': present,
                        'evaluation_status': 'complete', 'custom_metrics': custom})
                write(trial / 'result.json', {'id': 'id-' + name, 'trial_name': name, 'task_name': item['case_id'],
                    'task_checksum': item['task_checksum'], 'config': {'task': {'path': '/tasks/' + item['case_id']},
                        'agent': {'name': 'codex'}, 'timeout_multiplier': 2.0,
                        'environment': {'import_path': 'skillevaluator.tier3.harbor.secure_docker_environment:SkillEvaluatorSecureDockerEnvironment'}},
                    'agent_info': {'name': 'codex', 'version': reports.POLICY['codex']}, 'verifier_result': None if failed else {'rewards': numeric},
                    'exception_info': {'exception_type': 'VerifierTimeoutError', 'exception_message': 'Synthetic native timeout'} if failed else None, 'started_at': '2026-10-26T00:00:00Z', 'finished_at': '2026-10-26T00:00:02Z',
                    'verifier': {'started_at': '2026-10-26T00:00:01Z', 'finished_at': '2026-10-26T00:00:02Z'}})
            write(job / 'result.json', {'n_total_trials': len(ids), 'stats': {'n_trials': len(ids), 'n_errors': int(unscoreable),
                  'evals': {'synthetic__model___tasks': {'n_trials': len(ids), 'n_errors': int(unscoreable),
                          'reward_stats': {'reward': {'1.0': names}}}}}})
    native = root / 'native'; run = native / 'results/gh/synthetic-gh'
    collected = collect_harbor_results('gh', ['codex'], run, jobs, expected_cases=len(ids), expected_case_ids=ids,
                                      expected_trials=len(ids), agent_models={'codex': {'model': reports.POLICY['model'], 'source': 'synthetic_control'}})
    config = {'grading': {'mode': 'default_plus_custom'},
              'judge': {'model': reports.POLICY['model'], 'provider': 'openai', 'enabled': False},
              'provider': {'name': 'openai', 'model': reports.POLICY['model']},
              'harbor': {'n_attempts': 1, 'n_concurrent': 2, 'timeout_multiplier': 2.0, 'stop_on_pass': False,
                         'environment': {'value': 'docker'}},
              'evaluated_source': {'repository': 'thetechgy/agent-engineering-baseline', 'commit': evidence.git_revision(ROOT)}}
    snapshot = build_dataset_snapshot(load_dataset_entries(bundle / 'evals/evals.json'), evaluator_version=profile['version'])
    write(run / 'dataset_snapshot.json', snapshot)
    write(run / 'run_config.json', config)
    write(run / 'result.json', {**collected, 'skill_name': 'gh', 'report_status': 'incomplete' if unscoreable else 'complete', 'run_config': config,
        'dataset_digest': snapshot['dataset_digest'], 'dataset_summary': snapshot['dataset_summary']})
    write(native / 'provenance.json', {'schema_version': 1, 'skill': 'gh', 'mode': 'standard',
          'policy': candidate_policy, 'revision': evidence.git_revision(ROOT), 'patch_sha256': profile['patch_sha256']})
    write(native / 'versions.json', candidate_versions(profile))
    write(native / evidence.CUSTOM_CAPTURE, evidence.custom_capture(ROOT, 'gh', bundle, rows,
        purpose='benchmark', attempts=1, agent='codex', execution_policy={'environment': 'docker',
        'concurrency': 2, 'timeout_multiplier': 2.0, 'stop_on_pass': False},
        numeric_excerpts=evidence.capture_custom_numeric_fields(ROOT, 'gh', jobs, root, rows)))
    return native, run


@unittest.skipUnless(importlib.util.find_spec('skillevaluator'), 'Requires pinned evaluator')
class CustomMetricTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = tempfile.TemporaryDirectory(prefix='custom-metric-controls-')
        cls.addClassCleanup(cls.store.cleanup)
        cls.base = Path(cls.store.name)
        for complete in (False, True):
            synthetic_native(cls.base / str(complete), complete=complete)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='custom-metric-case-'); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def native(self, complete=False):
        native = self.root / 'native'
        shutil.copytree(self.base / str(complete) / 'native', native)
        return native, native / 'results' / NAME / 'synthetic-control'

    def normalize(self, complete=False):
        native, run = self.native(complete)
        return native, run, evidence.normalize_behavioral(native, NAME)

    def public_bundle(self, complete=False):
        native, run = self.native(complete)
        public = self.root / 'public'
        reports.public_benchmark(ROOT, native, NAME, 'confirmation', public)
        return native, public

    def test_native_classifications_applicability_and_true_zero(self):
        native, run, value = self.normalize()
        self.assertEqual(value['schema_version'], 2)
        self.assertFalse(value['metrics'])
        self.assertEqual(value['dataset']['owner'], 'overlay')
        self.assertEqual({obs['custom']['outcome'] for obs in value['observations']}, set(evidence.CUSTOM_OUTCOMES))
        for obs in value['observations']:
            for measurement in obs['custom']['measurements']:
                if obs['custom']['outcome'] not in evidence.CUSTOM_MEASURED:
                    self.assertIsNone(measurement['value'])
                if obs['case_id'] == 'pester-005' and 'negative-control' not in measurement['metric_id']:
                    self.assertEqual(measurement['applicability'], 'not_applicable')
                    self.assertIsNone(measurement['value'])
        self.assertTrue(any(m['value'] == 0 for obs in value['observations'] for m in obs['custom']['measurements']))
        self.assertEqual(evidence.project(value), evidence.project(json.loads(evidence.encoded(value)), behavioral_bundle=native))

    def test_v3_arm_identity_requires_native_checksum_and_approved_skill(self):
        native, run = self.native(True)
        path = run / 'codex/with-skill/trials/pester-001__attempt1/reward.json'
        reward = evidence.read_json(path)
        reward.pop('has_skill')
        write(path, reward)
        evidence.normalize_behavioral(native, NAME)
        trial_path = path.with_name('result.json')
        original = evidence.read_json(trial_path)
        other = evidence.read_json(run / 'codex/without-skill/trials/pester-001__attempt1/result.json')
        for checksum in (None, '0' * 64, other['task_checksum']):
            changed = {**original, 'task_checksum': checksum}
            write(trial_path, changed)
            with self.assertRaisesRegex(ValueError, 'checksum'):
                evidence.normalize_behavioral(native, NAME)
        write(trial_path, {k: v for k, v in original.items() if k != 'task_name'})
        with self.assertRaisesRegex(ValueError, 'native task identity'):
            evidence.normalize_behavioral(native, NAME)
        write(trial_path, original)
        capture_path = native / evidence.CUSTOM_CAPTURE
        capture = evidence.read_json(capture_path)
        row = next(t for t in capture['tasks'] if t['arm'] == 'with_skill')
        key = next(k for k in row['members'] if k.startswith('environment/skills/'))
        row['members'][key] = evidence.identity('transplanted skill')
        row['task_checksum'] = evidence.custom_task_checksum(row['members'])
        write(capture_path, capture)
        with self.assertRaisesRegex(ValueError, 'skill drift'):
            evidence.normalize_behavioral(native, NAME)

    def test_v3_missing_metadata_or_changed_entrypoint_rejects_even_with_recomputed_checksum(self):
        for member in ('tests/entry.json', 'tests/test.sh', 'tests/verifier/grader.py', 'tests/case/profile.json'):
            with self.subTest(member=member):
                capture = evidence.read_json(self.base / 'True/native' / evidence.CUSTOM_CAPTURE)
                row = capture['tasks'][0]
                row['members'].pop(member)
                row['task_checksum'] = evidence.custom_task_checksum(row['members'])
                with self.assertRaises(ValueError):
                    evidence.validate_custom_capture(capture, NAME, ROOT)

    def test_complete_population_permits_only_metric_specific_means(self):
        native, run, value = self.normalize(True)
        public = evidence.project(value)
        result = analysis.analyze_custom(public)
        self.assertTrue(result['complete_paired_population'])
        self.assertEqual({m['with_minus_without']['direction'] for m in result['metrics']}, {'zero'})
        self.assertEqual({m['coverage']['with_skill']['expected_applicable'] for m in result['metrics']}, {3, 12})

    def test_incomplete_population_suppresses_all_aggregate_differences(self):
        native, run, value = self.normalize()
        result = analysis.analyze_custom(evidence.project(value))
        self.assertFalse(result['complete_paired_population'])
        run = analysis.behavioral_result(evidence.identity(value), value, analysis.analyze_cases(value, analysis.case_index(value)))
        self.assertEqual(run['gates']['unknown_observations'], 0)
        self.assertTrue(all(m['with_minus_without'] is None and all(v is None for v in m['arm_means'].values()) for m in result['metrics']))
        html = report.custom_measurements(run, value)
        self.assertIn('incomplete_required_population', html)
        self.assertIn('Unavailable', html)
        # A withheld mean cannot masquerade as a measured zero.
        means = re.findall(r'<caption>Measured values.*?</table>', html)
        self.assertTrue(means)
        self.assertTrue(all('Unavailable' in table and '>0.0000<' not in table for table in means))

    def test_public_only_analysis_html_and_review_after_native_removal(self):
        native, public = self.public_bundle()
        captured = analysis.capture_inputs([public]); result = analysis.validate_analysis(None, captured)
        saved = self.root / 'analysis/analysis.json'; write(saved, result)
        rid = next(key for key, row in captured.records.items() if row['kind'] == 'behavioral')
        context = review_context(public, saved, NAME, rid)
        shutil.rmtree(native)
        again = analysis.capture_inputs([public])
        self.assertEqual(analysis.validate_analysis(result, again), result)
        self.assertEqual(review_context(public, saved, NAME, rid), context)
        output = report.generate([public], saved, self.root / 'rendered')
        text = (output / 'report.html').read_text()
        self.assertIn(report.anchor('record', rid), text)
        for expected in ('Seeded mutation detection', 'Reference correctness', 'not_applicable', 'unsupported',
                         'Structurally validated reported evidence', 'not independently authenticated', 'not collected in custom-only',
                         '18 trials with evaluated custom outcomes', 'Reported custom measurements; paired population incomplete'):
            self.assertIn(expected, text)
        if 'producer_profile' in captured.records[rid]['policy']:
            self.assertIn('Includes synthetic candidate qualification; candidate quality unavailable', text)
            self.assertNotIn('Model-backed custom evidence', text)
        else:
            self.assertIn('Model-backed custom evidence', text)
        self.assertIn('<th scope="col">Outcome</th><th scope="col">With skill</th><th scope="col">Without skill</th>', text)
        self.assertIn('<summary>Metric definition, applicability and scoring basis</summary>', text)
        markdown = analysis.render_summary(result).decode()
        self.assertIn('| Reported custom outcome | With skill | Without skill |', markdown)
        self.assertIn('unavailable', markdown)
        self.assertIn('recorded nonapplicable', markdown)
        self.assertNotIn('PESTER_VERIFIER_ONLY_', text)
        self.assertNotIn('0 scored observations', text)
        self.assertNotIn('0 lower with-skill case scores', text)
        from test_skill_report import Document
        document = Document(text)
        self.assertEqual(len(document.ids), len(set(document.ids)))
        self.assertTrue(all(h[1:] in document.ids for h in document.links if h.startswith('#')))

    def test_forged_normalized_record_needs_matching_native_witness(self):
        native, run, value = self.normalize(True)
        forged = copy.deepcopy(value)
        obs = next(row for row in forged['observations'] if row['case_id'] == 'pester-005')
        obs['custom']['outcome'] = 'failed'
        m = next(m for m in obs['custom']['measurements'] if m['status'] == 'measured')
        m['value'] = m['numerator'] = 0
        evidence.validate_evidence(forged)
        with self.assertRaisesRegex(ValueError, 'claims differ'): evidence.project(forged)
        plain = json.loads(evidence.encoded(value))
        with self.assertRaisesRegex(ValueError, 'Retained native'): evidence.project(plain)
        shutil.rmtree(native)
        with self.assertRaises((ValueError, FileNotFoundError)): evidence.project(plain, behavioral_bundle=native)

    def test_public_mutation_cannot_grant_execution_authentication(self):
        native, run, value = self.normalize(True)
        public = evidence.project(value)
        public['custom']['assurance']['execution_authentication'] = 'verified'
        with self.assertRaises(ValueError): evidence.validate_public(public)

    def test_native_tampering_rejects(self):
        changes = ('denominator', 'value', 'definition', 'runtime', 'grader', 'dataset', 'task', 'duplicate', 'arm', 'completion', 'aggregate')
        for change in changes:
            with self.subTest(change=change):
                target = self.root / change; shutil.copytree(self.base / 'True/native', target)
                run = target / 'results' / NAME / 'synthetic-control'
                reward_path = next(run.glob('codex/with-skill/trials/pester-001*/reward.json'))
                reward = evidence.read_json(reward_path)
                capture = evidence.read_json(target / evidence.CUSTOM_CAPTURE)
                if change == 'denominator': reward['details']['outcome']['mutants_executed'] = 0
                elif change == 'value': reward['custom_metrics']['pester_mutation_detection'] = 0.3
                elif change == 'definition': capture['contract_digest'] = evidence.identity('forged')
                elif change == 'runtime': capture['runtime']['pester'] = '6.1.0'
                elif change == 'grader': capture['tasks'][0]['members']['tests/verifier/grader.py'] = evidence.identity('forged')
                elif change == 'dataset': capture['authored_digest'] = evidence.identity('changed')
                elif change == 'task': capture['tasks'][0]['task_checksum'] = '0' * 64
                elif change == 'duplicate': capture['tasks'][1] = capture['tasks'][0]
                elif change == 'arm': reward['has_skill'] = False
                elif change == 'completion':
                    path = reward_path.with_name('result.json'); trial = evidence.read_json(path); trial['finished_at'] = None; write(path, trial)
                elif change == 'aggregate':
                    path = run / 'codex/with-skill/summary.json'; summary = evidence.read_json(path); summary['custom_scores']['pester_reference_pass'] = 0; write(path, summary)
                write(reward_path, reward); write(target / evidence.CUSTOM_CAPTURE, capture)
                with self.assertRaises((ValueError, KeyError)): evidence.normalize_behavioral(target, NAME)

    def test_unknown_metric_and_public_arithmetic_fail_closed(self):
        native, run, value = self.normalize(True)
        for change in ('namespace', 'definition', 'arithmetic', 'applicability', 'zero-denominator'):
            with self.subTest(change=change):
                data = copy.deepcopy(evidence.project(value)); obs = data['observations'][0]
                m = next(m for m in obs['custom']['measurements'] if m['status'] == 'measured')
                if change == 'namespace': m['metric_id'] = 'unknown.metric.v1'
                elif change == 'definition': data['custom']['definitions'][0]['definition'] = 'forged'
                elif change == 'arithmetic': m['value'] = 0.25
                elif change == 'applicability': m['applicability'] = 'not_applicable'
                else: m['denominator'] = 0
                with self.assertRaises(ValueError): evidence.validate_public(data)

    @unittest.skipUnless(os.environ.get('CANDIDATE_EVIDENCE_CHILD') == '1', 'requires the pinned candidate owner')
    def test_standard_gh_admission_binds_the_refreshed_skill_revision(self):
        from gh_evaluations import UPSTREAM

        native, _ = synthetic_gh_native(self.root)
        data = evidence.project(evidence.normalize_behavioral(native, 'gh'))
        evidence.validate_public(data)
        self.assertEqual(data['source']['revision'], UPSTREAM)
        self.assertEqual(data['policy']['fields']['upstream_revision'], UPSTREAM)
        self.assertEqual(data['custom']['profile_id'], evidence.custom_registry()['active_profiles']['gh'])
        self.assertEqual(len(data['observations']), 48)

        provenance = native / 'provenance.json'
        recorded = reports.read_json(provenance)
        recorded['policy']['upstream_revision'] = reports.RETAINED_GH_REVISION
        reports.write_json(provenance, recorded)
        with self.assertRaisesRegex(ValueError, 'Captured source origin contradiction'):
            evidence.normalize_behavioral(native, 'gh')

    def test_gh_default_plus_custom_native_admission_preserves_routing_and_gate_semantics(self):
        native, run = historical_gh_native(self.root)
        data = evidence.normalize_behavioral(native, 'gh')
        public = evidence.project(data)
        evidence.validate_public(public)
        self.assertEqual(len(public['metrics']), 4)
        for obs in public['observations']:
            if obs['arm'] == 'without_skill':
                values = {m['metric_id']: m['value'] for m in obs['custom']['measurements']}
                self.assertEqual(values['gh.activation.v1'], 0)
                self.assertEqual(values['gh.gate.v1'], 0)
                self.assertEqual(values['gh.task.v1'], 1)
        result = analysis.behavioral_result(evidence.identity(public), public, analysis.analyze_cases(public, analysis.case_index(public)))
        self.assertFalse(result['gates']['failed'])
        self.assertEqual(result['gates']['passed_observations'], 24)
        import gh_evaluations as gh
        capture = evidence.read_json(native / evidence.CUSTOM_CAPTURE)
        excerpts = evidence.custom_numeric_excerpts(capture, evidence.custom_contract('gh')[1])
        self.assertEqual(len(gh.deterministic_gate(run, sorted(public['dataset']['case_ids']), 1, numeric_excerpts=excerpts)), 48)
        output = self.root / 'public-gh'
        reports.public_benchmark(ROOT, native, 'gh', 'standard', output)
        captured = analysis.capture_inputs([output]); checked = analysis.validate_analysis(None, captured)
        saved = self.root / 'gh-analysis/analysis.json'; write(saved, checked)
        review_context(output, saved, 'gh', evidence.identity(public))
        altered = copy.deepcopy(capture)
        member = next(row for row in altered['inputs'] if row['member'] == 'producer/gh_evaluations.py')
        member['digest'] = evidence.digest_bytes((ROOT / '.github/scripts/gh_evaluations.py').read_bytes())
        self.assertNotEqual(capture['inputs'], altered['inputs'])
        with self.assertRaisesRegex(ValueError, 'Approved custom input drift'):
            evidence.validate_custom_capture(altered, 'gh', ROOT)
        with self.assertRaises(ValueError):
            path = next(run.glob('codex/with-skill/trials/*/reward.json'))
            payload = evidence.read_json(path); payload['custom_metrics']['gh_authorization'] = 0; payload['custom_metrics']['gh_gate'] = 0; write(path, payload)
            import gh_evaluations as gh
            gh.deterministic_gate(run, sorted(public['dataset']['case_ids']), 1)

    def test_gh_retained_source_successor_requires_its_own_helper_digest(self):
        native, run = historical_gh_native(self.root)
        capture = evidence.read_json(native / evidence.CUSTOM_CAPTURE)
        _, _, previous = evidence.custom_contract('gh', ROOT, profile_id='gh-deterministic-gate-v10')
        capture['contract_digest'] = previous
        helper = next(member for member in capture['inputs'] if member['member'] == 'producer/gh_evaluations.py')
        original = helper['digest']
        helper['digest'] = 'sha256:cfc192e54d1397a3ffb15760194b33cae19343bacead1c17d4ee3dc8de21c632'
        def snapshot():
            return evidence.read_json(run / 'dataset_snapshot.json')

        profile, _ = evidence.validate_custom_capture(capture, 'gh', ROOT, read_prepared_snapshot=snapshot)
        self.assertEqual(profile['id'], 'gh-deterministic-gate-v10')

        helper['digest'] = original
        with self.assertRaisesRegex(ValueError, 'Approved custom input drift'):
            evidence.validate_custom_capture(capture, 'gh', ROOT, read_prepared_snapshot=snapshot)

    def test_incomplete_gh_native_admission_preserves_unavailable_gates_and_exact_error_ledgers(self):
        from skillevaluator.tier3.harbor import report_data as native_reports
        native, run = historical_gh_native(self.root, unscoreable=True)
        data = evidence.normalize_behavioral(native, 'gh')
        self.assertEqual(len(data['observations']), 48)
        self.assertFalse(data['metrics'])
        for arm in data['arms']:
            self.assertEqual(arm['coverage']['recorded_attempts'], 24)
            self.assertEqual(arm['coverage']['scored_attempts'], 23)
            self.assertEqual(arm['coverage']['unscored_attempts'], 1)
            self.assertEqual(arm['coverage']['case_details'], 'partial')
        unavailable = [obs for obs in data['observations'] if obs['custom']['outcome'] == 'timeout']
        self.assertEqual(len(unavailable), 2)
        self.assertTrue(all(obs['deterministic_gate'] is None and obs['rubric_pass'] is None for obs in unavailable))
        self.assertTrue(all(m['value'] is None for obs in unavailable for m in obs['custom']['measurements']))
        public = self.root / 'public-partial-gh'
        reports.public_benchmark(ROOT, native, 'gh', 'standard', public)
        captured = analysis.capture_inputs([public]); result = analysis.validate_analysis(None, captured)
        row = next(skill for skill in result['skills'] if skill['skill'] == 'gh')['behavioral_results'][0]
        self.assertEqual(row['gates']['unknown_observations'], 1)
        self.assertEqual(row['gates']['passed_observations'], 23)
        self.assertTrue(all(metric['with_minus_without'] is None for metric in row['custom']['metrics']))
        saved = self.root / 'partial-analysis/analysis.json'; write(saved, result)
        review_context(public, saved, 'gh', evidence.identity(evidence.project(data)))
        self.assertIn('Mandatory gates: 0 failed, 23 passed, 1 unknown.', report.render_report(result, captured).decode())
        # The pinned loader adds structured job/trial diagnostics. Admit that
        # exact ledger too, while rejecting arbitrary same-count replacements.
        payload = evidence.read_json(run / 'result.json')
        payload['agents']['codex']['conditions'] = native_reports.load_agent_data(run)['codex']['conditions']
        write(run / 'result.json', payload)
        evidence.normalize_behavioral(native, 'gh')
        payload['agents']['codex']['conditions']['with_skill']['execution_errors'][0] = 'Forged same-count diagnostic'
        write(run / 'result.json', payload)
        with self.assertRaisesRegex(ValueError, 'ledger contradiction'):
            evidence.normalize_behavioral(native, 'gh')

    def test_unavailable_gh_gates_count_only_enforced_with_skill_observations(self):
        native, _ = historical_gh_native(self.root)
        # A controlled public-only record exercises the consumer contract. It
        # makes no claim that the edited outcomes passed native admission.
        public = json.loads(evidence.encoded(evidence.project(evidence.normalize_behavioral(native, 'gh'))))
        complete = copy.deepcopy(public)
        public['metrics'] = []
        public['availability'] = {'status': 'incomplete', 'provenance': 'runtime_recorded',
            'reasons': sorted(set(public['availability']['reasons']) | {'coverage_missing', 'execution_incomplete'})}
        for arm in ('with_skill', 'without_skill'):
            obs = next(row for row in public['observations'] if row['arm'] == arm)
            obs.update(score=None, scores=dict.fromkeys(evidence.SCORE_FIELDS), rubric_pass=None,
                       deterministic_gate=None, deterministic_scores=dict.fromkeys(evidence.GATE_FIELDS))
            obs['custom']['outcome'] = 'unknown'
            for measurement in obs['custom']['measurements']:
                measurement.update(status='unavailable', value=None, numerator=None, denominator=None, reason='unknown')
            group = next(row for row in public['arms'] if row['name'] == arm)
            group['coverage'].update(scored_attempts=23, unscored_attempts=1)
            group.update(execution_status='incomplete', execution_error_count=1)
            group['rubric']['passed_cases'] = 23
        evidence.validate_public(public)
        bundle = self.root / 'public-unknown-gh'
        reports.stage_public(ROOT, native, bundle, [('inventory/inventory.json', evidence.inventory(ROOT)),
            ('skills/gh/behavioral/synthetic-gh/public-report.json', public)])
        captured = analysis.capture_inputs([bundle]); result = analysis.validate_analysis(None, captured)
        run = next(skill for skill in result['skills'] if skill['skill'] == 'gh')['behavioral_results'][0]
        self.assertEqual(run['gates']['unknown_observations'], 1)
        self.assertEqual(run['gates']['passed_observations'], 23)
        self.assertFalse(run['gates']['failed'])
        self.assertIn('23 passed, 1 unknown observations', analysis.render_summary(result).decode())
        self.assertIn('Mandatory gates: 0 failed, 23 passed, 1 unknown.', report.render_report(result, captured).decode())
        self.assertFalse(run['custom']['complete_paired_population'])
        # An unavailable baseline gate is not an unknown mandatory outcome.
        public['observations'] = [obs for obs in public['observations'] if obs['arm'] == 'without_skill'] + [
            obs for obs in complete['observations'] if obs['arm'] == 'with_skill']
        public['arms'] = [arm for arm in public['arms'] if arm['name'] == 'without_skill'] + [
            arm for arm in complete['arms'] if arm['name'] == 'with_skill']
        evidence.validate_public(public)
        baseline_only = analysis.behavioral_result(evidence.identity(public), public,
            analysis.analyze_cases(public, analysis.case_index(public)))
        self.assertEqual(baseline_only['gates']['unknown_observations'], 0)
        self.assertEqual(baseline_only['gates']['passed_observations'], 24)

    def test_missing_retained_results_stay_visible_and_suppress_comparison(self):
        native, run = self.native(True)
        path = next(run.glob('codex/with-skill/trials/pester-001*/result.json'))
        shutil.rmtree(path.parent)
        data = evidence.normalize_behavioral(native, NAME)
        self.assertIn('case_details_missing', data['availability']['reasons'])
        self.assertIn('coverage_missing', data['availability']['reasons'])
        result = analysis.analyze_custom(evidence.project(data))
        self.assertEqual(result['outcomes']['with_skill']['missing'], 1)
        self.assertTrue(all(m['with_minus_without'] is None for m in result['metrics']))

    def test_empty_results_and_inventory_only_are_not_zero_quality(self):
        native, run = self.native(True)
        payload = evidence.read_json(run / 'result.json'); payload['report_status'] = 'incomplete'
        for arm in ('with_skill', 'without_skill'):
            directory = run / 'codex' / arm.replace('_', '-')
            shutil.rmtree(directory / 'trials')
            condition = {'execution_status': 'failed', 'execution_errors': ['Synthetic missing execution'], 'expected_attempts': 15, 'scored_attempts': 0}
            payload['agents']['codex']['conditions'][arm] = condition
            write(directory / 'summary.json', {**condition, 'num_trials': 0, 'custom_scores': {}, 'pass_at_k': {}})
        write(run / 'result.json', payload)
        value = evidence.project(evidence.normalize_behavioral(native, NAME))
        self.assertFalse(value['observations'])
        custom = analysis.analyze_custom(value)
        self.assertEqual(custom['outcomes']['with_skill']['missing'], 15)
        self.assertTrue(all(m['arm_means']['with_skill'] is None for m in custom['metrics']))
        inventory_only = self.root / 'inventory-only'; write(inventory_only / 'inventory.json', evidence.inventory(ROOT))
        captured = analysis.capture_inputs([inventory_only]); result = analysis.validate_analysis(None, captured)
        html = report.render_report(result, captured).decode()
        self.assertIn('Configured suite without measurement', html)
        self.assertFalse(next(s for s in result['skills'] if s['skill'] == NAME)['behavioral_results'])

    def test_missing_capture_does_not_retroactively_admit_native_pilot(self):
        native, run = self.native()
        (native / evidence.CUSTOM_CAPTURE).unlink()
        with self.assertRaises((ValueError, KeyError)): evidence.normalize_behavioral(native, NAME)

    def test_duplicate_mismatched_or_unknown_attempt_identities_reject(self):
        for change in ('id', 'case', 'ordinal', 'reordered-capture'):
            with self.subTest(change=change):
                target = self.root / change; shutil.copytree(self.base / 'True/native', target)
                run = target / 'results' / NAME / 'synthetic-control'
                paths = sorted(run.glob('codex/with-skill/trials/pester-001*/result.json'))
                data = evidence.read_json(paths[1])
                if change == 'id': data['id'] = evidence.read_json(paths[0])['id']; write(paths[1], data)
                elif change == 'case': data['task_name'] = 'pester-005'; data['config']['task']['path'] = '/tasks/pester-005'; write(paths[1], data)
                elif change == 'ordinal':
                    destination = paths[1].parent.with_name('pester-001__attempt001')
                    paths[1].parent.rename(destination)
                    data['trial_name'] = destination.name; write(destination / 'result.json', data)
                    reward = evidence.read_json(destination / 'reward.json'); reward['trial_id'] = destination.name; write(destination / 'reward.json', reward)
                else:
                    capture = evidence.read_json(target / evidence.CUSTOM_CAPTURE); capture['tasks'].reverse(); write(target / evidence.CUSTOM_CAPTURE, capture)
                with self.assertRaises((ValueError, KeyError)): evidence.normalize_behavioral(target, NAME)

    def test_matching_grades_do_not_admit_stale_swapped_or_other_arm_rewards(self):
        for arm in ('with_skill', 'without_skill'):
            for change in ('case', 'trial', 'swapped', 'arm'):
                with self.subTest(arm=arm, change=change):
                    target = self.root / (arm + '-' + change)
                    shutil.copytree(self.base / 'True/native', target)
                    run = target / 'results' / NAME / 'synthetic-control/codex'
                    trials = run / arm.replace('_', '-') / 'trials'
                    path = trials / 'pester-001__attempt1/reward.json'
                    reward = evidence.read_json(path)
                    original_metrics = reward['custom_metrics']
                    if change == 'case':
                        reward['entry_id'] = 'pester-003'
                    elif change == 'trial':
                        reward['trial_id'] = 'pester-001__attempt2'
                    elif change == 'swapped':
                        reward = evidence.read_json(trials / 'pester-003__attempt1/reward.json')
                    else:
                        other = 'without-skill' if arm == 'with_skill' else 'with-skill'
                        reward = evidence.read_json(run / other / 'trials/pester-001__attempt1/reward.json')
                    self.assertEqual(reward['custom_metrics'], original_metrics)
                    write(path, reward)
                    with self.assertRaisesRegex(ValueError, 'Reward identity mismatch'):
                        evidence.normalize_behavioral(target, NAME)

    def test_reordered_directory_enumeration_does_not_reassign_attempts(self):
        native, run = self.native(True)
        original = evidence.project(evidence.normalize_behavioral(native, NAME))
        scan = evidence.safe_tree
        def reversed_scan(*args, **kwargs): return list(reversed(scan(*args, **kwargs)))
        with patch.object(evidence, 'safe_tree', side_effect=reversed_scan):
            reordered = evidence.project(evidence.normalize_behavioral(native, NAME))
        self.assertEqual(original, reordered)

    def test_known_original_unavailability_preserves_reported_measurements(self):
        native, public = self.public_bundle(True)
        path = next(public.glob('skills/*/behavioral/*/public-report.json'))
        data = evidence.read_json(path)
        values = copy.deepcopy([obs['custom']['measurements'] for obs in data['observations']])
        for ref in data['references']: ref['availability'] = 'unavailable'
        data['availability'].update(status='incomplete', reasons=['reference_unavailable'])
        write(path, data); shutil.rmtree(native)
        captured = analysis.capture_inputs([public]); result = analysis.validate_analysis(None, captured)
        record = next(r for r in captured.records.values() if r['kind'] == 'behavioral')
        self.assertEqual([obs['custom']['measurements'] for obs in record['observations']], values)
        self.assertIn('Original support is unavailable', report.render_report(result, captured).decode())
        rid = evidence.identity(record); saved = self.root / 'analysis/analysis.json'; write(saved, result)
        context = review_context(public, saved, NAME, rid)
        self.assertEqual(context['analysis']['behavioral_results'][0]['custom']['assurance']['execution_authentication'], 'not_established')

    def test_changed_runtime_policy_and_unknown_namespace_fail_admission(self):
        for change in ('policy', 'agent', 'evaluator', 'namespace', 'unscoreable-zero', 'cache'):
            with self.subTest(change=change):
                target = self.root / change; shutil.copytree(self.base / 'True/native', target)
                run = target / 'results' / NAME / 'synthetic-control'
                path = next(run.glob('codex/with-skill/trials/pester-001*/result.json'))
                trial = evidence.read_json(path); reward_path = path.with_name('reward.json'); reward = evidence.read_json(reward_path)
                capture = evidence.read_json(target / evidence.CUSTOM_CAPTURE)
                if change == 'policy': trial['config']['timeout_multiplier'] = 1.0
                elif change == 'agent': trial['agent_info']['version'] = '0.155.0'
                elif change == 'evaluator': capture['evaluator_version'] = '0.6.0'
                elif change == 'namespace': reward['custom_metrics']['forged_metric'] = 1
                elif change == 'unscoreable-zero':
                    reward['evaluation_status'] = 'failed'; reward['details']['outcome']['classification'] = 'unsupported'
                else: trial['agent_result'].update(n_input_tokens=1, n_cache_tokens=2)
                write(path, trial); write(reward_path, reward); write(target / evidence.CUSTOM_CAPTURE, capture)
                with self.assertRaises((ValueError, KeyError)): evidence.normalize_behavioral(target, NAME)

    def test_native_input_guards_survive_projection_and_reject_late_tampering(self):
        native, run, record = self.normalize(True)
        public = evidence.project(record)
        path = next(run.glob('codex/with-skill/trials/*/reward.json'))
        raw = path.read_bytes(); path.write_bytes(raw + b' ')
        with self.assertRaises(ValueError):
            evidence.write_outputs({'public-report.json': public}, self.root / 'rejected', ROOT, native,
                                   input_guards=evidence.record_guards(public))
        self.assertFalse((self.root / 'rejected').exists())

    def test_invalid_public_bundle_and_saved_analysis_are_rejected(self):
        native, public = self.public_bundle(True)
        captured = analysis.capture_inputs([public]); result = analysis.validate_analysis(None, captured)
        modified = copy.deepcopy(result)
        run = next(s for s in modified['skills'] if s['skill'] == NAME)['behavioral_results'][0]
        run['custom']['metrics'][0]['with_minus_without']['value'] = '0.5'
        with self.assertRaises(ValueError): analysis.validate_analysis(modified, captured)
        extra = public / 'protected-fixture.txt'; extra.write_text('not a public member')
        with self.assertRaises(ValueError): analysis.capture_inputs([public])

    def test_registered_old_profile_remains_interpretable_when_active_profile_changes(self):
        native, run, value = self.normalize(True)
        public = evidence.project(value)
        registry = evidence.custom_registry()
        old_id = evidence.custom_contract(NAME, purpose='benchmark')[0]['id']
        registry['profiles']['pester-future-control-v2'] = copy.deepcopy(registry['profiles'][old_id])
        registry['profiles']['pester-future-control-v2']['id'] = 'pester-future-control-v2'
        registry['active_profiles'][NAME] = 'pester-future-control-v2'
        with patch.object(evidence, 'custom_registry', return_value=registry):
            evidence.validate_public(public)
            self.assertEqual(public['custom']['profile_id'], old_id)
            self.assertNotEqual(evidence.custom_contract(NAME)[2], public['custom']['contract_digest'])

    def test_native_exception_classification_and_missing_reward_do_not_become_zero(self):
        native, run = self.native()
        path = next(run.glob('codex/with-skill/trials/pester-003__attempt2/result.json'))
        value = evidence.read_json(path); value['exception_info'] = {'exception_type': 'VerifierTimeoutError'}; write(path, value)
        public = evidence.project(evidence.normalize_behavioral(native, NAME))
        row = next(obs for obs in public['observations'] if obs['case_id'] == 'pester-003' and obs['arm'] == 'with_skill' and obs['attempt'] == 2)
        self.assertEqual(row['custom']['outcome'], 'timeout')
        self.assertTrue(all(m['value'] is None for m in row['custom']['measurements']))
        (run / 'codex/with-skill/trials/pester-001__attempt1/reward.json').unlink()
        incomplete = evidence.project(evidence.normalize_behavioral(native, NAME))
        self.assertIn('case_details_missing', incomplete['availability']['reasons'])

    def test_dataset_identity_excludes_target_revision_and_staging_nonce(self):
        capture = evidence.read_json(self.base / 'True/native' / evidence.CUSTOM_CAPTURE)
        before = evidence.custom_staged_inputs(capture['tasks'], capture['purpose'])
        changed = copy.deepcopy(capture['tasks'])
        for task in changed:
            task['members']['tests/entry.json'] = evidence.identity('different staging metadata')
            for key in list(task['members']):
                if key.startswith('environment/skills/'):
                    task['members'][key] = evidence.identity('candidate skill revision')
        self.assertEqual(evidence.custom_staged_inputs(changed, capture['purpose']), before)
        changed[0]['members']['environment/input/README.md'] = evidence.identity('changed case input')
        with self.assertRaisesRegex(ValueError, 'input drift'):
            evidence.custom_staged_inputs(changed, capture['purpose'])

    def test_history_and_custom_cross_run_stay_disabled(self):
        native, public = self.public_bundle(True)
        captured = analysis.capture_inputs([public])
        original = next(record for record in captured.records.values() if record['kind'] == 'behavioral')
        second = copy.deepcopy(original); second['run_id'] = 'synthetic-second'
        a, b = evidence.identity(original), evidence.identity(second)
        records = {a: original, b: second}
        results = {key: analysis.behavioral_result(key, record, analysis.analyze_cases(record, analysis.case_index(record))) for key, record in records.items()}
        conditions = {key: analysis.condition_identity(record) for key, record in records.items()}
        comparison = analysis.cross_run(a, b, records, results, conditions)
        self.assertEqual(comparison['classification'], 'custom_comparison_deferred')
        self.assertTrue(all(m['right_minus_left'] is None for m in comparison['native_metrics']))
        with self.assertRaisesRegex(ValueError, 'cannot publish history'): reports.publish_metrics(ROOT, self.root, NAME)
        with self.assertRaisesRegex(ValueError, 'cannot publish history'): reports.validate_metrics({}, ROOT, NAME, '0' * 40)


if __name__ == '__main__': unittest.main()

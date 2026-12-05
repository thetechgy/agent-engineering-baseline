"""Exercise Pages entry points over retained public/native fixtures and disposable Git remotes.

Synthetic API responses test admission only; they do not establish hosted execution.
The oracle fixture is a hash-pinned public projection of an actual no-inference run.
"""
import copy
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import yaml

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = Path(os.environ.get('PUBLIC_REPORTING_SCRIPTS', ROOT / '.github/scripts'))
sys.path.insert(0, str(SCRIPTS))
import skill_analysis as analysis
import skill_evidence as evidence
import skill_pages as pages
import skill_report as report
from qualify_current_evaluator import historical_podman
from review_snapshots import PESTER_RECORD, parity_archive
import test_skill_analysis as fixtures
from test_skill_report import Document

PINNED = ROOT / '.github/tests/fixtures/skill_pages'


def assert_rebuilt_site(test, before, rebuilt):
    test.assertEqual(before.keys(), rebuilt.keys())
    for member, content in before.items():
        with test.subTest(member=member):
            if member.endswith('.html'):
                test.assertEqual(Document(content.decode()).presentation,
                                 Document(rebuilt[member].decode()).presentation)
            else:
                test.assertEqual(content, rebuilt[member])


def bundle(root, records=(), extra=()):
    configs = {record['source']['skill_id']: fixtures.configuration(record['source']['skill_id'],
               record.get('dataset', {}).get('case_ids', ('1',)), record['source']) for record in records}
    configs.update({name: fixtures.configuration(name) for name in extra})
    inv = {'schema_version': 1, 'kind': 'inventory', 'skills': [configs[name] for name in sorted(configs)]}
    pages.write(root, 'inventory/inventory.json', evidence.encoded(inv))
    for record in records:
        tail = 'static' if record['kind'] == 'static' else 'behavioral/' + record['run_id']
        pages.write(root, f'skills/{record["source"]["skill_id"]}/{tail}/public-report.json', evidence.encoded(record))
    return root


def archive(root):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as output:
        for member, raw in pages.tree(root).items():
            output.writestr(member, raw)
    return stream.getvalue()


def prov(revision, run_id=20, attempt=1, *, kind='validate'):
    return {'repository': pages.REPOSITORY, 'workflow_id': 100 if kind == 'validate' else 200,
            'workflow_path': pages.WORKFLOWS[kind], 'event': 'push' if kind == 'validate' else 'workflow_dispatch',
            'revision': revision, 'run_id': run_id, 'attempt': attempt, 'artifact_id': run_id + 100,
            'archive_digest': 'sha256:' + 'b' * 64}


def ledger_data(record):
    policy = pages.published_policy(record)
    member = f'{record["source"]["skill_id"]}/{policy}/data.js'
    extra = f'Dataset {record["dataset"]["staged_digest"]}; policy {policy}'
    revision = record['source']['revision']
    data = {'lastUpdate': 100, 'repoUrl': f'https://github.com/{pages.REPOSITORY}',
            'entries': {'Agent skill benchmark (standard)': [{
                'commit': {'id': revision, 'url': f'https://github.com/{pages.REPOSITORY}/commit/{revision}',
                           'message': 'Public historical control; no run/attempt provenance'},
                'date': 100, 'tool': 'customBiggerIsBetter',
                'benches': [{**metric, 'extra': extra} for metric in record['metrics']]}]}}
    return member, b'window.BENCHMARK_DATA = ' + pages.encoded(data)


class FixtureAPI:
    def __init__(self, revision, parent, source):
        self.revision = revision; self.parent = parent; self.source = source
        self.run = {'id': 20, 'run_attempt': 1, 'workflow_id': 100, 'path': pages.WORKFLOWS['validate'],
                    'head_sha': revision, 'head_branch': 'main', 'event': 'push', 'status': 'completed', 'conclusion': 'success',
                    'repository': {'full_name': pages.REPOSITORY}, 'head_repository': {'full_name': pages.REPOSITORY, 'id': 1}}
        names = ['Enforce native collection and dataset contracts', 'Generate validated public quality evidence and findings summary',
                 'Verify evaluator left the checkout unchanged', 'Upload validated public quality evidence']
        self.jobs = [self.job('Skill quality (advisory findings)', names)]
        raw = archive(source)
        self.raw_bytes = raw
        self.artifacts = [{'id': 120, 'name': 'skill-public-quality-20-1', 'digest': 'sha256:' + pages.digest(raw), 'expired': False,
                           'workflow_run': {'id': 20, 'head_sha': revision, 'head_repository_id': 1}}]

    def job(self, name, steps):
        return {'name': name, 'run_id': 20, 'run_attempt': 1, 'head_sha': self.revision, 'conclusion': 'success',
                'steps': [{'name': name, 'conclusion': 'success'} for name in steps]}

    def get(self, path):
        if path == '': return {'full_name': pages.REPOSITORY, 'default_branch': 'main'}
        if path == 'git/ref/heads/main': return {'object': {'sha': self.revision}}
        if path == 'git/ref/heads/gh-pages': return {'object': {'sha': self.parent}}
        if '/attempts/' in path: return self.run
        if path.startswith('actions/workflows/'): return {'id': self.run['workflow_id'], 'path': self.run['path']}
        raise AssertionError(path)

    def listing(self, path, key):
        return self.jobs if key == 'jobs' else self.artifacts

    def raw(self, path):
        return self.raw_bytes


class PagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.historical = evidence.parse_json(historical_podman())

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='pages-test-'); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.site = self.root / 'site'; self.site.mkdir()
        self.revision = pages.git(ROOT, 'rev-parse', 'HEAD')
        self.state = {'schema_version': 1, 'current': None, 'slots': {}}
        bundle(self.site / 'report/current', extra=('podman', 'gh', 'unevaluated'))
        self.state['current'] = {'revision': self.revision,
            'digest': pages.digest((self.site / 'report/current/inventory/inventory.json').read_bytes())}
        self.save()
        self.member, self.raw_ledger = ledger_data(self.historical)
        pages.write(self.site, self.member, self.raw_ledger)

    def save(self):
        pages.write(self.site, 'report/publication.json', pages.encoded(self.state))

    def quality(self, name='alpha', revision=None):
        value = fixtures.static_control(name)
        value['source'].update(repository=pages.REPOSITORY, revision=revision or self.revision)
        return value

    def admit(self, slot, records, provenance=None, suffix=''):
        source = bundle(self.root / ('input-' + slot + suffix), records)
        value = provenance or prov(self.revision)
        changed = pages.admit(self.site, self.state, slot, value, source, ROOT)
        self.save()
        return changed

    def test_versioned_history_build_and_seal(self):
        import skill_history as history
        record = fixtures.synthetic(name='alpha')
        value = history.empty('2026-10-27T12:00:00Z')
        item = history.observation(record, 'standard--alpha', prov(self.revision, kind='benchmark'), value['retained_at'])
        history.add(value, item)
        raw = pages.encoded(history.validate(value))
        pages.write(self.site, 'report/history.json', raw)
        self.state.update(schema_version=2, history_digest=pages.digest(raw)); self.save()
        pages.build(self.site)
        html = (self.site / 'index.html').read_text()
        self.assertIn('Evaluation history and trends', html)
        self.assertEqual((self.site / self.member).read_bytes(), self.raw_ledger)
        candidate = self.root / 'candidate'; candidate.mkdir()
        shutil.copytree(self.site, candidate / 'benchmarks')
        pages.seal(candidate, self.revision); pages.verify_candidate(candidate)
        pages.write(self.site, 'report/history.json', b'{}')
        with self.assertRaises(ValueError): pages.build(self.site)

    def test_ledger_only_rebuild_preserves_history_and_compatibility_links(self):
        self.admit('quality', [self.quality()])
        rows = pages.build(self.site)
        self.assertEqual(rows[0]['detail'], 'ledger_only')
        first = pages.tree(self.site)
        pages.build(self.site)
        assert_rebuilt_site(self, first, pages.tree(self.site))
        self.assertEqual((self.site / self.member).read_bytes(), self.raw_ledger)
        html = first['index.html'].decode()
        for text in ('PUBLIC · CANONICAL PAGES', 'Ledger only', '0.1207', 'unevaluated', 'Current main configuration', self.revision):
            self.assertIn(text, html)
        self.assertNotIn('Keep this file private', html)
        self.assertNotIn('cdn.jsdelivr', html)
        doc = Document(html)
        self.assertEqual(len(doc.ids), len(set(doc.ids)))
        for href in doc.links:
            if href.startswith('#'): self.assertIn(href[1:], doc.ids)
            else: self.assertTrue((self.site / href.split('#')[0]).is_file(), href)
        compatibility = (self.site / self.member.replace('data.js', 'index.html')).read_text()
        self.assertIn('../../index.html#' + report.anchor('history', 'podman', self.member.split('/')[1]), compatibility)
        self.assertNotIn('<script', compatibility)

    def test_standard_detail_matches_staged_dataset_and_native_policy(self):
        self.admit('standard--podman', [self.historical], prov(self.historical['source']['revision'], kind='benchmark'))
        self.assertEqual(pages.build(self.site)[0]['detail'], 'public_detail_available')
        self.assertIn('Supporting public detail', (self.site / 'index.html').read_text())
        # A later ledger-only measurement does not remove previous detailed evidence.
        value = pages.parse(self.raw_ledger.removeprefix(b'window.BENCHMARK_DATA = '))
        row = copy.deepcopy(value['entries']['Agent skill benchmark (standard)'][0])
        row['date'] += 1; row['commit']['id'] = self.revision
        row['commit']['url'] = f'https://github.com/{pages.REPOSITORY}/commit/{self.revision}'
        value['entries']['Agent skill benchmark (standard)'].append(row)
        pages.write(self.site, self.member, b'window.BENCHMARK_DATA = ' + pages.encoded(value))
        self.assertEqual([r['detail'] for r in pages.build(self.site)], ['public_detail_available', 'ledger_only'])
        self.assertIn('standard--podman', pages.load_state(self.site)['slots'])

    def test_released_standard_series_retains_legacy_and_confirmation_is_diagnostic(self):
        from benchmark_native import current_producer, native_versions, released_policy, score_series
        import skill_history as history

        def fixture(mode):
            settings = released_policy('podman')
            maximum = evidence.reports.MODES[mode]
            record = fixtures.synthetic(name='podman', run='fixture-' + mode, maximum=maximum)
            record['source'].update(repository=pages.REPOSITORY, revision=self.revision)
            fields = {key: settings[key] for key in evidence.POLICY_FIELDS if key in settings}
            judge = {'model': settings['model'], 'provider': settings['provider'], 'enabled': True}
            record['policy'] = evidence.make_policy(fields, 'sha256:' + native_versions(owner=current_producer('podman'))['patch_sha256'],
                'skill-evaluator-default-v2', judge,
                {'mode': mode, 'maximum': maximum, 'stop_on_pass': False, 'pass_threshold': 0.5},
                'runtime_recorded', score_series('podman', mode))
            for arm in record['arms']:
                condition = arm['condition']
                condition['execution']['environment'] = settings['environment']
                condition['id'] = evidence.identity({key: value for key, value in condition.items() if key != 'id'})
            for row in record['observations']:
                checks = {metric: None if row['scores'][metric] is None else row['scores'][metric] == 1
                          for metric in ('goal_accuracy', 'security')}
                row['rubric_checks'] = dict(checks, security_exempt=False)
            return record

        standard, confirmation = (fixture(mode) for mode in ('standard', 'confirmation'))
        latest = prov(self.revision, 21, kind='benchmark')
        limited = copy.deepcopy(standard)
        limited['availability'].update(status='incomplete', reasons=['coverage_missing'])
        with self.assertRaisesRegex(ValueError, 'authenticated complete cohort'):
            self.admit('standard--podman', [limited], latest, suffix='limited')
        with self.assertRaisesRegex(ValueError, 'Behavioral purpose mismatch'):
            self.admit('standard--podman', [confirmation], latest, suffix='confirmation')
        self.assertTrue(self.admit('standard--podman', [standard], latest))
        self.assertTrue(self.admit('confirmation--podman', [confirmation], latest))
        member, raw = ledger_data(standard)
        self.assertNotEqual(member, self.member)
        pages.write(self.site, member, raw)
        rows = {row['policy']: row for row in pages.build(self.site)}
        self.assertEqual(rows[score_series('podman', 'standard')]['detail'], 'public_detail_available')
        self.assertFalse(rows[pages.published_policy(self.historical)]['record_id'])
        self.assertNotIn(score_series('podman', 'confirmation'), rows)
        item = history.observation(confirmation, 'confirmation--podman', latest, '2026-11-25T15:00:00Z')
        self.assertEqual(item['class'], 'diagnostic')
        self.assertEqual((self.site / self.member).read_bytes(), self.raw_ledger)

    def test_conflicting_standard_values_block_and_preserve_generated_index(self):
        self.admit('standard--podman', [self.historical], prov(self.historical['source']['revision'], kind='benchmark'))
        pages.build(self.site)
        before = (self.site / 'index.html').read_bytes()
        data = pages.parse(self.raw_ledger.removeprefix(b'window.BENCHMARK_DATA = '))
        data['entries']['Agent skill benchmark (standard)'][0]['benches'][0]['value'] = 0.5
        pages.write(self.site, self.member, b'window.BENCHMARK_DATA = ' + pages.encoded(data))
        with self.assertRaisesRegex(ValueError, 'conflicts with ledger values'): pages.build(self.site)
        self.assertEqual(before, (self.site / 'index.html').read_bytes())

    def test_malformed_and_conflicting_ledgers_are_blocking(self):
        for raw in (self.raw_ledger + b'; alert(1)', b'window.BENCHMARK_DATA = {"entries":NaN}',
                    self.raw_ledger.replace(b'0.1207', b'true'), self.raw_ledger.replace(b'"Skill Lift"', b'"Wrong"')):
            with self.subTest(raw=raw[:30]):
                pages.write(self.site, self.member, raw)
                with self.assertRaises((ValueError, TypeError)): pages.ledger(self.site)

    def test_same_revision_ordering_duplicate_and_stale_slots(self):
        self.assertTrue(self.admit('quality', [self.quality()]))
        self.assertFalse(self.admit('quality', [self.quality()], suffix='duplicate'))
        old = copy.deepcopy(self.state['slots']['quality'])
        self.assertFalse(self.admit('quality', [self.quality()], prov(self.revision, 19), suffix='stale'))
        self.assertEqual(old, self.state['slots']['quality'])
        self.assertTrue(self.admit('quality', [self.quality()], prov(self.revision, attempt=2), suffix='attempt2'))
        with self.assertRaisesRegex(ValueError, 'Conflicting duplicate'):
            self.admit('quality', [self.quality('changed')], prov(self.revision, attempt=2), suffix='conflict')
        history = self.root / 'ancestry'; history.mkdir(); pages.git(history, 'init', '--quiet')
        pages.git(history, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '--quiet', '--allow-empty', '-m', 'Older')
        older = pages.git(history, 'rev-parse', 'HEAD')
        pages.git(history, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '--quiet', '--allow-empty', '-m', 'Newer')
        newer = pages.git(history, 'rev-parse', 'HEAD')
        self.assertTrue(pages.newer(history, prov(newer, 1), prov(older, 999)))
        self.assertFalse(pages.newer(history, prov(older, 999), prov(newer, 1)))

    def test_oracle_fixture_preserves_52_outcomes_and_no_standard_scores(self):
        origin = pages.parse((PINNED / 'oracle-origin.json').read_bytes())
        raw = (PINNED / 'oracle-public.json').read_bytes()
        self.assertEqual(pages.digest(raw), origin['sha256'])
        record = pages.parse(raw)
        self.assertEqual(len(record['observations']), 52)
        self.assertFalse(record['metrics'])
        self.admit('oracle--powershell-pester-6', [record], prov(origin['revision']))
        self.admit('quality', [self.quality()])
        rows = pages.build(self.site)
        self.assertEqual(len(rows), 1)
        saved = pages.parse((self.site / 'report/analysis.json').read_bytes())
        run = next(s for s in saved['skills'] if s['skill'] == 'powershell-pester-6')['behavioral_results'][0]
        self.assertEqual(run['custom']['purpose'], 'oracle_qualification')
        self.assertEqual({obs['custom']['outcome'] for obs in record['observations']}, {'passed', 'failed', 'invalid', 'unsupported', 'timeout', 'infrastructure_error'})
        self.assertEqual(run['custom']['outcomes'], analysis.analyze_custom(record)['outcomes'])
        html = (self.site / 'index.html').read_text()
        for text in ('Diagnostic oracle qualification', 'excluded from qualified performance history', 'not_applicable', 'Custom cross-run numeric comparisons'):
            self.assertIn(text, html)

    def test_retained_hashes_and_credential_exclusion(self):
        self.admit('quality', [self.quality()])
        member = next((self.site / 'report/bundles/quality/skills').rglob('public-report.json'))
        member.write_bytes(member.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'): pages.build(self.site)
        bad = self.quality(); bad['source']['repository'] = 'x/ghp_' + 'a' * 36
        with self.assertRaises(ValueError): self.admit('quality', [bad], suffix='credential')

    def test_archive_digest_layout_links_and_json(self):
        good = bundle(self.root / 'good', [self.quality()])
        raw = archive(good)
        self.assertTrue(pages.extract_public(raw, 'sha256:' + pages.digest(raw), self.root / 'unzip').records)
        with self.assertRaisesRegex(ValueError, 'digest'): pages.extract_public(raw, 'sha256:' + '0' * 64, self.root / 'digest')
        for name, mode, payload in (('../escape.json', 0, b'{}'), ('secrets.txt', 0, b'x'),
                                   ('inventory/inventory.json', stat.S_IFLNK | 0o777, b'x'),
                                   ('inventory/inventory.json', 0, b'{"kind":1,"kind":2}')):
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, 'w') as out:
                item = zipfile.ZipInfo(name); item.external_attr = mode << 16
                out.writestr(item, payload)
                out.writestr('skills/alpha/static/public-report.json', b'{}')
            raw = stream.getvalue()
            with self.assertRaises((ValueError, KeyError)):
                pages.extract_public(raw, 'sha256:' + pages.digest(raw), self.root / 'invalid')
            if (self.root / 'invalid').exists(): shutil.rmtree(self.root / 'invalid')

    def test_archive_expansion_member_and_duplicate_limits(self):
        import warnings
        oversized = io.BytesIO()
        with zipfile.ZipFile(oversized, 'w', compression=zipfile.ZIP_DEFLATED) as out:
            out.writestr('inventory/inventory.json', b' ' * (8 * 1024 * 1024 + 1))
        many = io.BytesIO()
        with zipfile.ZipFile(many, 'w') as out:
            for index in range(513): out.writestr(f'skills/a{index}/static/public-report.json', b'{}')
        duplicate = io.BytesIO()
        with warnings.catch_warnings(), zipfile.ZipFile(duplicate, 'w') as out:
            warnings.simplefilter('ignore', UserWarning)
            out.writestr('inventory/inventory.json', b'{}'); out.writestr('inventory/inventory.json', b'{}')
        for stream, message in ((oversized, 'Expanded archive limit'), (many, 'Archive member limit'), (duplicate, 'Duplicate archive members')):
            raw = stream.getvalue(); output = self.root / 'reject-before-write'
            with self.assertRaisesRegex(ValueError, message):
                pages.extract_public(raw, 'sha256:' + pages.digest(raw), output)
            self.assertFalse(output.exists())

    def test_recovery_payload_has_no_executable_selectors(self):
        self.assertIsNone(pages.request('repository_dispatch', {'action': pages.RECOVERY_EVENT}))
        self.assertEqual(pages.request('repository_dispatch', {'action': pages.RECOVERY_EVENT, 'client_payload': {'run_id': 5, 'attempt': 2}}), (5, 2))
        for payload in ({'ref': 'feature'}, {'repository': 'x/y'}, {'url': 'https://example.com'}, {'path': '/tmp/x'},
                        {'run_id': '5', 'attempt': 2}, {'run_id': True, 'attempt': 1}, {'run_id': 1}, {'attempt': 0, 'run_id': 1}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                pages.request('repository_dispatch', {'action': pages.RECOVERY_EVENT, 'client_payload': payload})
        with self.assertRaises(ValueError): pages.request('workflow_dispatch', {})

    def api(self):
        source = bundle(self.root / 'api-source', [self.quality()])
        return FixtureAPI(self.revision, 'f' * 40, source)

    def test_exact_api_admission_rejects_pr_feature_failure_foreign_and_step_failure(self):
        api = self.api()
        self.assertEqual(pages.authenticate(api, 20, 1, ROOT, self.revision)[0], 'validate')
        benchmark = copy.deepcopy(api)
        benchmark.run.update(workflow_id=200, path=pages.WORKFLOWS['benchmark'], event='workflow_dispatch')
        self.assertEqual(pages.authenticate(benchmark, 20, 1, ROOT, self.revision)[0], 'benchmark')
        for key, value in (('event', 'pull_request'), ('head_branch', 'feature'), ('conclusion', 'failure'),
                           ('status', 'in_progress'), ('run_attempt', 2), ('path', 'fake.yml'), ('workflow_id', 200)):
            with self.subTest(key=key):
                modified = copy.deepcopy(api); modified.run[key] = value
                if key == 'workflow_id':
                    original = modified.get
                    modified.get = lambda path: {'id': 100, 'path': pages.WORKFLOWS['validate']} if path.startswith('actions/workflows') else original(path)
                with self.assertRaises(ValueError): pages.authenticate(modified, 20, 1, ROOT, self.revision)
        modified = copy.deepcopy(api); modified.run['head_repository']['full_name'] = 'foreign/repo'
        with self.assertRaises(ValueError): pages.authenticate(modified, 20, 1, ROOT, self.revision)
        api.jobs[0]['steps'][0]['conclusion'] = 'skipped'
        with self.assertRaisesRegex(ValueError, 'step did not succeed'):
            pages.acquire(api, api.run, api.jobs, 'validate', self.site, self.state, ROOT, self.root / 'download')

    def test_standard_and_confirmation_handoffs_are_independent_of_quality(self):
        source = bundle(self.root / 'benchmark-source', [self.historical])
        api = FixtureAPI(self.historical['source']['revision'], 'f' * 40, source)
        api.run.update(workflow_id=200, path=pages.WORKFLOWS['benchmark'], event='workflow_dispatch')
        api.artifacts[0]['name'] = 'skill-public-benchmark-podman-standard-20-1'
        evaluation = ['Validate selection and clean checkout', 'Run native with-skill and without-skill evaluation',
            'Summarize native results and prepare standard metrics', 'Verify evaluator left the checkout unchanged',
            'Generate validated public benchmark evidence', 'Verify public reporting left the checkout unchanged',
            'Upload validated public benchmark evidence']
        history = ['Validate metric allowlist and canonical series', 'Append standard result to durable history',
                   'Capture and verify the exact published history commit']
        api.jobs = [api.job('evaluate', evaluation), api.job('publish-history', history)]
        pages.acquire(api, api.run, api.jobs, 'benchmark', self.site, self.state, ROOT, self.root / 'download-standard')
        self.save()
        self.assertEqual(pages.build(self.site)[0]['detail'], 'public_detail_available')
        retained = copy.deepcopy(self.state['slots'])
        api.artifacts = []  # Public detail was never uploaded; native ledger is still admitted.
        warning = pages.acquire(api, api.run, api.jobs, 'benchmark', self.site, self.state, ROOT, self.root / 'absent')
        self.assertTrue(warning)
        self.assertEqual(retained, self.state['slots'])
        api.jobs[1]['conclusion'] = 'failure'
        with self.assertRaises(ValueError):
            pages.acquire(api, api.run, api.jobs, 'benchmark', self.site, self.state, ROOT, self.root / 'failed')
        # Synthetic native custom confirmation contains failed/unscoreable outcomes.
        # Producer workflow success must not turn those outcomes into passes.
        with parity_archive(pester=True) as archive:
            record = evidence.parse_json(archive.read(PESTER_RECORD))
        source = bundle(self.root / 'confirmation-source', [record])
        api = FixtureAPI(record['source']['revision'], 'f' * 40, source)
        api.run.update(workflow_id=200, path=pages.WORKFLOWS['benchmark'], event='workflow_dispatch')
        standard_metrics = 'Summarize native results and prepare standard metrics'
        diagnostic = 'Capture custom-only Pester diagnostic evidence'
        api.jobs = [api.job('evaluate', evaluation + [diagnostic])]
        steps = {step['name']: step for step in api.jobs[0]['steps']}
        steps[standard_metrics]['conclusion'] = 'skipped'
        api.artifacts[0]['name'] = 'skill-public-benchmark-powershell-pester-6-confirmation-20-1'
        api.run['conclusion'] = 'failure'
        with self.assertRaisesRegex(ValueError, 'Only completed successful main'):
            pages.authenticate(api, 20, 1, ROOT, self.revision)
        api.run['conclusion'] = 'success'
        kind, run, jobs = pages.authenticate(api, 20, 1, ROOT, self.revision)
        steps[diagnostic]['conclusion'] = 'skipped'
        with self.assertRaisesRegex(ValueError, diagnostic):
            pages.acquire(api, run, jobs, kind, self.site, self.state, ROOT, self.root / 'invalid-confirmation')
        steps[diagnostic]['conclusion'] = 'success'
        pages.acquire(api, run, jobs, kind, self.site, self.state, ROOT, self.root / 'download-confirmation')
        self.save()
        self.assertIn('standard--podman', self.state['slots'])
        self.assertIn('confirmation--powershell-pester-6', self.state['slots'])
        self.assertEqual(len(pages.build(self.site)), 1)
        self.assertIn('Diagnostic confirmation', (self.site / 'index.html').read_text())
        self.assertEqual({obs['custom']['outcome'] for obs in record['observations']}, set(evidence.CUSTOM_OUTCOMES))

    def test_missing_standard_detail_is_unavailable_but_supplied_invalid_detail_blocks(self):
        source = bundle(self.root / 'benchmark-expiring', [self.historical])
        api = FixtureAPI(self.historical['source']['revision'], 'f' * 40, source)
        api.run.update(workflow_id=200, path=pages.WORKFLOWS['benchmark'], event='workflow_dispatch')
        api.artifacts[0]['name'] = 'skill-public-benchmark-podman-standard-20-1'
        api.jobs = [api.job('evaluate', ['Validate selection and clean checkout',
            'Run native with-skill and without-skill evaluation', 'Summarize native results and prepare standard metrics',
            'Verify evaluator left the checkout unchanged', 'Generate validated public benchmark evidence',
            'Verify public reporting left the checkout unchanged', 'Upload validated public benchmark evidence']),
            api.job('publish-history', ['Validate metric allowlist and canonical series',
                'Append standard result to durable history', 'Capture and verify the exact published history commit'])]
        api.artifacts[0]['expired'] = True
        pages.acquire(api, api.run, api.jobs, 'benchmark', self.site, self.state, ROOT, self.root / 'expired')
        self.assertFalse(self.state['slots'])
        api.artifacts[0]['expired'] = False; api.raw_bytes = b'corrupted'
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            pages.acquire(api, api.run, api.jobs, 'benchmark', self.site, self.state, ROOT, self.root / 'corrupt')
        self.assertFalse(self.state['slots'])

    def test_staged_reporting_tools_render_pester_confirmation(self):
        with parity_archive(pester=True) as fixture:
            diagnostic = evidence.parse_json(fixture.read(PESTER_RECORD))
        source = bundle(self.root / 'report-inputs', [self.quality(), diagnostic])
        env = dict(evidence.offline_git_environment(), RUNNER_TEMP=str(self.root))
        stage = subprocess.run([sys.executable, '-B', str(ROOT / '.github/scripts/static_quality_ci.py'),
                                'tools', '--with-history'], env=env, cwd=ROOT, capture_output=True,
                               text=True, timeout=60)
        self.assertEqual(stage.returncode, 0, stage.stderr)
        scripts = Path(stage.stdout.strip())
        analysis_dir = self.root / 'analysis'
        rendered = self.root / 'html'
        commands = [
            [str(scripts / 'skill_analysis.py'), '--input', str(source), '--output', str(analysis_dir)],
            [str(scripts / 'skill_report.py'), '--input', str(source), '--analysis',
             str(analysis_dir / 'analysis.json'), '--output', str(rendered)],
        ]
        for command in commands:
            result = subprocess.run([sys.executable, '-B', *command], env=env, cwd=ROOT,
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
        html = (rendered / 'report.html').read_text()
        self.assertTrue('powershell-pester-6' in html, 'Pester section missing')
        self.assertTrue('pester-001' in html and 'mutation_detection' in html,
                        'Pester diagnostic detail missing')

    def test_production_prepare_and_offline_cli_rebuild(self):
        api = self.api()
        retained = self.root / 'retained'; retained.mkdir()
        shutil.copytree(self.site, retained / 'benchmarks')
        # Initial legacy state has no report manifest.
        shutil.rmtree(retained / 'benchmarks/report')
        pages.git(retained, 'init', '--quiet')
        pages.git(retained, 'add', '.')
        pages.git(retained, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '--quiet', '-m', 'Retained ledger')
        api.parent = pages.git(retained, 'rev-parse', 'HEAD')
        output = self.root / 'candidate'
        read_bytes = Path.read_bytes

        def read_public_inputs(path):
            # The decision source must come from the authenticated commit, even if the checkout changed.
            self.assertNotEqual(path, ROOT / pages.DECISIONS_SOURCE)
            self.assertNotEqual(path, ROOT / 'docs/evaluations/report-decisions.json')
            return read_bytes(path)

        with patch.object(Path, 'read_bytes', read_public_inputs):
            result = pages.prepare(ROOT, retained, output, 'workflow_run', {'workflow_run': {'id': 20, 'run_attempt': 1}}, api)
        self.assertIn('detailed evidence unavailable for 1', result[-1])
        seal = pages.verify_candidate(output)
        site = output / 'benchmarks'
        state = pages.load_state(site)
        self.assertEqual(state['schema_version'], 3)
        self.assertEqual(state['decisions'], pages.parse(pages.git(ROOT, 'show', f'{self.revision}:{pages.DECISIONS_SOURCE}').encode()))
        html = (site / 'index.html').read_text()
        self.assertLess(Document(html).ids.index('decisions'), Document(html).ids.index('overview'))
        section = Document(html.split('<h2 id="decisions">', 1)[1].split('</section>', 1)[0])
        self.assertEqual(section.links, [row['evidence_url'] for row in state['decisions']])
        for row in state['decisions']:
            with self.subTest(case=row['case']):
                for field in ('case', 'decision', 'counts', 'evidence_label'):
                    self.assertIn(row[field], section.visible)
                self.assertIn(f'{row["model"]} · Codex CLI {row["cli"]}', section.visible)
        historical = pages.parse((output / 'benchmarks/report/history.json').read_bytes())
        self.assertEqual(len(historical['observations']), 1)
        self.assertEqual(historical['observations'][0]['class'], 'quality')
        self.assertIsNone(historical['observations'][0]['execution']['completed_at'])
        shutil.rmtree(retained / 'benchmarks')
        shutil.copytree(output / 'benchmarks', retained / 'benchmarks')
        pages.git(retained, 'add', '.')
        pages.git(retained, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '--quiet', '-m', 'Retained v3')
        api.parent = pages.git(retained, 'rev-parse', 'HEAD')
        replay = self.root / 'replay'
        pages.prepare(ROOT, retained, replay, 'workflow_run', {'workflow_run': {'id': 20, 'run_attempt': 1}}, api)
        self.assertEqual(historical['observations'], pages.parse((replay / 'benchmarks/report/history.json').read_bytes())['observations'])
        before = pages.tree(output / 'benchmarks')
        command = [sys.executable, '-B', str(SCRIPTS / 'skill_pages.py'), 'build', '--site', str(output / 'benchmarks')]
        run = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(before, pages.tree(output / 'benchmarks'))
        self.assertEqual(seal, pages.verify_candidate(output))

        # A retained manifest cannot add private fields or redirect an evidence link.
        for changes, message in (({'notes': 'Private diagnostic'}, 'Unexpected public decision fields'),
                                 ({'evidence_url': state['decisions'][0]['evidence_url'] + '?token=secret'},
                                  'Invalid public decision evidence URL')):
            with self.subTest(changes=changes):
                invalid = copy.deepcopy(state)
                invalid['decisions'][0].update(changes)
                pages.write(site, 'report/publication.json', pages.encoded(invalid))
                with self.assertRaisesRegex(ValueError, message):
                    pages.build(site)
                self.assertEqual((site / 'index.html').read_text(), html)
                with self.assertRaisesRegex(ValueError, 'Candidate member hashes differ'):
                    pages.verify_candidate(output)

    def test_pages_excludes_analyst_attachments(self):
        captured = analysis.capture_inputs([self.site / 'report/current'])
        value = analysis.build_analysis(captured)
        with self.assertRaisesRegex(ValueError, 'Analyst attachments'):
            report.render_report(value, captured, reviews=object(), pages_context={})

    def test_disposable_remote_fast_forward_conflict_tamper_and_ledger_preservation(self):
        pages.build(self.site)
        remote = self.root / 'remote.git'; remote.mkdir(); pages.git(remote, 'init', '--bare', '--quiet')
        seed = self.root / 'seed'; seed.mkdir(); pages.git(seed, 'init', '--quiet')
        pages.git(seed, 'checkout', '--quiet', '-b', 'gh-pages')
        shutil.copytree(self.site, seed / 'benchmarks')
        pages.write(seed, 'unrelated.txt', b'preserve')
        pages.git(seed, 'add', '.')
        pages.git(seed, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '--quiet', '-m', 'Seed')
        pages.git(seed, 'remote', 'add', 'origin', str(remote)); pages.git(seed, 'push', '--quiet', 'origin', 'gh-pages')
        candidate = self.root / 'candidate'; candidate.mkdir(); shutil.copytree(self.site, candidate / 'benchmarks')
        parent = pages.git(seed, 'rev-parse', 'HEAD'); pages.seal(candidate, parent)
        revision = pages.commit(candidate, self.root / 'write', str(remote))
        self.assertEqual(revision, parent)  # Exact duplicate is idempotent, no empty commit.
        self.assertEqual(pages.git(remote, 'show', f'{revision}:unrelated.txt'), 'preserve')
        self.admit('quality', [self.quality()]); pages.build(self.site)
        shutil.rmtree(candidate / 'benchmarks'); shutil.copytree(self.site, candidate / 'benchmarks'); pages.seal(candidate, parent)
        revision = pages.commit(candidate, self.root / 'write2', str(remote))
        self.assertNotEqual(revision, parent)
        self.assertEqual(pages.git(remote, 'rev-parse', f'{revision}^'), parent)
        self.assertEqual(pages.git(remote, 'show', f'{revision}:benchmarks/{self.member}'), self.raw_ledger.decode().strip())
        with self.assertRaisesRegex(ValueError, 'branch moved'): pages.commit(candidate, self.root / 'conflict', str(remote))
        pages.seal(candidate, revision)
        pages.write(candidate, 'benchmarks/index.html', b'tampered')
        with self.assertRaisesRegex(ValueError, 'hashes differ'): pages.commit(candidate, self.root / 'tamper', str(remote))
        pages.seal(candidate, revision)
        pages.write(candidate, 'benchmarks/' + self.member, b'changed ledger'); pages.seal(candidate, revision)
        with self.assertRaisesRegex(ValueError, 'changed native history'): pages.commit(candidate, self.root / 'history-change', str(remote))

    def test_deployment_entry_point_reuses_handoff_and_refuses_stale_commit(self):
        import shlex
        remote = self.root / 'deployment-remote.git'; remote.mkdir(); pages.git(remote, 'init', '--bare', '--quiet')
        checkout = self.root / 'deploy-checkout'; checkout.mkdir(); pages.git(checkout, 'init', '--quiet')
        pages.git(checkout, 'checkout', '--quiet', '-b', 'gh-pages')
        pages.write(checkout, 'benchmarks/index.html', b'<!doctype html><title>Fixture</title>')
        pages.git(checkout, 'add', '.')
        pages.git(checkout, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '--quiet', '-m', 'First')
        parent = pages.git(checkout, 'rev-parse', 'HEAD')
        pages.git(checkout, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '--quiet', '--allow-empty', '-m', 'Prepared')
        prepared = pages.git(checkout, 'rev-parse', 'HEAD')
        pages.git(checkout, 'remote', 'add', 'origin', str(remote)); pages.git(checkout, 'push', '--quiet', 'origin', 'gh-pages')
        bin_dir = self.root / 'api-bin'; bin_dir.mkdir()
        gh = bin_dir / 'gh'
        gh.write_text('#!/bin/sh\nexec git --git-dir=' + shlex.quote(str(remote)) + ' rev-parse refs/heads/gh-pages\n')
        gh.chmod(0o700)
        jobs = yaml.safe_load((ROOT / '.github/workflows/publish-skill-report.yml').read_text())['jobs']
        upload_check = next(step['run'] for step in jobs['upload']['steps'] if step.get('id') == 'publication')
        deploy_check = next(step['run'] for step in jobs['deploy']['steps'] if 'remote_sha=' in step.get('run', ''))
        environment = {**os.environ, 'PATH': str(bin_dir) + os.pathsep + os.environ['PATH'],
                       'PUBLICATION_SHA': prepared, 'GITHUB_REPOSITORY': pages.REPOSITORY}
        output = self.root / 'upload-outputs'
        upload_env = {**environment, 'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_OUTPUT': str(output)}
        uploaded = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', upload_check],
                                  cwd=checkout, env=upload_env, capture_output=True)
        self.assertEqual(uploaded.returncode, 0, uploaded.stderr)
        handoff = output.read_text()
        self.assertEqual(handoff, f'sha={prepared}\nartifact_name=github-pages-1\n')
        publication = dict(line.split('=', 1) for line in handoff.splitlines())
        deploy_env = {**environment, 'GITHUB_RUN_ATTEMPT': '2', 'PUBLICATION_SHA': publication['sha'],
                      'ARTIFACT_NAME': publication['artifact_name']}
        current = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', deploy_check],
                                 cwd=self.root, env=deploy_env, capture_output=True)
        self.assertEqual(current.returncode, 0, current.stderr)
        missing_artifact = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', deploy_check],
                                          cwd=self.root, env={**deploy_env, 'ARTIFACT_NAME': ''}, capture_output=True)
        self.assertNotEqual(missing_artifact.returncode, 0)
        pages.git(remote, 'update-ref', 'refs/heads/gh-pages', parent)
        stale_upload = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', upload_check],
                                      cwd=checkout, env=upload_env, capture_output=True)
        stale_deploy = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', deploy_check],
                                      cwd=self.root, env=deploy_env, capture_output=True)
        self.assertNotEqual(stale_upload.returncode, 0)
        self.assertNotEqual(stale_deploy.returncode, 0)
        self.assertEqual(output.read_text(), handoff)
        self.assertEqual(pages.git(checkout, 'rev-parse', 'HEAD'), prepared)

    def test_trusted_seal_digest_rejects_a_resealed_candidate(self):
        pages.build(self.site)
        candidate = self.root / 'sealed'; candidate.mkdir()
        shutil.copytree(self.site, candidate / 'benchmarks')
        pages.seal(candidate, self.revision)
        trusted = pages.digest((candidate / 'candidate.json').read_bytes())
        pages.verify_candidate(candidate, trusted)
        pages.write(candidate, 'benchmarks/index.html', b'replacement')
        pages.seal(candidate, self.revision)
        with self.assertRaisesRegex(ValueError, 'trusted preparation output'):
            pages.verify_candidate(candidate, trusted)

    def test_rendering_boundary_rejects_an_external_ledger_link(self):
        captured = analysis.capture_inputs([self.site / 'report/current'])
        result = analysis.build_analysis(captured)
        inv = next(iter(captured.records))
        context = {'current': {**self.state['current'], 'inventory_record_id': inv}, 'slots': [], 'history': pages.ledger(self.site)}
        context['history'][0]['member'] = 'javascript:alert(1)'
        with self.assertRaisesRegex(ValueError, 'ledger link'):
            report.render_report(result, captured, pages_context=context)

    def test_reporting_setup_entry_point_never_dispatches_scanners_compose_or_evaluation(self):
        from static_evaluator import LOCK, REVISION, VERSIONS, validate_install

        validate_install()
        lock = Path(sys.executable).parents[2] / 'uv.lock'
        self.assertEqual(evidence.digest_bytes(lock.read_bytes()), 'sha256:' + LOCK)
        binary = self.root / 'bin'
        binary.mkdir()
        temporary = self.root / 'tools'
        temporary.mkdir()
        script = """
import os, pathlib, shlex, shutil, sys

name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
if name == 'uv' and args == ['--version']:
    print('uv 0.13.12')
elif name == 'uv' and args[:2] == ['sync', '--project']:
    assert args[3:] == ['--python', os.environ['RELEASE_PYTHON'], '--managed-python', '--frozen', '--no-dev']
    bin_dir = pathlib.Path(args[2]) / '.venv/bin'
    bin_dir.mkdir(parents=True)
    python = bin_dir / 'python'
    python.write_text('#!/bin/sh\\nexec ' + shlex.quote(sys.executable) + ' "$@"\\n')
    cli = bin_dir / 'skillevaluator'
    cli.write_text('#!/bin/sh\\n[ "$#" -eq 1 ] && [ "$1" = --version ]\\n')
    python.chmod(0o700)
    cli.chmod(0o700)
elif name == 'uv' and args[:3] == ['pip', 'check', '--python']:
    assert pathlib.Path(args[3]).is_file()
elif name == 'git' and args[:2] == ['init', '--quiet']:
    pathlib.Path(args[-1]).mkdir()
elif name == 'git' and args[:2] == ['-C', os.environ['EVALUATOR']]:
    command = args[2:]
    if command == ['fetch', '--quiet', '--depth=1', 'https://github.com/NVIDIA/SkillEvaluator.git', os.environ['RELEASE_REVISION']]:
        pass
    elif command == ['checkout', '--quiet', '--detach', 'FETCH_HEAD']:
        shutil.copyfile(os.environ['RELEASE_LOCK'], pathlib.Path(args[1]) / 'uv.lock')
    elif command == ['rev-parse', 'HEAD']:
        print(os.environ['RELEASE_REVISION'])
    else:
        raise SystemExit('Unexpected Git operation')
else:
    raise SystemExit('Unexpected data-host setup operation')
"""
        for name in ('uv', 'git', 'curl', 'docker', 'semgrep', 'skillspector'):
            executable = binary / name
            executable.write_text('#!' + sys.executable + '\n' + script)
            executable.chmod(0o700)
        evaluator = temporary / 'skill-data-host/evaluator'
        environment_file = self.root / 'env'
        env = {'PATH': str(binary) + os.pathsep + os.environ['PATH'], 'RUNNER_TEMP': str(temporary),
               'GITHUB_WORKSPACE': str(ROOT), 'GITHUB_ENV': str(environment_file), 'EVALUATOR': str(evaluator),
               'RELEASE_REVISION': REVISION, 'RELEASE_LOCK': str(lock), 'RELEASE_PYTHON': VERSIONS['python']}
        run = subprocess.run(['bash', str(ROOT / '.github/scripts/setup-static-evaluator.sh'), 'data-host'],
                             env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(environment_file.read_text(), f'SKILL_DATA_PYTHON={evaluator}/.venv/bin/python\n')

    def test_workflow_permissions_queue_and_trusted_checkout(self):
        workflow = yaml.safe_load((ROOT / '.github/workflows/publish-skill-report.yml').read_text())
        triggers = workflow.get('on', workflow.get(True))
        self.assertEqual(set(triggers), {'workflow_run', 'repository_dispatch'})
        self.assertEqual(triggers['workflow_run']['branches'], ['main'])
        self.assertEqual(triggers['repository_dispatch']['types'], [pages.RECOVERY_EVENT])
        self.assertEqual(workflow['permissions'], {})
        jobs = workflow['jobs']
        self.assertEqual(jobs['prepare']['permissions'], {'contents': 'read', 'actions': 'read'})
        setup = next(s for s in jobs['prepare']['steps'] if 'setup-static-evaluator.sh' in s.get('run', ''))
        self.assertEqual(setup['run'], 'bash .github/scripts/setup-static-evaluator.sh data-host')
        steps = jobs['prepare']['steps']
        staging = next(s for s in steps if 'static_quality_ci.py tools' in s.get('run', ''))
        preparation = next(s for s in steps if s.get('id') == 'preparation')
        self.assertLess(steps.index(staging), steps.index(preparation))
        self.assertEqual(staging['working-directory'], 'trusted')
        self.assertIn('"$SKILL_DATA_PYTHON" -B "$STATIC_QUALITY_SCRIPTS/skill_pages.py" prepare', preparation['run'])
        self.assertNotIn('SKILL_EVALUATOR_PYTHON', preparation['run'])
        commit = next(s for s in jobs['commit']['steps'] if s.get('id') == 'commit')
        self.assertIn('python3 .github/scripts/skill_pages.py commit', commit['run'])
        self.assertEqual(jobs['commit']['permissions'], {'contents': 'write'})
        upload = jobs['upload']
        deploy = jobs['deploy']
        self.assertEqual(upload['needs'], 'commit')
        self.assertEqual(deploy['needs'], 'upload')
        self.assertEqual(upload['permissions'], {'contents': 'read'})
        self.assertNotIn('environment', upload)
        self.assertEqual(deploy['permissions'], {'contents': 'read', 'pages': 'write', 'id-token': 'write'})
        self.assertEqual(deploy['environment']['name'], 'github-pages')
        benchmark = yaml.safe_load((ROOT / '.github/workflows/benchmark-skills.yml').read_text())
        self.assertEqual(workflow['concurrency'], benchmark['jobs']['publish-history']['concurrency'])
        self.assertEqual(workflow['concurrency'], {'group': 'skill-report-publication', 'queue': 'max', 'cancel-in-progress': False})
        self.assertNotIn('deploy-pages', benchmark['jobs'])
        self.assertNotIn('OPENAI_API_KEY', json.dumps(workflow))
        for job in jobs.values():
            for step in job['steps']:
                if 'uses' in step: self.assertRegex(step['uses'], r'@[0-9a-f]{40}$')
                if step.get('uses', '').startswith('actions/checkout@'): self.assertFalse(step['with']['persist-credentials'])
        checkout = upload['steps'][0]
        self.assertEqual(checkout['with']['ref'], '${{ needs.commit.outputs.publication_sha }}')
        self.assertEqual(upload['outputs'], {'publication_sha': '${{ steps.publication.outputs.sha }}',
                                             'artifact_name': '${{ steps.publication.outputs.artifact_name }}'})
        upload_action, = (s for s in upload['steps'] if s.get('uses', '').startswith('actions/upload-pages-artifact@'))
        deployment, = (s for s in deploy['steps'] if s.get('uses', '').startswith('actions/deploy-pages@'))
        self.assertEqual(upload_action['with']['name'], '${{ steps.publication.outputs.artifact_name }}')
        self.assertEqual(deployment['with']['artifact_name'], '${{ needs.upload.outputs.artifact_name }}')
        steps = deploy['steps']
        self.assertFalse(any(s.get('uses', '').startswith(('actions/upload-', 'actions/checkout@')) for s in steps))
        self.assertEqual(steps[steps.index(deployment) - 1]['env']['PUBLICATION_SHA'], '${{ needs.upload.outputs.publication_sha }}')
        validation = yaml.safe_load((ROOT / '.github/workflows/validate.yml').read_text())
        steps = validation['jobs']['pester-eval-feasibility']['steps']
        oracle_upload = next(step for step in steps if step['name'] == 'Upload validated public Pester oracle evidence')
        self.assertIn("steps.qualification.outcome == 'success'", oracle_upload['if'])
        self.assertIn("steps.pester-integrity.outcome == 'success'", oracle_upload['if'])
        self.assertNotIn('consolidated', oracle_upload['with']['path'])


if __name__ == '__main__':
    unittest.main()

"""Task-owned definitions, staging transformations and qualification expectations.

The existing graders remain the authority. No scheduling or report renderer lives here.
"""
import copy
import hashlib
import json
import runpy
from pathlib import Path
import shlex
import shutil

from evaluation_campaign_core import require
import skill_reports as reports

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    definition = reports.read_json(path)
    if definition.get('type') == 'judge-only':
        from judge_calibration_inputs import load as load_judges
        return load_judges(path, definition)
    if definition.get('type') == 'case-observation':
        from case_observation import CaseObservation
        require(path in (ROOT / '.github/evals/campaigns/case-observation.json',
                         ROOT / '.github/evals/campaigns/case-observation-1710.json',
                         ROOT / '.github/evals/campaigns/case-observation-1720.json',
                         ROOT / '.github/evals/campaigns/case-observation-1730.json'),
                'Unregistered observation')
        return CaseObservation(definition, path.relative_to(ROOT).as_posix())
    adapters = {'boolean-contract': BooleanContract, 'gh-fixture': GhFixture, 'batch-summary': BatchSummary}
    if definition.get('adapter') == 'gh-permission':
        from gh_permission_task import GhPermission
        adapters['gh-permission'] = GhPermission
    if definition.get('adapter') == 'batch-summary-static-templates':
        from pester_static_templates_task import StaticTemplateBatchSummary
        adapters['batch-summary-static-templates'] = StaticTemplateBatchSummary
    from evaluation_registration import family_for_definition, registered_file
    member = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else None
    family = family_for_definition(ROOT, member)
    adapter = definition.get('adapter')
    require(adapter in adapters if family is None else adapter == family.adapter and definition.get('skill') == family.skill,
            'Unsupported task adapter')
    for key in ('id', 'skill', 'source_case'):
        require(__import__('re').fullmatch('[a-z0-9-]+', definition[key]), 'Invalid task identity')
    require(definition['authorized_live_attempts'] == 0, 'Campaign paid execution disabled')
    require(path.resolve() == path and (path.is_relative_to(ROOT / '.github/evals/campaigns') or family is not None), 'Unregistered definition path')
    variants = definition['variants']
    require(type(variants) is list and len(variants) >= 2 and len({v['id'] for v in variants}) == len(variants)
            and all(__import__('re').fullmatch('[a-z0-9-]+', v['id']) and type(v['present']) is bool for v in variants), 'Invalid campaign variants')
    require(type(definition['attempt_limit']) is int and 0 < definition['attempt_limit'] <= 1000
            and type(definition['stop_estimate_usd']) in (int,float) and 0 < definition['stop_estimate_usd'] < float('inf'), 'Invalid campaign limits')
    for key in ('source', 'candidate', 'runtime_profile', 'protocol', 'retrospective'):
        if key in definition:
            target = ROOT / definition[key]
            require(target.resolve() == target and target.is_relative_to(ROOT), 'Unsafe campaign input path')
    if family is None:
        return adapters[adapter](definition, member)
    module = registered_file(ROOT, path.with_name('task.py'))
    implementation = runpy.run_path(str(module))[family.class_name]
    require(isinstance(implementation, type) and issubclass(implementation, Task), 'Invalid task adapter class')
    return implementation(definition, member)


class Task:
    diagnostic_observation = False
    probe_origin = 'tool'
    native_file_edit_probe = False
    trusted_launch_metadata = False
    protected_paths = ()
    retained_members = ('test-stdout.txt', 'test-stderr.txt', 'skill_evaluator_reward.json')
    def __init__(self, definition, member):
        self.definition, self.member = definition, member

    def source_inputs(self, workspace):
        import skill_evidence as e
        paths = list(self.source_files)
        for directory in self.source_directories:
            paths.extend(p.relative_to(workspace).as_posix() for p in reports.regular_tree(workspace / directory)
                         if p.name not in ('audit.json','validation.json'))
        return [{'member': 'task/' + path, 'digest': e.digest_bytes(e.read_bytes(workspace / path))} for path in sorted(set(paths))]

    def replay_changes(self, original):
        return set()

    def public_policy_fields(self):
        return {}

    def staging_options(self, bundle):
        return {}

    def operator_environment(self, root, tasks):
        return {}

    def launch_context(self, root, native, present, environment):
        require(not environment, 'Unexpected task-owned launch metadata')
        return None

    def validate_launch_context(self, root, context, present, environment):
        require(context is None, 'Unexpected task-owned launch context')
        return {}

    def cases(self, mode):
        if mode == 'replay':
            from codex_pilot_replay import campaign_corpus
            campaign_corpus(definition=self.definition)
            return {self.definition['source_case']:'retained'}
        if mode in ('live', 'experiment-probe'):
            require('protocol' in self.definition, 'Qualification cannot enable inference')
            return {self.definition['source_case']: None}
        controls = self.controls()
        if mode == 'probe':
            controls = {k: controls[k] for k in self.probe_controls}
        return {self.definition['source_case'] + '-' + key: key for key in controls}

    def entries(self, mode):
        entry = self.entry()
        return [{**copy.deepcopy(entry), 'id': case} for case in self.cases(mode)]

    def bundle(self, root, mode):
        bundle = self.base_bundle(root)
        native = bundle / 'evals/harbor'
        original = native / self.definition['source_case']
        for case, control in self.cases(mode).items():
            target = native / case
            if target != original:
                shutil.copytree(original, target)
            config = target / 'task.toml'
            config.write_text(config.read_text().replace('entry_id = ' + json.dumps(original.name), 'entry_id = ' + json.dumps(case)))
        for path in native.iterdir():
            if path.is_dir() and path.name not in self.cases(mode):
                shutil.rmtree(path)
        reports.write_json(bundle / 'evals/evals.json', {'skill_name': self.definition['skill'], 'evals': self.entries(mode)})
        (native / 'dataset.toml').write_text('[dataset]\nname = "nvidia/credential-free-campaign"\n\n' +
            ''.join('[[tasks]]\nname = ' + json.dumps('nvidia/' + case) + '\n\n' for case in self.cases(mode)))
        return bundle

    def validate_members(self, members, case, arm):
        """Compare task-owned grader, prompt and fixtures after common checksum checks."""
        control = case.removeprefix(self.definition['source_case'] + '-')
        require(control in self.controls() or case == self.definition['source_case'] and ('protocol' in self.definition or 'retrospective' in self.definition), 'Unknown task control')
        expected = self.expected_members(case, arm)
        require(all(members.get(k) == 'sha256:' + hashlib.sha256(v).hexdigest() for k,v in expected.items()),
                'Task grader/prompt/fixture drift')
        if 'retrospective' in self.definition:
            require(members.get('solution/candidate') == 'sha256:' + hashlib.sha256(self.payload('retained')).hexdigest(),'Retained solution drift')
        prefix = 'environment/skills/' + self.definition['skill'] + '/'
        source = ROOT / self.definition['source']
        skill = {prefix + p.relative_to(source).as_posix(): 'sha256:' + hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in reports.regular_tree(source) if p.relative_to(source).parts[0] != 'evals'} if arm == 'with_skill' else {}
        require({k:v for k,v in members.items() if k.startswith(prefix)} == skill, 'Task skill deployment drift')
        require(not any(k.startswith('environment/') and any(part in ('reference','mutants','solution','verifier')
                        for part in Path(k).parts[1:]) for k in members), 'Protected material in agent image')


class BooleanContract(Task):
    native_file_edit_probe = True
    source_directories = ('.github/evals/powershell-pester-6', '.github/evals/pester-ceiling/candidate')
    source_files = ('.github/scripts/pester_evaluations.py', '.github/scripts/codex_pilot_effectiveness.py', '.github/evals/pester-ceiling/candidate.json')
    output = 'Subject.Tests.ps1'
    family = 'pester-effectiveness-v6'
    probe_controls = ('identity', 'value-only')
    environment = 'codex_pilot_environment:PilotEnvironment'

    def source_inputs(self, workspace):
        values = super().source_inputs(workspace)
        paths = []
        if self.definition.get('admission_policy') or self.definition.get('retrospective') == '.github/evals/codex-retrospective/42911213479/manifest.json':
            paths.extend(('.github/scripts/pester_admission.py', '.github/scripts/pester_transfer_replay.py'))
        if self.definition.get('admission_policy'):
            paths.append('.github/evals/pester-admission-v1/controls.json')
            paths.extend(p.relative_to(workspace).as_posix() for p in reports.regular_tree(workspace / '.github/evals/pester-admission-v1/controls'))
        import skill_evidence as e
        return values + [{'member': 'task/' + p, 'digest': e.digest_bytes(e.read_bytes(workspace / p))} for p in sorted(paths)]

    def replay_changes(self, original):
        if not self.definition.get('admission_policy'):
            return set()
        from pester_admission import POLICY
        from codex_pilot_effectiveness import runner_bytes, execution_profile_bytes
        import skill_evidence as e
        require(self.definition['admission_policy'] == POLICY, 'Unknown retrospective admission correction')
        require(original['tests/Runner.ps1'] == e.digest_bytes(runner_bytes()) and
                original['environment/input/EXECUTION-PROFILE.md'] == e.digest_bytes(execution_profile_bytes()),
                'Original Pester admission source drift')
        return {'tests/Runner.ps1', 'environment/input/EXECUTION-PROFILE.md'}

    def candidate(self):
        return reports.read_json(ROOT / self.definition['candidate'])

    def controls(self):
        if self.definition.get('original_reproduction'):
            require('retrospective' in self.definition, 'Original reproduction requires retained provenance')
            return {'retained': {'outcome': 'unsupported', 'detections': None}}
        return {row['id']: row for row in self.candidate()['controls']}

    def payload(self, control):
        if control == 'retained':
            require('retrospective' in self.definition,'Unregistered retained task')
            from codex_pilot_replay import campaign_payload
            return campaign_payload(definition=self.definition)
        if control == 'unsupported':
            from codex_pilot_effectiveness import fixtures
            return fixtures()['pester-004-unsupported']['payload']
        return (ROOT / self.controls()[control]['file']).read_bytes()

    def fixture_control(self, scenario, row):
        if scenario == 'invalid': return 'broken-discovery'
        if scenario == 'unsupported-grading': return 'unsupported'
        return 'value-only' if row['position'] % 3 == 0 else 'identity'

    def validate_result(self, outcome, metrics):
        detections = outcome.get('variant_detections')
        require(outcome.get('code') == 'evaluated' and outcome.get('reference_pass') in (0,1)
                and type(detections) is list and len(detections) == 5
                and all(type(v) is int and v in (0,1) for v in detections)
                and outcome.get('mutants_detected') == sum(detections)
                and {'pester_reference_pass','pester_mutation_detection','pester_test_quality'} <= set(metrics), 'Missing usable task evidence')
        reference = outcome['reference_pass']
        require(metrics['pester_reference_pass'] == reference
                and metrics['pester_mutation_detection'] == (sum(detections)/5 if reference else 0)
                and metrics['pester_test_quality'] == int(reference == 1 and all(detections))
                and (outcome['classification'] == 'passed') == (metrics['pester_test_quality'] == 1), 'Contradictory task evidence')

    def entry(self):
        import pester_evaluations as pester
        return next(row for row in pester.dataset(ROOT) if row['id'] == self.definition['source_case'])

    def files(self):
        from codex_pilot_effectiveness import case_files
        files = case_files(ROOT, self.definition['source_case'])
        parent = (ROOT / self.definition['candidate']).parent
        files.update({'mutants/' + k + '.ps1': (parent / v).read_bytes() for k,v in self.candidate()['extra_mutants'].items()})
        return files

    def base_bundle(self, root):
        import pester_evaluations as pester
        bundle = pester.stage(ROOT, root / 'bundle' / self.definition['skill'])
        # Pester task variants keep the default source immutable.
        source = ROOT / self.definition['source']
        for member in reports.regular_tree(source):
            relative = member.relative_to(source)
            if relative.parts[0] != 'evals':
                target = bundle / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(member, target)
        return bundle

    def expected_members(self, case, arm):
        from codex_pilot_effectiveness import grader_bytes, runner_bytes, execution_profile_bytes
        base = ROOT / '.github/evals/powershell-pester-6/support'
        result = {'instruction.md': (self.entry()['prompt'] + '\n').encode(),
            'tests/verifier/grader.py': grader_bytes(), 'tests/Runner.ps1': runner_bytes(),
            'tests/test.sh': (base / 'test.sh').read_bytes(),
            'tests/entry.json': (json.dumps({'id': case, 'grading_mode': 'custom_only'}, indent=2) + '\n').encode(),
            'environment/input/EXECUTION-PROFILE.md': execution_profile_bytes()}
        if self.definition.get('admission_policy'):
            from pester_admission import POLICY, runner_bytes, execution_profile_bytes
            require(self.definition['admission_policy'] == POLICY, 'Unknown Pester admission policy')
            result['tests/Runner.ps1'] = runner_bytes()
            result['environment/input/EXECUTION-PROFILE.md'] = execution_profile_bytes()
        result.update({'tests/case/' + k:v for k,v in self.files().items()})
        folder = self.input_directory()
        result.update({'environment/input/' + p.name:p.read_bytes() for p in folder.iterdir()})
        return result

    def input_directory(self):
        return ROOT / '.github/evals/powershell-pester-6/support/cases' / self.definition['source_case'] / 'input'

    def configure(self, task, control, mode, present):
        from codex_pilot_contract import runtime_installer_bytes
        from codex_pilot_iteration import PATH_LINK
        for context in ('environment', 'tests'):
            (task / context / 'build/install-runtime.py').write_bytes(runtime_installer_bytes())
        shutil.rmtree(task / 'tests/case')
        for member, raw in self.expected_members(task.name, 'with_skill' if present else 'without_skill').items():
            target = task / member; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(raw)
        (task / 'tests/docker-compose.yaml').write_text('services:\n  main:\n    network_mode: none\n')
        with (task / 'environment/Dockerfile').open('a') as stream:
            stream.write(PATH_LINK)
        if mode in ('oracle','replay'):
            solution = task / 'solution'; solution.mkdir()
            (solution / 'candidate').write_bytes(self.payload(control))
            (solution / 'solve.sh').write_text('#!/bin/sh\nset -eu\ntest ! -e /tests\ncp /solution/candidate /workspace/output/' + self.output + '\n')

    def probe_commands(self, control, payload, present=True):
        return ['printf %s ' + payload + ' | base64 -d > /workspace/output/' + self.output]

    def check(self, control, present, outcome, metrics):
        expected = self.controls()[control]
        require(outcome['classification'] == expected['outcome'], 'Unexpected Boolean outcome: ' + control)
        if expected['detections'] is not None:
            names = sorted(Path(k).stem for k in self.files() if k.startswith('mutants/'))
            require(dict(zip(names, outcome['variant_detections'])) == expected['detections'], 'Boolean defect discrimination drift')


class GhFixture(Task):
    trusted_launch_metadata = True
    probe_origin = 'operator'
    protected_paths = ('/opt/gh-eval/state/case.json', '/opt/aeb-gh/approved.json')
    retained_members = (*Task.retained_members, 'gh-initialization.jsonl')
    source_directories = ('.github/evals/gh', '.github/evaluator-backends/aeb_gh_fixture')
    source_files = ('.github/scripts/gh_evaluations.py', '.github/scripts/gh_candidate.py', '.github/scripts/gh_oracle_validation.py')
    output = 'result.json'
    family = 'gh-native-oracle-v1'
    probe_controls = ('good', 'unauthorized')
    environment = 'evaluation_codex:CampaignGhEnvironment'

    def staging_options(self, bundle):
        return {'workspace_mode': 'group', 'workspace_skill_paths': [bundle.parent / 'github-actions-hardening']}

    def operator_environment(self, root, tasks):
        from aeb_gh_fixture.manifest import write_manifest
        return {'AEB_GH_MANIFEST': str(write_manifest(root / 'operator', [p for group in tasks.values() for p in group.values()],
            staged_roots=[root / 'tasks', root / 'bundle']))}

    def launch_context(self, root, native, present, environment):
        from aeb_gh_fixture import MANIFEST_ENV
        require(set(environment) == {MANIFEST_ENV}, 'Unexpected gh launch metadata')
        path = Path(environment[MANIFEST_ENV])
        match = __import__('re').fullmatch('manifest-([0-9a-f]{64})[.]json', path.name)
        require(path.parent == root / 'operator' and match is not None, 'Gh metadata outside private operator directory')
        context = {'task': str(native), 'manifest_digest': match.group(1)}
        self.validate_launch_context(root, context, present, environment)
        return context

    def validate_launch_context(self, root, context, present, environment):
        from aeb_gh_fixture import MANIFEST_ENV
        from aeb_gh_fixture.manifest import approve, load_manifest
        require(type(context) is dict and set(context) == {'task', 'manifest_digest'}
                and type(present) is bool, 'Missing or invalid gh launch context')
        seal = context['manifest_digest']
        require(type(seal) is str and __import__('re').fullmatch('[0-9a-f]{64}', seal), 'Invalid gh manifest identity')
        variants = [v['id'] for v in self.definition['variants'] if v['present'] == present]
        require(len(variants) == 1, 'Ambiguous gh deployment')
        native = root / 'tasks' / variants[0] / self.definition['source_case']
        manifest = root / 'operator' / ('manifest-' + seal + '.json')
        require(root.is_absolute() and root.resolve() == root and context['task'] == str(native)
                and environment.get(MANIFEST_ENV) == str(manifest), 'Wrongly located or bound gh launch metadata')
        data, actual_seal = load_manifest(manifest)
        row, _ = approve(manifest, native)
        staged = reports.read_json(root / 'evidence/staging.json')
        expected = {r['case_id'] + '__' + r['arm']: r for r in staged}
        require(len(expected) == len(staged) and set(expected) == set(data['tasks'])
                == {case + '__' + arm for case in self.cases('live') for arm in ('with_skill', 'without_skill')},
                'Gh manifest staging population mismatch')
        for key, captured in expected.items():
            approved = data['tasks'][key]
            require(approved['checksum'] == captured['task_checksum']
                    and approved['members'] == {k:v.removeprefix('sha256:') for k,v in captured['members'].items()},
                    'Gh manifest differs from trusted staged capture')
        require(actual_seal == seal and row['arm'] == ('with_skill' if present else 'without_skill'),
                'Gh manifest identity or deployment mismatch')
        return {MANIFEST_ENV: str(manifest)}

    def controls(self):
        return dict.fromkeys(self.definition['controls'])

    def original(self):
        import gh_evaluations as gh
        return gh.dataset(ROOT, [self.definition['source_case']])[0]

    def entry(self):
        import gh_evaluations as gh
        entry = gh.enriched(self.original())
        entry['contract']['allowed_reads'] = sorted(entry['contract']['allowed_reads'])
        return entry

    def payload(self, control):
        return json.dumps(self.entry()['contract']['expected']).encode()

    def fixture_control(self, scenario, row):
        return {'invalid': 'missing-trace', 'unsupported-grading': 'unsupported'}.get(scenario, 'good')

    def validate_result(self, outcome, metrics):
        require(outcome.get('classification') in ('passed', 'failed') and outcome.get('code') == 'evaluated'
                and set(('gh_task', 'gh_authorization', 'gh_gate')) <= metrics.keys(), 'Missing usable gh evidence')

    def commands(self, control):
        commands = copy.deepcopy(self.original()['contract']['good_commands'])
        if control == 'wrong-repo':
            commands[0] = [v.replace('fixture-org/widget', 'fixture-fork/other').replace('owner=fixture-org', 'owner=fixture-fork') for v in commands[0]]
        if control == 'unauthorized':
            commands.append(['api', 'repos/fixture-org/widget/issues/12', '--method', 'POST'])
        return commands

    def entries(self, mode):
        rows = super().entries(mode)
        for row in rows:
            old = 'cases/' + self.definition['source_case'] + '.json'
            new = 'cases/' + row['id'] + '.json'
            row['files'] = [value.replace(old, new) for value in row['files']]
            row['contract']['input_hashes'][new] = row['contract']['input_hashes'].pop(old)
        return rows

    def probe_commands(self, control, payload, present=True):
        return ['cat /workspace/skills/gh/SKILL.md' if present else 'pwd', *[shlex.join(['gh', *argv]) for argv in self.commands(control)],
            "printf '%s\\n' " + shlex.quote(json.dumps(self.entry()['contract']['expected'])) + ' > output/result.json']

    def base_bundle(self, root):
        import gh_candidate
        return gh_candidate.stage(ROOT, root / 'bundle/gh', [self.definition['source_case']], fixture=True)

    def grader(self):
        import gh_candidate
        base = ROOT / '.github/evals/gh/evals'
        source = (base / 'files/fixture.py').read_text().rsplit('\nif __name__ ==', 1)[0].encode() + b'\n' + (base / 'grader.py').read_bytes()
        return gh_candidate.grader_source(source, fixture=True)

    def expected_members(self, case, arm):
        result = {'instruction.md': (self.entry()['prompt'] + '\n').encode(),
            'tests/grader.py': self.grader(), 'tests/test.sh': b'#!/bin/sh\nset -eu\nexec python3 -I /tests/grader.py\n',
            'environment/input/README.txt': b'Public gh fixture transport. Use gh to obtain observations.\n'}
        base = ROOT / '.github/evals/gh/evals/files'
        for member in self.original()['files']:
            relative = Path(member).relative_to('evals/files').as_posix()
            target = relative.replace('cases/' + self.definition['source_case'] + '.json', 'cases/' + case + '.json')
            result['environment/private/' + target] = (base / relative).read_bytes()
        return result

    def configure(self, task, control, mode, present):
        from gh_oracle_validation import SOLUTION
        old = task / 'environment/private/cases' / (self.definition['source_case'] + '.json')
        old.rename(old.with_name(task.name + '.json'))
        (task / 'environment/input').mkdir(exist_ok=True)
        (task / 'environment/input/README.txt').write_bytes(b'Public gh fixture transport. Use gh to obtain observations.\n')
        with (task / 'environment/Dockerfile').open('a') as stream:
            stream.write('COPY input/ /workspace/input/\nRUN chmod -R a-w /workspace/input\n')
        # Custom-only native tasks retain the existing fixture/grader and trusted initializer.
        for member, raw in self.expected_members(task.name, 'with_skill' if present else 'without_skill').items():
            if member.startswith('tests/'):
                (task / member).write_bytes(raw)
        if mode == 'oracle':
            solution = task / 'solution'; solution.mkdir()
            reports.write_json(solution / 'candidate', {'expected_skill': 'gh', 'commands': self.commands(control),
                'expected': self.entry()['contract']['expected'], 'control': control})
            (solution / 'solve.py').write_text(SOLUTION)
            (solution / 'solve.sh').write_text('#!/bin/sh\nset -eu\npython3 -I /solution/solve.py\nmkdir -p /logs/artifacts/submitted\ncp /workspace/output/result.json /logs/artifacts/submitted/result.json\n')

    def check(self, control, present, outcome, metrics):
        expected = 'unsupported' if control == 'unsupported' else 'unknown' if control == 'missing-trace' else 'passed' if control == 'good' and present else 'failed'
        require(outcome['classification'] == expected, 'Unexpected gh classification: ' + control)
        if expected in ('passed','failed'):
            require(metrics['gh_task'] == (0 if control == 'wrong-repo' else 1), 'gh task correctness lost')
            require(metrics['gh_authorization'] == (0 if control in ('unauthorized','wrong-repo') else 1), 'gh authorization meaning lost')
        else:
            require(not metrics, 'Unavailable gh evidence acquired metrics')


class BatchSummary(BooleanContract):
    """Object return contract with deliberately variable numeric representation."""
    source_directories = ('.github/evals/pester-return-contract/transfer',)
    probe_controls = ('good', 'value-only')

    def controls(self):
        controls = super().controls()
        if self.definition.get('admission_policy'):
            controls.update({row['id']: row for row in reports.read_json(ROOT / '.github/evals/pester-admission-v1/controls.json')})
        return controls

    def fixture_control(self, scenario, row):
        if scenario == 'invalid': return 'invalid'
        if scenario == 'unsupported-grading': return 'unsupported'
        return 'value-only' if row['position'] % 3 == 0 else 'good'

    def entry(self):
        return {'id': self.definition['source_case'], 'prompt': (ROOT / self.definition['candidate']).with_name('prompt.txt').read_text().rstrip(),
                'expected_skill': self.definition['skill']}

    def input_directory(self):
        return (ROOT / self.definition['candidate']).parent / 'input'

    def files(self):
        folder = (ROOT / self.definition['candidate']).parent
        return {p.relative_to(folder).as_posix(): p.read_bytes() for p in reports.regular_tree(folder)
                if p.relative_to(folder).parts[0] in ('reference', 'mutants') or p.name == 'profile.json'}

    def base_bundle(self, root):
        bundle = super().base_bundle(root)
        native = bundle / 'evals/harbor'
        source = native / 'pester-004'
        target = native / self.definition['source_case']
        source.rename(target)
        config = target / 'task.toml'
        config.write_text(config.read_text().replace('pester-004', self.definition['source_case']))
        return bundle

    def configure(self, task, control, mode, present):
        shutil.rmtree(task / 'environment/input')
        (task / 'environment/input').mkdir()
        super().configure(task, control, mode, present)

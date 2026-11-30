"""No-network identities exercise the actual future artifact/receipt boundary."""
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'.github/scripts'))
import evaluation_campaign_protocol as protocol
import evaluation_campaign_selection as selected
from codex_pilot_dispatch import REPO_ID, LIMIT
import skill_reports as reports

CAMPAIGNS = [f'pester-return-{case}-{variant}-{version}'
             for case,version in [('development','v1'),('transfer','v3')]
             for variant in ('current','candidate')]


class SelectionContracts(unittest.TestCase):
    def test_onboarded_fixture_loads_only_registered_definitions(self):
        import evaluation_tasks
        from evaluation_identity import campaign_profile, resolve_profile
        from evaluation_registration import LEGACY_SELECTIONS, REGISTRATION
        from evaluation_evidence import registered_family
        import skill_evidence as evidence

        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            folder = workspace / '.github/evals/fixture-skill/example'
            folder.mkdir(parents=True)
            family = folder / 'onboarding.json'
            reports.write_json(workspace / REGISTRATION, {
                'version': 1, 'current_source': 53, 'current_effectiveness': 'pester-effectiveness-v56',
                'families': [family.relative_to(workspace).as_posix()],
            })
            reports.write_json(family, {'adapter': 'fixture-adapter', 'class': 'Fixture',
                                       'dataset': 'dataset.json', 'source_fixtures': []})
            for member in (*LEGACY_SELECTIONS, selected.REGISTRY):
                (workspace / member).parent.mkdir(parents=True, exist_ok=True)
                reports.write_json(workspace / member, {'version': 1, 'campaigns': {}})
            definition = {
                'adapter': 'fixture-adapter', 'id': 'fixture-selection', 'skill': 'fixture-skill',
                'source_case': 'fixture-1', 'authorized_live_attempts': 0, 'attempt_limit': 1,
                'stop_estimate_usd': 1, 'variants': [
                    {'id': 'current', 'present': True}, {'id': 'absent', 'present': False},
                ],
            }
            definition_path = folder / 'definition.json'
            member = definition_path.relative_to(workspace).as_posix()
            reports.write_json(definition_path, definition)
            reports.write_json(folder / 'unregistered.json', definition)
            registry = folder / 'selections.json'
            reports.write_json(registry, {'version': 1, 'campaigns': {
                'fixture-selection': {'definition': member, 'controls': [member], 'producers': []},
            }})
            dataset = folder / 'dataset.json'
            reports.write_json(dataset, {'evals': []})
            digest = evidence.digest_bytes(dataset.read_bytes())
            profile = {'campaign': {'definition': member, 'mode': 'oracle', 'dataset': {
                'path': dataset.relative_to(workspace).as_posix(), 'digest': digest,
            }}, 'dataset_digest': digest, 'grading': 'custom_only', 'skill_id': 'fixture-skill',
                'id': 'campaign-fixture-selection-lifecycle-v1-source-v53-oracle',
                'runtime_digest': digest, 'grader_digest': digest, 'fixture_digest': digest}
            module = folder / 'task.py'
            source = 'from evaluation_tasks import Task\nclass Fixture(Task):\n    pass\n'
            module.write_text(source)
            with patch.object(selected, 'ROOT', workspace), patch.object(evaluation_tasks, 'ROOT', workspace):
                task = selected.selected_task('fixture-selection')
                self.assertEqual(task.definition, definition)
                self.assertEqual(selected.registry_path('fixture-selection'), registry)
                self.assertEqual(selected.registration(task)['producers'], [])
                self.assertEqual(registered_family(profile, workspace).skill, 'fixture-skill')
                self.assertEqual(evidence.custom_authored_digest(workspace, 'fixture-skill', profile), digest)
                with self.assertRaisesRegex(ValueError, 'Unregistered campaign dataset path'):
                    evidence.custom_authored_digest(workspace, 'podman', profile)
                existing = {'metrics': evidence.frozen_registry()['metrics'], 'profiles': {}}
                addition = {'new_metrics': {}, 'new_profiles': {profile['id']: profile}}
                evidence.extend_qualification_profiles(workspace, 'source-v53', addition, existing)
                self.assertEqual(existing['profiles'][profile['id']], profile)
                profile['campaign']['mode'] = 'live'
                with self.assertRaises(ValueError):
                    evidence.extend_qualification_profiles(workspace, 'source-v53', addition,
                                                           {'metrics': existing['metrics'], 'profiles': {}})
                reusable = {key: copy.deepcopy(value) for key, value in profile.items() if key != 'runtime_digest'}
                reusable['id'] = campaign_profile('fixture-selection', 'oracle')
                reusable['campaign']['mode'] = 'oracle'
                grading = folder / 'grading.json'
                reports.write_json(grading, {'version': 1, 'metrics': {}, 'profiles': {reusable['id']: reusable}})
                grading_base = {'metrics': existing['metrics'], 'profiles': {}}
                resolved, metrics = resolve_profile(workspace, grading_base, reusable['id'])
                self.assertEqual(resolved, reusable)
                self.assertEqual(metrics, existing['metrics'])
                reusable['campaign']['mode'] = 'live'
                reports.write_json(grading, {'version': 1, 'metrics': {}, 'profiles': {reusable['id']: reusable}})
                with self.assertRaisesRegex(ValueError, 'Unregistered grading profile purpose'):
                    resolve_profile(workspace, grading_base, reusable['id'])
                with self.assertRaisesRegex(ValueError, 'Unregistered preparation producer'):
                    selected.location(task, {'name': 'reusable-evaluation-1'}, {'run_attempt': 1})
                # An unregistered definition or linked task module cannot execute.
                module.write_text("raise AssertionError('unregistered code executed')\n")
                with self.assertRaisesRegex(ValueError, 'Unsupported task adapter'):
                    evaluation_tasks.load(folder / 'unregistered.json')
                definition['skill'] = 'other-skill'
                reports.write_json(definition_path, definition)
                with self.assertRaisesRegex(ValueError, 'Unsupported task adapter'):
                    selected.selected_task('fixture-selection')
                definition['skill'] = 'fixture-skill'
                reports.write_json(definition_path, definition)
                outside = workspace / 'unreviewed.py'
                module.rename(outside)
                module.symlink_to(outside)
                with self.assertRaisesRegex(ValueError, 'Unsafe campaign registration member'):
                    selected.selected_task('fixture-selection')

    def metadata(self, task, producer_index=1):
        producer = selected.registration(task)['producers'][producer_index]
        repo = {'id': REPO_ID, 'full_name': protocol.REPO}
        run = {'id':7000001, 'repository':repo, 'head_repository':repo, 'head_sha':protocol.revision(),
               'path':producer['workflow'], 'event':'pull_request', 'status':'completed', 'conclusion':'success', 'run_attempt':1}
        artifact = {'id':7000002, 'workflow_run':{'id':run['id'], 'repository_id':REPO_ID,
                    'head_repository_id':REPO_ID, 'head_sha':run['head_sha']},
                    'name':producer['artifact']+'-1', 'expired':False, 'size_in_bytes':1, 'digest':'sha256:'+'b'*64,
                    'expires_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}
        return artifact, run

    def archive(self, root, task, *, mutate=None, producer_index=1):
        artifact,run = self.metadata(task,producer_index)
        internal = selected.location(task,artifact,run)
        proposal = copy.deepcopy(protocol.frozen(task))
        ready = {'complete':True, 'inference':False, 'revision':protocol.revision(),
                 'protocol_digest':proposal['protocol_digest'], 'authorized_live_attempts':0}
        proof = {**ready, 'scenarios':{name:{} for name in protocol.SCENARIOS}}
        from campaign_authentication_qualification import expected, case_names
        auth = {**expected(task), 'complete':True, 'inference':False, 'cases':{name:'passed' for name in case_names(task)}}
        files = {'frozen-proposal.json':proposal, 'preparation.json':ready, 'scheduler-qualification.json':proof,
                 'authentication-qualification.json':auth}
        if mutate: mutate(files)
        archive = root/'fixture.zip'
        with zipfile.ZipFile(archive,'w') as bundle:
            for name,value in files.items(): bundle.writestr(internal+'/'+name,json.dumps(value))
            bundle.writestr(str(Path(internal).parent/'scenarios/complete/evidence/marker.json'),'{}')
        artifact.update(size_in_bytes=archive.stat().st_size,digest='sha256:'+hashlib.sha256(archive.read_bytes()).hexdigest())
        return archive,artifact,run

    def test_selection_rejects_shell_and_path_inputs_and_preserves_frozen_order(self):
        for bad in ('../boolean-effectiveness-v1', '/etc/passwd', '$(false)', 'pester-return-transfer-current-v2', 'unknown'):
            with self.assertRaises(ValueError): selected.selected_task(bad)
        for identity in CAMPAIGNS:
            task=selected.selected_task(identity)
            self.assertEqual(protocol.protocol(task)['id'],identity)
            self.assertEqual([row['variant'] for row in protocol.frozen(task)['schedule']],
                             [task.definition['variants'][0]['id'],'absent','absent',task.definition['variants'][0]['id'],task.definition['variants'][0]['id'],'absent'])
            self.assertIn('/'+('candidate' if '-candidate-' in identity else 'current')+'/',task.definition['source'])

    def test_unsafe_registry_locations_and_inspection_outputs_are_rejected_before_acquisition(self):
        task = selected.selected_task(CAMPAIGNS[0]); artifact,producer = self.metadata(task)
        for member in ('/evidence', '../evidence', 'current/../evidence', 'current\\evidence', 'current//evidence'):
            row = copy.deepcopy(selected.registration(task)); row['producers'][1]['location'] = member
            with patch.object(selected, 'registration', return_value=row), self.assertRaises(ValueError):
                selected.location(task, artifact, producer)
        for output in (ROOT/'inspection', ROOT, Path(__file__).parent):
            with patch.object(sys, 'argv', ['selection', 'inspect', '--campaign', CAMPAIGNS[0],
                    '--artifact', '7000002', '--output', str(output)]), patch.object(protocol,'acquire') as acquire:
                with self.assertRaises(ValueError): selected.main()
                acquire.assert_not_called()

    def test_all_four_admit_both_registered_layouts_to_the_same_live_consumer_path(self):
        for identity in CAMPAIGNS:
            task=selected.selected_task(identity)
            for index in (0,1):
                with self.subTest(identity=identity,producer=index), tempfile.TemporaryDirectory() as d:
                    root=Path(d);archive,artifact,run=self.archive(root,task,producer_index=index)
                    ref,internal=protocol.admit(archive,root/'downloaded',artifact,run,task)
                    self.assertEqual(ref,root/'downloaded/preparation/evidence')
                    self.assertTrue((ref.parent/'scenarios/complete/evidence/marker.json').is_file())
                    self.assertEqual(reports.read_json(ref/'frozen-proposal.json'),protocol.frozen(task))
                    self.assertEqual(internal,selected.location(task,artifact,run))

    def test_stage_one_artifact_is_bound_to_the_current_sol62_selection(self):
        identity = 'pester-return-development-current-v1-sol62'
        task = selected.selected_task(identity)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive, artifact, run = self.archive(root, task, producer_index=0)
            self.assertEqual(run['path'], '.github/workflows/evaluation-campaign.yml')
            self.assertEqual(artifact['name'], 'reusable-evaluation-1')
            run['event'] = 'workflow_dispatch'
            reference, internal = protocol.admit(archive, root / 'accepted', artifact, run, task)
            self.assertEqual(internal, 'preparation/evidence')
            self.assertEqual(reference, root / 'accepted/preparation/evidence')

            for wrong_identity in ('pester-return-development-current-v1',
                                   'pester-return-development-candidate-v1-sol62'):
                with self.subTest(campaign=wrong_identity):
                    wrong_task = selected.selected_task(wrong_identity)
                    archive, artifact, run = self.archive(root, wrong_task, producer_index=0)
                    run['event'] = 'workflow_dispatch'
                    with self.assertRaisesRegex(ValueError, 'Unqualified source artifact'):
                        protocol.admit(archive, root / wrong_identity, artifact, run, task)

    def test_1710_scored_pair_preserves_stage_one_schedule_and_grading(self):
        from evaluation_campaign import purpose
        from skill_evidence import custom_contract

        identity = 'pester-return-development-current-v1-1710-sol62'
        prior = selected.selected_task('pester-return-development-current-v1-sol62')
        task = selected.selected_task(identity)
        original, successor = protocol.frozen(prior), protocol.frozen(task)
        self.assertEqual(successor['evaluator'], original['evaluator'])
        self.assertEqual(successor['schedule'], original['schedule'])
        self.assertEqual(successor['authorized_live_attempts'], 0)
        self.assertEqual(successor['runtime']['resolved']['cli'], '0.171.0')
        self.assertEqual(successor['runtime']['resolved']['model'], 'gpt-6.2-sol')
        self.assertEqual(successor['runtime']['resolved']['reasoning_effort'], 'high')
        self.assertEqual({p['workflow'] for p in selected.registration(task)['producers']},
                         {'.github/workflows/evaluation-campaign.yml'})
        self.assertEqual(len(selected.registration(task)['controls']), 1)
        for mode in ('live', 'experiment-probe'):
            old = original['source_identities'][mode]
            new = successor['source_identities'][mode]
            for field in ('grader_digest', 'fixture_digest'):
                self.assertEqual(old[field], new[field])
            self.assertNotEqual(old['runtime_digest'], new['runtime_digest'])
            profile, _, contract = custom_contract(task.definition['skill'], purpose=purpose(task, mode))
            self.assertTrue(all(profile[key] == new[key] for key in ('grader_digest', 'fixture_digest')))
            self.assertEqual(successor['execution_bindings'][mode]['grading'], contract)
            self.assertEqual(profile['runtime']['cli'], successor['runtime']['resolved']['cli'])
            self.assertEqual(profile['runtime']['codex'], successor['runtime']['resolved']['cli'])

    def test_archive_and_preparation_mismatches_fail_before_receipt(self):
        task=selected.selected_task(CAMPAIGNS[0])
        mutations = [lambda f:f['frozen-proposal.json'].update(revision='0'*40),
                     lambda f:f['frozen-proposal.json'].update(protocol_digest='sha256:'+'0'*64),
                     lambda f:f['frozen-proposal.json']['definition'].update(id=CAMPAIGNS[1]),
                     lambda f:f['preparation.json'].update(complete=False),
                     lambda f:f['preparation.json'].update(authorized_live_attempts=6),
                     lambda f:f['scheduler-qualification.json'].update(scenarios={})]
        for mutate in mutations:
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);archive,artifact,run=self.archive(root,task,mutate=mutate)
                with self.assertRaises(ValueError):protocol.admit(archive,root/'downloaded',artifact,run,task)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archive,artifact,run=self.archive(root,task)
            with self.assertRaises(ValueError):protocol.admit(archive,root/'wrong-definition',artifact,run,selected.selected_task(CAMPAIGNS[1]))
            archive.write_bytes(archive.read_bytes()+b'corrupt')
            with self.assertRaisesRegex(ValueError,'digest mismatch'):protocol.admit(archive,root/'corrupt',artifact,run,task)

    def test_metadata_rejects_expired_wrong_producer_artifact_revision_and_attempt(self):
        task=selected.selected_task(CAMPAIGNS[0]);artifact,run=self.metadata(task)
        protocol.authenticate_metadata(artifact,run,protocol.revision(),REPO_ID,LIMIT,task=task)
        for key,value in [('expired',True),('expires_at','2000-01-01T00:00:00Z'),('name','pester-return-transfer-1'),('size_in_bytes',LIMIT+1)]:
            with self.assertRaises(ValueError):protocol.authenticate_metadata({**artifact,key:value},run,protocol.revision(),REPO_ID,LIMIT,task=task)
        for key,value in [('head_sha','0'*40),('path','.github/workflows/unreviewed.yml'),('conclusion','failure'),('run_attempt',2),('head_repository',{'id':1})]:
            with self.assertRaises(ValueError):protocol.authenticate_metadata(artifact,{**run,key:value},protocol.revision(),REPO_ID,LIMIT,task=task)

    def test_authenticate_uses_real_archive_admission_and_receipt_without_claiming_real_allocation(self):
        # APIs and archive transport are isolated fixtures. No actual dispatch,
        # allocation claim, protected environment or credential is contacted.
        import codex_pilot_dispatch as transport
        for identity in CAMPAIGNS:
            task=selected.selected_task(identity)
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);archive,artifact,producer=self.archive(root,task)
                nonce='fixture_only_7000003'
                approval=f'campaign-{protocol.revision()}-{identity}-prep7000002-usd8-{nonce}'
                current={**producer,'id':7000003,'path':protocol.WORKFLOW,'display_title':'Evaluation campaign '+approval,
                         'run_attempt':1,'event':'workflow_dispatch'}
                def api(path):
                    return {'actions/runs/7000003':current, 'actions/runs/7000001':producer,
                            'actions/artifacts/7000002':artifact,
                            'actions/workflows/evaluation-campaign.yml/runs?event=workflow_dispatch&per_page=100&page=1':{'workflow_runs':[current]}}[path]
                original_run = protocol.subprocess.run
                def download(argv,**kwargs):
                    if argv[0] != 'gh': return original_run(argv,**kwargs)
                    self.assertEqual(argv,['gh','api',f'repos/{protocol.REPO}/actions/artifacts/7000002/zip'])
                    kwargs['stdout'].write(archive.read_bytes())
                env={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':protocol.REPO,'GITHUB_EVENT_NAME':'workflow_dispatch',
                     'GITHUB_RUN_ATTEMPT':'1','GITHUB_RUN_ID':'7000003'}
                with patch.dict(os.environ,env), patch.object(transport,'api',side_effect=api), patch.object(protocol.subprocess,'run',side_effect=download):
                    reference=protocol.authenticate(root/'authentication',approval,task)
                    receipt=reports.read_json(reference/'dispatch-authentication.json')
                    protocol.validate_receipt(receipt,approval,task)
                    for key,value in [('definition',CAMPAIGNS[1]),('definition_digest','sha256:'+'0'*64),('selection_digest','sha256:'+'0'*64),
                                      ('revision','0'*40),('protocol_digest','sha256:'+'0'*64),('artifact','7000004'),('allocation','wrong'),('preparation_location','../evidence')]:
                        with self.assertRaises(ValueError):protocol.validate_receipt({**receipt,key:value},approval,task)
                    with self.assertRaises(ValueError):protocol.validate_receipt(receipt,approval+'other',task)
                    with patch.dict(os.environ,GITHUB_RUN_ATTEMPT='2'),self.assertRaises(ValueError):protocol.validate_receipt(receipt,approval,task)
                    protocol.first_dispatch([current],approval,str(current['id']))
                    with self.assertRaises(ValueError):protocol.first_dispatch([current,{**current,'id':7000004}],approval,'7000004')

    def test_workflow_uses_one_data_selection_for_all_four_boundaries(self):
        import yaml
        raw=(ROOT/'.github/workflows/evaluation-campaign.yml').read_text();workflow=yaml.safe_load(raw)
        for name in ('qualify','consume','authenticate','live'):
            commands='\n'.join(s.get('run','') for s in workflow['jobs'][name]['steps'])
            self.assertIn('--campaign "$CAMPAIGN_ID"',commands)
            self.assertNotIn('--definition .github/evals/campaigns/boolean-effectiveness-v1.json',commands)
        self.assertNotIn('${{ inputs.campaign }}',raw.split('run: |',1)[1])


    def test_gh_provider_preflight_fails_closed(self):
        import gh_014_provider_preflight as preflight

        provider_ok = 'dns 0\n401 0.003000 0.008000 0.017000 0\ncurl 0\n'
        host = preflight.measurements(provider_ok + '200 0.002000 0.004000 0.014000 0\ncurl 0\n')
        agent = preflight.measurements(provider_ok + '000 0.005000 0.006000 0.000000 1\ncurl 35\n')
        ready = dict(host=host, agent=agent, containment_verified=True, cleanup_complete=True)
        preflight.require_ready(ready)

        faults = (
            (('host', 'dns_exit'), 2),
            (('agent', 'provider', 'http'), 403),
            (('agent', 'provider', 'tls_verify_code'), 60),
            (('agent', 'provider', 'tls_seconds'), 0),
            (('host', 'denied_control', 'curl_exit'), 28),
            (('agent', 'denied_control', 'http'), 200),
            (('agent', 'denied_control', 'curl_exit'), 28),
            (('agent', 'denied_control', 'tls_seconds'), 0.01),
            (('containment_verified',), False),
            (('cleanup_complete',), False),
        )
        for keys, value in faults:
            with self.subTest(keys=keys, value=value):
                receipt = copy.deepcopy(ready)
                target = receipt
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = value
                with self.assertRaises(ValueError):
                    preflight.require_ready(receipt)
        with self.assertRaises(ValueError):
            preflight.measurements(provider_ok + 'unstructured control failure\n')

    def test_gh_provider_preflight_precedes_credential_delivery(self):
        import yaml

        workflow = yaml.safe_load((ROOT / '.github/workflows/evaluation-campaign.yml').read_text())
        qualify, live = (workflow['jobs'][name]['steps'] for name in ('qualify', 'live'))
        for steps in (qualify, live):
            probe, = [s for s in steps if 'gh_014_provider_preflight.py' in s.get('run', '')]
            self.assertEqual(probe['if'], "inputs.campaign == 'gh-014-current-v1-1720-sol62'")
            self.assertNotIn('secrets.', str(probe))
            self.assertFalse(probe.get('continue-on-error', False))
            self.assertTrue(probe['run'].rstrip().endswith('bash .github/scripts/setup-compose.sh'))
            receipt, = [s for s in steps if s.get('name') == 'Retain gh-014 provider connectivity evidence']
            self.assertIn('always()', receipt['if'])
            self.assertTrue(receipt['with']['path'].endswith('/connectivity.json'))
        execution, = [s for s in live if 'OPENAI_API_KEY' in s.get('env', {})]
        previous = live[live.index(execution) - 1]
        self.assertEqual(previous['id'], 'gh-provider-preflight')
        self.assertIn('gh_014_provider_preflight.py', previous['run'])
        self.assertIn("steps.gh-provider-preflight.outcome == 'success'", execution['if'])


if __name__=='__main__':unittest.main()

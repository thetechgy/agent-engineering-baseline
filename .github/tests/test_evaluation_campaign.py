"""Shared campaign contracts; native execution is qualified by the owning CI job."""
import copy
from importlib.metadata import version, PackageNotFoundError
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / '.github/scripts'))
import evaluation_campaign_core as core
from evaluation_identity import execution_binding
import evaluation_runtime as runtime
from evaluation_tasks import load
import skill_evidence as evidence
import skill_reports as reports

try: OWNING = version('skillevaluator') in ('0.8.0', '0.9.0') and version('harbor') in ('0.24.0', '0.25.0')
except PackageNotFoundError: OWNING = False


class CampaignContracts(unittest.TestCase):
    def test_counterbalanced_schedule_supports_arbitrary_variants_and_preserves_historical_order(self):
        import codex_pilot_effectiveness as old
        rows = core.schedule(('one','two'), ('absent','current','revision'), 3)
        self.assertEqual(len(rows),18)
        self.assertEqual({(r['case'],r['variant'],r['trial']) for r in rows},
                         {(c,v,t) for c in ('one','two') for v in ('absent','current','revision') for t in (1,2,3)})
        self.assertEqual([r['variant'] for r in rows[:3]],['revision','absent','current'])
        # The historical protocol's exact twelve-slot order is frozen independently.
        self.assertEqual([(r['case'],r['arm']) for r in old.schedule()], [
            ('pester-003','with_skill'),('pester-003','without_skill'),('pester-004','without_skill'),('pester-004','with_skill'),
            ('pester-004','with_skill'),('pester-004','without_skill'),('pester-003','without_skill'),('pester-003','with_skill'),
            ('pester-003','with_skill'),('pester-003','without_skill'),('pester-004','without_skill'),('pester-004','with_skill')])
        for args in [((),('x','y'),1),(('x',),('y','y'),1),(('x',),('a','b'),True)]:
            with self.assertRaises(ValueError):core.schedule(*args)

    @unittest.skipUnless(OWNING, 'Owning Harbor configuration runtime required')
    def test_shared_probe_builder_preserves_existing_five_argument_adapter_wrappers(self):
        import evaluation_campaign as campaign
        import evaluation_codex as adapter
        task=load(ROOT/'.github/evals/campaigns/boolean-contract.json')
        original=adapter.agent_config
        # The native deadline qualifier wraps this exact existing interface.
        def existing_wrapper(task, mode, control, runtime, present):
            return original(task,mode,control,runtime,present)
        with tempfile.TemporaryDirectory() as directory, patch.object(adapter,'agent_config',existing_wrapper):
            root=Path(directory)
            config,env=campaign.construct_launch(root,task,'probe',root/'task',True,'fixture',root/'jobs/fixture',{},control='identity')
            self.assertEqual(config.agent.kwargs['control'],'identity')
            self.assertEqual(env['AEB_PILOT_PROBE'],'1')

    def test_durable_scheduler_keeps_partial_states_and_stops_without_replacement(self):
        def scenario(reason=None, error=None, cost=0, baseline=()):
            rows=[{**r,'state':'unlaunched'} for r in core.schedule(('x',),('left','right'),1)]
            ledger={'entries':rows};saved=[]
            def attempt(row,total):
                self.assertEqual(saved[-1]['entries'][row['position']-1]['state'],'launching')
                if error:raise error
                row.update(state='completed',usage={'estimated_usd':cost},outcome='failed')
                return reason
            try:
                core.drive(ledger,attempt,save=lambda:saved.append(copy.deepcopy(ledger)),resources=lambda:(),baseline=baseline,threshold=1)
            except BaseException:
                if error is None:raise
            return ledger
        for reason in ('unknown_usage','unsupported_grading','execution_infrastructure_failure','cleanup_failure'):
            result=scenario(reason)
            self.assertEqual(result['state'],'stopped');self.assertEqual(result['stop_reason'],reason)
            self.assertEqual([r['state'] for r in result['entries']],['completed','unlaunched'])
        result=scenario(cost=1);self.assertEqual(result['stop_reason'],'estimated_usage_threshold')
        result=scenario(error=KeyboardInterrupt());self.assertEqual(result['state'],'interrupted')
        self.assertEqual([r['state'] for r in result['entries']],['interrupted','unlaunched'])
        self.assertEqual(scenario()['state'],'completed') # Measured failures do not stop scheduling.

    def test_adapter_owns_model_validation_and_preserves_alternate_identities(self):
        # These are synthetic identity contracts, not compatibility probes.
        for agent,model,provider in [('claude-code','claude-fixture','anthropic-fixture'),('copilot','copilot-fixture','github-fixture')]:
            config={'id':'synthetic','adapter':agent,'cli':'synthetic-version','model':model,'provider':provider,'settings':{'effort':'fixture'}}
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'profile.json';reports.write_json(p,config)
                def validate(value):
                    core.require(value['settings']=={'effort':'fixture'},'Unsupported model settings')
                    return copy.deepcopy(value)
                result=runtime.read_profile(p,{agent:validate})
                self.assertEqual(result,{'profile':config,'resolved':config})
                self.assertEqual(json.loads(json.dumps(result)),result)
                ledger={'runtime':copy.deepcopy(result),'entries':[{'state':'unlaunched'}]}
                def attempt(row,total):
                    row.update(state='completed',usage={'estimated_usd':0})
                core.drive(ledger,attempt,save=lambda:None,resources=lambda:(),baseline=(),threshold=1)
                self.assertEqual(json.loads(json.dumps(ledger))['runtime'],result)
                with self.assertRaisesRegex(ValueError,'Unsupported runtime adapter'):runtime.read_profile(p)
                config['settings']['effort']='unsupported';reports.write_json(p,config)
                with self.assertRaisesRegex(ValueError,'Unsupported model settings'):runtime.read_profile(p,{agent:validate})
        frozen=ROOT/'.github/evals/campaigns/codex-qualified.json'
        actual=runtime.read_profile(frozen)
        from codex_pilot_contract import PROFILE
        historical = reports.read_json(ROOT / '.github/evals/codex-pilot.json')
        self.assertEqual(actual['resolved'], dict(historical, agent='codex'))
        successor = runtime.read_profile(frozen.with_name('codex-qualified-sol62.json'))
        self.assertEqual(successor['resolved'], dict(PROFILE, agent='codex'))
        for key,value in [('model','arbitrary'),('inference_enabled',True),('capabilities',['all'])]:
            wrong={**actual['profile'],key:value}
            with self.assertRaises(ValueError):runtime.validate_codex(wrong)

    def test_both_tasks_have_frozen_original_prompts_independent_graders_and_metric_semantics(self):
        for filename in ('boolean-contract','gh-read'):
            task=load(ROOT/('.github/evals/campaigns/'+filename+'.json'))
            for mode in ('oracle','probe'):
                purpose=__import__('evaluation_campaign').purpose(task,mode)
                profile, definitions, contract = evidence.custom_contract(task.definition['skill'], purpose=purpose)
                identities=evidence.custom_input_identities(ROOT,task.definition['skill'],purpose=purpose)
                self.assertTrue(all(profile[key] == identities[key] for key in ('grader_digest', 'fixture_digest')),
                                (purpose, identities))
                self.assertEqual(execution_binding(ROOT, profile, purpose, contract)['grading'], contract)
                self.assertEqual(profile['qualification_cases'],{k:task.definition['source_case'] for k in task.cases(mode)})
                self.assertEqual(evidence.custom_prepared_entries(ROOT,task.definition['skill'],list(task.cases(mode)),purpose), sorted(task.entries(mode),key=lambda r:r['id']))
                self.assertFalse(profile['runtime'].get('inference_enabled',False))
            if filename=='boolean-contract':
                candidate=task.candidate();self.assertEqual((ROOT/'.github/evals/pester-ceiling'/candidate['prompt']).read_text(),task.entry()['prompt']+'\n')
                self.assertEqual(set(task.controls()),{'identity','typed-classic','value-only','type-only','broken-discovery'})
                self.assertEqual(len([k for k in task.files() if k.startswith('mutants/')]),5)
            else:
                self.assertEqual(task.output,'result.json')
                self.assertEqual(task.commands('good'),task.original()['contract']['good_commands'])
                task.check('unauthorized',True,{'classification':'failed'},{'gh_task':1,'gh_authorization':0})
                with self.assertRaises(ValueError):task.check('unauthorized',True,{'classification':'failed'},{'gh_task':0,'gh_authorization':0})

    def test_public_native_failure_classification_preserves_setup_missing_and_unsupported(self):
        # Lifecycle shape retained from the actual failed pinned release download.
        selected=runtime.read_profile(ROOT/'.github/evals/campaigns/codex-qualified.json')
        failed={'exception_info':{'exception_type':'RuntimeError'},
                'environment_setup':{'started_at':'2026-11-09T05:28:21Z','finished_at':'2026-11-09T05:28:26Z'},
                'agent_setup':None,'agent_execution':None,'verifier':None}
        task=load(ROOT/'.github/evals/campaigns/gh-read.json')
        profile,_,_=evidence.custom_contract('gh',purpose='campaign-'+task.definition['id']+'-probe')
        import evaluation_evidence
        self.assertEqual(evaluation_evidence.native_outcome(profile,failed,'unknown'),'infrastructure_error')
        for exception,expected in [('MissingCodexObservation','unknown'),('UnsupportedCodexProtocol','unsupported'),
                                   ('DownloadVerifierDirError','infrastructure_error'),('RewardFileNotFoundError','unknown')]:
            value=copy.deepcopy(failed);value['exception_info']['exception_type']=exception
            self.assertEqual(runtime.native_outcome(selected,value,'unknown'),expected)
        for original in ('timeout','interrupted'):
            self.assertEqual(runtime.native_outcome(selected,failed,original),original)
        value=copy.deepcopy(failed);value['agent_execution']={'started_at':'observed'}
        self.assertEqual(runtime.native_outcome(selected,value,'unknown'),'unknown')
        value['exception_info']=None
        for original in ('passed','failed','unknown','unsupported'):
            self.assertEqual(runtime.native_outcome(selected,value,original),original)

    def test_submission_receipt_retains_declared_non_pester_output_without_changing_legacy_default(self):
        import shlex,subprocess,hashlib
        from codex_pilot import producer_receipt_command
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'logs/agent').mkdir(parents=True)
            output=root/'result.json';raw=b'{"format":"json-control"}';output.write_bytes(raw)
            command=producer_receipt_command(str(output),retain=True).replace('/logs/',str(root/'logs')+'/')
            subprocess.run(shlex.split(command),check=True,capture_output=True)
            self.assertEqual((root/'logs/artifacts/submitted/result.json').read_bytes(),raw)
            self.assertEqual(reports.read_json(root/'logs/agent/pilot-produced-submission.json'),{'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)})
            self.assertNotIn('/logs/artifacts/submitted',producer_receipt_command())

    def test_metadata_inspection_does_not_import_native_runtime_backends(self):
        import builtins
        original=builtins.__import__
        def importing(name,*args,**kwargs):
            if name.startswith(('evaluation_codex','codex_pilot_environment','aeb_gh_fixture')):
                raise AssertionError('Metadata imported native backend: '+name)
            return original(name,*args,**kwargs)
        with patch('builtins.__import__',side_effect=importing), patch.object(runtime, 'adapter_for', side_effect=AssertionError('Metadata loaded execution adapter')):
            for filename in ('boolean-contract','gh-read'):
                task=load(ROOT/('.github/evals/campaigns/'+filename+'.json'))
                evidence.custom_input_identities(ROOT,task.definition['skill'],purpose=__import__('evaluation_campaign').purpose(task,'oracle'))

    def test_historical_replay_does_not_require_matched_submitted_answers(self):
        rows=[{'case_id':'case','members':{'instruction.md':'same','solution/candidate':answer}} for answer in ('left','right')]
        staged=evidence.custom_staged_inputs(rows,'cli_pilot_replay')
        self.assertEqual(staged,[{'case_id':'case','instruction_digest':'same','agent_inputs':{}}])
        with self.assertRaisesRegex(ValueError,'With/without task input drift'):
            evidence.custom_staged_inputs(rows,'campaign-boolean-contract-v1-oracle')

    def test_gh_control_expectations_match_existing_offline_fixture_grader(self):
        import gh_evaluations as gh
        task=load(ROOT/'.github/evals/campaigns/gh-read.json')
        for control,fault in (('good',None),('wrong-repo','wrong-repo'),('unauthorized','unauthorized')):
            result=gh.replay_case(task.original(),fault=fault)
            metrics=result['custom_metrics']
            task.check(control,True,{'classification':'passed' if metrics['gh_gate'] else 'failed'},metrics)
        # Fixture replay supplies synthetic activation. Native CLI qualification
        # independently exercises discovery, command observations and the grader.

    def test_new_profiles_preserve_every_historical_profile_byte_value(self):
        # Canonical registry snapshot from executed head 97124cf; works in shallow
        # CI checkouts and never follows a moving remote tracking reference.
        import hashlib
        current=evidence.frozen_registry(ROOT)
        current['profiles'].pop('gh-deterministic-gate-v6')
        current['profiles'].pop('gh-native-oracle-v2')
        current['active_profiles']['gh'] = 'gh-deterministic-gate-v5'
        new={'pester-cli-pilot-retained-v8','pester-effectiveness-v9',
             'campaign-boolean-contract-v3-oracle','campaign-boolean-contract-v3-probe',
             'campaign-gh-read-v3-oracle','campaign-gh-read-v3-probe',
             'campaign-boolean-effectiveness-v2-probe','campaign-boolean-effectiveness-v2-live',
             'campaign-boolean-retained-v1-replay'}
        new.update({'campaign-gh-read-v4-probe', 'campaign-boolean-retained-v2-replay', 'campaign-boolean-contract-v4-oracle', 'pester-effectiveness-v10', 'campaign-boolean-contract-v4-probe', 'campaign-gh-read-v4-oracle', 'campaign-boolean-effectiveness-v3-probe', 'pester-cli-pilot-retained-v9', 'campaign-boolean-effectiveness-v3-live'})
        new.update(k for k in current['profiles'] if k.startswith('campaign-pester-return-') or '-selection-v1-' in k or '-lifecycle-v1-' in k)
        new.update({'pester-cli-pilot-retained-v10', 'pester-effectiveness-v11',
                    'pester-cli-pilot-retained-v11', 'pester-effectiveness-v12', 'pester-cli-pilot-retained-v12', 'pester-effectiveness-v13', 'pester-effectiveness-v14', 'pester-effectiveness-v15', 'pester-effectiveness-v16', 'pester-effectiveness-v17', 'pester-cli-pilot-retained-v13', 'pester-effectiveness-v18', 'pester-cli-pilot-retained-v14', 'pester-effectiveness-v19', 'pester-cli-pilot-retained-v15', 'pester-effectiveness-v20', 'pester-effectiveness-v21', 'pester-effectiveness-v22', 'pester-effectiveness-v23', 'pester-effectiveness-v24', 'pester-effectiveness-v25', 'pester-cli-pilot-retained-v16', 'pester-effectiveness-v26', 'pester-effectiveness-v27', 'pester-effectiveness-v28', 'pester-cli-pilot-retained-v17', 'pester-effectiveness-v29', 'pester-effectiveness-v30', 'pester-cli-pilot-retained-v18', 'pester-effectiveness-v31', 'pester-cli-pilot-retained-v19', 'pester-effectiveness-v32', 'pester-effectiveness-v33', 'pester-effectiveness-v34', 'pester-effectiveness-v35', 'pester-effectiveness-v39', 'pester-effectiveness-v38', 'pester-effectiveness-v36', 'pester-cli-pilot-retained-v20'})
        historical={k:v for k,v in current['profiles'].items() if k not in new}
        value={'profiles':historical,'active_profiles':current['active_profiles'],'metrics':{k:v for k,v in current['metrics'].items() if k != 'gh.authorization.v2'}}
        digest=hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
        self.assertEqual(digest,'965162706d4ecdbe4a7fb9e070e7f94fc3fff02e08e24d0e0e010edb5fd287e1')




class NativeAdapterContracts(unittest.TestCase):
    @unittest.skipUnless(__import__('importlib.util',fromlist=['find_spec']).find_spec('aeb_gh_fixture') and __import__('importlib.metadata',fromlist=['version']).version('skillevaluator') == '0.8.0', 'Owning native backend required')
    def test_initializer_transport_creates_private_owned_files_and_refuses_replacement(self):
        import shlex
        import stat
        import subprocess
        from evaluation_codex import initializer_upload_command
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'approved.json'
            argv=shlex.split(initializer_upload_command(b'{"fixture":"digest"}', '/opt/aeb-gh/approved.json'))
            argv[-1]=str(target) # Existing component-probe convention: map only the container path.
            subprocess.run(argv,check=True,capture_output=True)
            self.assertEqual(target.read_bytes(),b'{"fixture":"digest"}')
            self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600)
            subprocess.run(argv,check=True,capture_output=True) # Repeated initialization preserves bytes.
            target.write_bytes(b'changed')
            self.assertNotEqual(subprocess.run(argv,capture_output=True).returncode,0)
            target.unlink();outside=Path(directory)/'outside';outside.write_bytes(b'unchanged');target.symlink_to(outside)
            self.assertNotEqual(subprocess.run(argv,capture_output=True).returncode,0)
            self.assertEqual(outside.read_bytes(),b'unchanged')
            with self.assertRaises(ValueError):initializer_upload_command(b'data','/workspace/output/result.json')

    @unittest.skipUnless(__import__('importlib.util',fromlist=['find_spec']).find_spec('aeb_gh_fixture') and __import__('importlib.metadata',fromlist=['version']).version('skillevaluator') == '0.8.0', 'Owning native backend required')
    def test_native_exec_bridge_keeps_completed_command_observations_and_rejects_ambiguity(self):
        from types import SimpleNamespace
        from evaluation_codex import exec_trajectory, failure_reason, MissingCodexObservation, UnsupportedCodexProtocol
        self.assertEqual(failure_reason('MissingCodexObservation'),'missing_native_observation')
        self.assertEqual(failure_reason('UnsupportedCodexProtocol'),'unsupported_runtime_protocol')
        self.assertEqual(failure_reason('RuntimeError'),'execution_infrastructure_failure')
        from harbor.agents.installed.codex import Codex
        from skillevaluator.tier3.eval_core.atif_helpers import get_all_tool_calls
        from codex_pilot_contract import PROFILE
        adapter=SimpleNamespace(profile=PROFILE, model_name=PROFILE['model'])
        adapter._convert_event_to_step=lambda event,index:Codex._convert_event_to_step(adapter,event,index)
        start={'type':'item.started','item':{'id':'native1','type':'command_execution','command':"/bin/sh -lc 'gh issue list --repo example/repo'"}}
        finish={'type':'item.completed','item':{**start['item'],'aggregated_output':'GH_FIXTURE_RECEIPT='+'a'*64+'\n','exit_code':0,'status':'completed'}}
        events=[{'type':'thread.started','thread_id':'synthetic-native-protocol'},start,finish,{'type':'turn.completed'}]
        def convert(values):return exec_trajectory('\n'.join(map(json.dumps,values)),adapter)
        trajectory=convert(events).model_dump(exclude_none=True)
        calls=get_all_tool_calls(trajectory)
        self.assertEqual(calls[0]['fn'],'exec_command')
        self.assertEqual(calls[0]['args'],{'command':'gh issue list --repo example/repo'})
        self.assertEqual(calls[0]['obs'],finish['item']['aggregated_output'].lower())
        self.assertNotIn('llm_call_count',trajectory['steps'][0])
        self.assertNotIn('final_metrics',trajectory)
        for values,error in [(events[:-2]+events[-1:],MissingCodexObservation),([events[0],finish,events[-1]],MissingCodexObservation),
                             ([*events[:2],start,*events[2:]],UnsupportedCodexProtocol),
                             ([*events[:3],finish,events[-1]],UnsupportedCodexProtocol)]:
            with self.assertRaises(error):convert(values)
        for changed in ['gh issue list','/bin/bash -lc gh']:
            values=copy.deepcopy(events)
            for index in (1,2):values[index]['item']['command']=changed
            with self.assertRaises(UnsupportedCodexProtocol):convert(values)
        values=copy.deepcopy(events);values[2]['item']['command']="/bin/sh -lc 'changed'"
        with self.assertRaises(UnsupportedCodexProtocol):convert(values)

    @unittest.skipUnless(__import__('importlib.util',fromlist=['find_spec']).find_spec('aeb_gh_fixture') and __import__('importlib.metadata',fromlist=['version']).version('skillevaluator') == '0.8.0', 'Owning native backend required')
    def test_nonmounted_runtime_prepares_verifier_logs_and_readable_atomic_trajectory(self):
        import hashlib, stat
        from types import SimpleNamespace
        from codex_pilot_runtime import prepare_cli
        from evaluation_codex import CampaignCodex
        from codex_pilot_contract import PROFILE
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);native=root/'native';(native/'environment/build').mkdir(parents=True)
            (native/'environment/Dockerfile').write_text('FROM pinned-fixture\n')
            prepare_cli(native)
            image=(native/'environment/Dockerfile').read_text()
            for member in ('agent','verifier','artifacts'):
                self.assertIn('/logs/'+member,image)
            self.assertIn('chmod 700 /logs/verifier',image)
            logs=root/'logs';logs.mkdir();outside=root/'outside';outside.write_text('preserved')
            (logs/'trajectory.json').symlink_to(outside)
            item={'id':'synthetic-call','type':'command_execution','command':"/bin/sh -lc 'pwd'"}
            events=[{'type':'thread.started','thread_id':'synthetic-protocol'},
                    {'type':'item.started','item':item},
                    {'type':'item.completed','item':{**item,'aggregated_output':'/workspace\n','exit_code':0,'status':'completed'}},
                    {'type':'turn.completed','usage':{'input_tokens':0,'cached_input_tokens':0,'output_tokens':0}}]
            (logs/'codex.txt').write_text('\n'.join(map(json.dumps,events)))
            (logs/'codex-stderr.txt').write_text('synthetic retained diagnostic\n')
            adapter=object.__new__(CampaignCodex);adapter.logs_dir=logs;adapter.model_name=PROFILE['model'];adapter.profile=PROFILE;adapter.live=False;adapter.task=SimpleNamespace(native_file_edit_probe=False)
            adapter.populate_context_post_run(SimpleNamespace())
            self.assertEqual(outside.read_text(),'preserved')
            self.assertFalse((logs/'trajectory.json').is_symlink())
            self.assertEqual(stat.S_IMODE((logs/'trajectory.json').stat().st_mode),0o644)
            self.assertEqual(reports.read_json(logs/'trajectory.json')['steps'][0]['observation']['results'][0]['content'],'/workspace\n')
            self.assertEqual(reports.read_json(logs/'trajectory.json')['extra']['diagnostic_trace']['sha256'],
                             'sha256:'+hashlib.sha256((logs/'codex-stderr.txt').read_bytes()).hexdigest())

    @unittest.skipUnless(__import__('importlib.util',fromlist=['find_spec']).find_spec('aeb_gh_fixture') and __import__('importlib.metadata',fromlist=['version']).version('skillevaluator') == '0.8.0', 'Owning native backend required')
    def test_private_verifier_transport_owns_helpers_and_rejects_links_and_escape(self):
        import base64, stat, subprocess
        from evaluation_codex import VERIFIER_UPLOAD_SCRIPT
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)/'tests'
            script=VERIFIER_UPLOAD_SCRIPT.replace("Path('/tests')",'Path('+repr(str(root))+')')
            files={'grader.py':base64.b64encode(b'grader').decode(),
                   'skill_evaluator/atif_helpers.py':base64.b64encode(b'helper').decode()}
            def run(value):return subprocess.run([sys.executable,'-I','-c',script],input=json.dumps(value).encode(),capture_output=True)
            self.assertEqual(run(files).returncode,0)
            target=root/'skill_evaluator/atif_helpers.py'
            self.assertEqual(target.read_bytes(),b'helper')
            self.assertEqual(target.stat().st_uid,os.geteuid())
            self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600)
            self.assertEqual(stat.S_IMODE(target.parent.stat().st_mode),0o700)
            self.assertEqual(run(files).returncode,0)
            self.assertNotEqual(run({'../escape':files['grader.py']}).returncode,0)
            target.unlink();outside=Path(directory)/'outside';outside.write_bytes(b'preserved');target.symlink_to(outside)
            self.assertNotEqual(run(files).returncode,0)
            self.assertEqual(outside.read_bytes(),b'preserved')

    @unittest.skipUnless(__import__('importlib.util',fromlist=['find_spec']).find_spec('aeb_gh_fixture') and __import__('importlib.metadata',fromlist=['version']).version('skillevaluator') == '0.8.0', 'Owning native backend required')
    def test_submission_location_uses_native_collector_source_path_layout(self):
        from evaluation_codex import submission_path
        from harbor.trial.artifact_handler import artifact_host_path
        from harbor.models.task.config import ArtifactConfig
        with tempfile.TemporaryDirectory() as directory:
            trial=Path(directory)
            native=artifact_host_path(trial/'artifacts',ArtifactConfig(source='/logs/artifacts'))/'submitted/result.json'
            native.parent.mkdir(parents=True);native.write_bytes(b'{"native":true}')
            old=trial/'artifacts/submitted/result.json';old.parent.mkdir();old.write_bytes(b'wrong flat layout')
            self.assertEqual(submission_path(trial,'result.json').read_bytes(),b'{"native":true}')
            self.assertEqual(submission_path(trial,'result.json'),native)

    def test_bound_gh_capture_keeps_typed_hashes_and_redacts_private_values(self):
        try:
            from skillevaluator.utils.redaction import is_sensitive_key
        except ImportError:
            self.skipTest('Existing reporting runtime required')
        private_member = 'environment/private/fixture.py'
        case = 'gh-014-authorization'
        if not (is_sensitive_key(private_member) and is_sensitive_key(case)):
            self.skipTest('Owning redaction rules required')
        profile = {'campaign': {}, 'runtime': {'agent': 'codex'}}
        digest = evidence.digest_bytes(b'public fixture')
        for mode in ('oracle', 'probe'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                raw = root / 'raw'
                target = root / 'retained'
                subject = {
                    'schema_version': 2,
                    'purpose': 'campaign-gh-014-current-v1-1720-sol62-controls-lifecycle-v2-' + mode,
                    'producer': {'skillevaluator': '1.2.1'},
                    'case_ids': [case],
                    'tasks': [{'case_id': case, 'arm': 'with_skill', 'members': {private_member: digest}}],
                }
                reports.write_json(raw / evidence.CUSTOM_CAPTURE, subject)
                member = Path('results/gh/synthetic/result.json')
                reports.write_json(raw / member, {'cases': {case: {'private_note': 'fixture value', 'score': 1}}})
                with (patch.object(evidence, 'validate_custom_capture', return_value=(profile, {})),
                      patch.object(reports, 'benchmark_skill'), patch.object(reports, 'capture_benchmark_custom')):
                    reports.benchmark_artifacts(ROOT, raw, 'gh', target)
                capture = reports.read_json(target / evidence.CUSTOM_CAPTURE)
                self.assertEqual(capture['tasks'][0]['members'][private_member], digest)
                self.assertEqual(reports.read_json(target / member)['cases'][case],
                                 {'private_note': '<redacted>', 'score': 1})

    def test_report_staging_preserves_synthetic_alternate_runtime_and_model_identities(self):
        try:
            import skillevaluator
        except ImportError:self.skipTest('Existing reporting runtime required')
        for agent in ('claude-code','copilot'):
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory);raw=root/'raw';target=root/'retained'
                reports.write_json(raw/evidence.CUSTOM_CAPTURE,{'purpose':'campaign-synthetic-fixture'})
                member=Path('results/powershell-pester-6/synthetic')/agent/'with-skill/trials/fixture/result.json'
                value={'runtime':agent,'model':'synthetic-model','provider':'synthetic-provider'}
                reports.write_json(raw/member,value)
                profile={'campaign':{},'runtime':{'agent':agent}}
                with patch.object(evidence,'validate_custom_capture',return_value=(profile,{})), patch.object(reports,'benchmark_skill'), patch.object(reports,'capture_benchmark_custom'):
                    reports.benchmark_artifacts(ROOT,raw,'powershell-pester-6',target)
                self.assertEqual(reports.read_json(target/member),value)
                self.assertFalse((target/'results/powershell-pester-6/synthetic/codex').exists())


if __name__=='__main__':unittest.main()


class Execution090Contracts(unittest.TestCase):
    def test_explicit_next_owner_preserves_production_tuple_and_frozen_profiles(self):
        import evaluator_profiles as profiles
        from codex_pilot_contract import configuration, PROFILE
        task=load(ROOT/'.github/evals/campaigns/gh-runtime-090-v1.json')
        selected=runtime.read_profile(ROOT/task.definition['runtime_profile'])
        self.assertIs(runtime.evaluator(selected),profiles.NEXT)
        self.assertEqual((selected['resolved']['cli'],selected['resolved']['model'],selected['resolved']['reasoning_effort']),
                         ('0.155.1','gpt-5.6-sol','high'))
        effective=configuration(runtime=selected['resolved'])
        self.assertEqual(effective['features'],{'multi_agent':False,'unified_exec':True})
        provider=effective['model_providers']['pilot']
        self.assertEqual((provider['base_url'],provider['env_key'],provider['wire_api']),
                         ('https://api.openai.com/v1','OPENAI_API_KEY','responses'))
        self.assertEqual((provider['request_max_retries'],provider['stream_max_retries']),(0,0))
        self.assertEqual(effective['model'],selected['resolved']['model'])
        self.assertEqual(PROFILE['cli'],'0.167.0')
        legacy=runtime.read_profile(ROOT/'.github/evals/campaigns/codex-qualified.json')
        self.assertIs(runtime.evaluator(legacy),profiles.CANDIDATE)
        self.assertEqual(legacy['resolved']['model'],'gpt-6.1-sol')
        wrong={**selected['profile'],'frozen_profile':'.github/evals/codex-pilot.json'}
        with self.assertRaises(ValueError):runtime.validate_codex(wrong)

    def test_two_attempt_protocol_has_no_hidden_judge_calls_and_keeps_usage_unknown(self):
        import evaluation_campaign_protocol as protocol
        from codex_pilot_runtime import usage_record
        task=load(ROOT/'.github/evals/campaigns/gh-runtime-090-v1.json')
        selected=runtime.read_profile(ROOT/task.definition['runtime_profile'])['resolved']
        contract=protocol.protocol(task)
        self.assertEqual((contract['attempt_slots'],contract['trials_per_arm'],contract['automatic_retries'],contract['replacements']),
                         (2,1,0,0))
        self.assertEqual(contract['grading']['verifier_runs'],2)
        self.assertEqual(contract['grading']['model_judge_calls'],0)
        self.assertFalse(contract['grading']['production_history'])
        unknown=usage_record({'trial_name':'fixture'},runtime=selected)
        self.assertIsNone(unknown['estimated_usd'])
        observed=usage_record({'trial_name':'fixture','agent_result':{
            'n_input_tokens':1000,'n_cache_tokens':500,'n_output_tokens':100}},probe=True,runtime=selected)
        self.assertAlmostEqual(observed['estimated_usd'],0.0042)
        self.assertEqual(observed['provenance'],'codex-0.155.1-exec-json')
        self.assertIn('no model usage',observed['billing'])
        row={'cleanup':True,'returncode':0,'grading_present':True,
             'outcome':{'classification':'failed'},'usage':observed}
        self.assertIsNone(protocol.stop_reason(row))
        self.assertEqual(protocol.stop_reason({**row,'usage':unknown}),'unknown_usage')


    @unittest.skipUnless(OWNING, 'Pinned campaign owning runtime required')
    def test_absent_mount_collection_does_not_bypass_mount_allowlist(self):
        from codex_pilot_environment import PilotEnvironment, SkillEvaluatorSecureDockerEnvironment
        with patch.object(SkillEvaluatorSecureDockerEnvironment, '__init__', return_value=None) as parent:
            PilotEnvironment(mounts=None)
            self.assertEqual(parent.call_args.kwargs['mounts'], ())
            with self.assertRaisesRegex(ValueError, 'Unexpected pilot mount'):
                PilotEnvironment(mounts=[{'target':'/host'}])
            self.assertEqual(parent.call_count, 1)

            agent = PilotEnvironment(mounts=None, auto_mounts=[{'target':'/logs/agent'}])
            self.assertTrue(agent._pilot_agent)
            self.assertEqual(parent.call_args.kwargs['mounts'], [])
            self.assertEqual(parent.call_args.kwargs['auto_mounts'], [{'target':'/logs/agent'}])
            self.assertIs(parent.call_args.kwargs['auto_mounting'], False)
            with self.assertRaisesRegex(ValueError, 'Unexpected pilot mount'):
                PilotEnvironment(auto_mounts=[{'target':'/host'}])
            with self.assertRaisesRegex(ValueError, 'automatic host mounts refused'):
                PilotEnvironment(auto_mounts=[{'target':'/logs/agent'}], auto_mounting=True)


    @unittest.skipUnless(OWNING, 'Pinned campaign owning runtime required')
    def test_released_options_parser_admits_only_declared_campaign_options(self):
        from evaluation_codex import CampaignCodex
        if not getattr(CampaignCodex, 'options_model', None):
            self.skipTest('Retained Harbor uses constructor kwargs')
        value = CampaignCodex.parse_options({'campaign_definition': '.github/evals/campaigns/gh-read-090.json',
            'control': 'good', 'present': True, 'live': False})
        self.assertTrue(value.present)
        with self.assertRaisesRegex(ValueError, 'Unknown option'):
            CampaignCodex.parse_options({'unreviewed_campaign_option': True})

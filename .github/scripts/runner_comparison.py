"""Credential-free runner comparison with one matched APM skill projection."""

import argparse
import gzip
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time

from evaluation_campaign import ROOT, no_credentials, purpose, revision, run, stage
from evaluation_campaign_core import require
from evaluation_tasks import load
from qualify_evaluator_candidate import native_compose_config, run_native
import skill_reports as reports

DEFINITIONS = (
    '.github/evals/campaigns/pester-runner-comparison-1720-sol62.json',
    '.github/evals/podman/storage/comparison-controls.json',
)
EVAL_ONLY = 'podman/evals'
ASSETS = (
    'msgraph/references/graph-api-index.db',
    'msgraph/references/graph-api-index.json',
)
PROBE_ENTRY = 'runner_comparison_observe.py'
SKILL_ROOT = '/workspace/skills/'
OBSERVATION = 'runner-comparison-skills.json'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def manifest(path):
    return {p.relative_to(path).as_posix(): sha(p) for p in sorted(reports.regular_tree(path))}


def lock_pins(path):
    import yaml

    return {(row['repo_url'], row['virtual_path']): row['resolved_commit']
            for row in yaml.safe_load(path.read_bytes())['dependencies']}


def deploy(root):
    """Render the locked skill dependencies in a fresh, isolated APM project."""
    project = root / 'deployment'
    project.mkdir()
    members = ('.apm', '.apm-version', 'apm.yml', 'apm.lock.yaml')
    archive = root / 'apm-source.tar'
    with archive.open('xb') as stream:
        subprocess.run(['git', 'archive', revision(), '--', *members], cwd=ROOT,
                       stdout=stream, timeout=30, check=True)
    with tarfile.open(archive) as source:
        source.extractall(project, filter='data')
    lock = project / 'apm.lock.yaml'
    pins = lock_pins(lock)
    executable = Path(os.environ['APM_EXECUTABLE']).resolve(strict=True)
    version = (project / '.apm-version').read_text().strip()
    actual = subprocess.check_output([executable, '--version'], text=True, timeout=15)
    require(f'CLI version {version} ' in actual, 'Comparison APM version mismatch')
    env = {key: os.environ[key] for key in ('PATH', 'TMPDIR', 'SYSTEMROOT') if key in os.environ}
    env.update(XDG_CACHE_HOME=str(root / 'apm-cache'), XDG_CONFIG_HOME=str(root / 'apm-config'),
               XDG_DATA_HOME=str(root / 'apm-data'), GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0')
    with (root / 'apm-install.log').open('x') as log:
        subprocess.run([executable, 'install', '--no-frozen', '--only', 'apm', '--target', 'codex'],
                       cwd=project, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=180, check=True)
    require(lock_pins(lock) == pins, 'Comparison APM dependency resolution drift')
    return project / '.agents/skills'


class Qualification:
    """Share the real staging and reader, varying only the native dispatch."""

    def __init__(self, root, deployed):
        from skill_evidence import JSON_LIMIT

        self.direct = False
        self.package = root / 'package'
        self.package.mkdir()
        self.skills = self.package / 'skills'
        original = manifest(deployed)
        shutil.copytree(deployed, self.skills)
        require((self.skills / EVAL_ONLY).is_dir(), 'Expected evaluation-only path is unavailable')
        shutil.rmtree(self.skills / EVAL_ONLY)
        require(not list(self.skills.rglob('evals')), 'Unreviewed evaluation-only directory')
        self.members = manifest(self.skills)
        require(self.members == {member: digest for member, digest in original.items()
                                 if not member.startswith(EVAL_ONLY + '/')},
                'Comparison projection changed supporting skill files')
        self.archives = self.package / 'assets'
        self.archives.mkdir()
        commands = ['COPY build/runner-comparison/ /opt/aeb-runner-comparison/']
        shipped_assets = {}
        for member in ASSETS:
            source = self.skills / member
            require(JSON_LIMIT < source.stat().st_size <= 32 * 1024 * 1024, 'Review comparison asset bounds')
            target = self.archives / (source.name + '.gz')
            with target.open('xb') as stream:
                with gzip.GzipFile(filename='', mode='wb', fileobj=stream, mtime=0) as compressed:
                    with source.open('rb') as raw:
                        shutil.copyfileobj(raw, compressed)
            require(target.stat().st_size <= JSON_LIMIT, 'Comparison asset cannot fit evidence limit')
            shipped_assets[member] = {'sha256': self.members[member], 'size': source.stat().st_size,
                                      'archive_sha256': sha(target), 'archive_size': target.stat().st_size}
            dest = SKILL_ROOT + member
            commands.append(f"RUN gzip -dc /opt/aeb-runner-comparison/{target.name} > {dest} "
                            f"&& echo '{self.members[member]}  {dest}' | sha256sum -c --strict "
                            f"&& chmod 444 {dest} && rm /opt/aeb-runner-comparison/{target.name}")
            source.unlink()
        shutil.copyfile(ROOT / '.github/scripts' / PROBE_ENTRY, self.archives / 'observe.py')
        self.dockerfile = '\n'.join(commands) + '\n'
        self.receipt = {'excluded': EVAL_ONLY, 'skill_members': self.members, 'assets': shipped_assets,
                        'skills': sorted(p.parent.name for p in self.skills.glob('*/SKILL.md'))}
        reports.write_json(root / 'projection.json', self.receipt)

    def expected(self, target, present):
        return {member: digest for member, digest in self.members.items()
                if present or not member.startswith(target + '/')}

    def prepare_task(self, task, target, present):
        """Apply the same files before the campaign captures and checks the task."""
        env = task / 'environment'
        actual = env / 'skills'
        expected = self.expected(target, present)
        require(manifest(actual) == {m: h for m, h in expected.items() if m.startswith(target + '/')},
                'APM comparison target differs from ordinary staging')
        shutil.copytree(self.skills, actual, dirs_exist_ok=True,
                        ignore=lambda path, _: [target] if Path(path) == self.skills and not present else [])
        require(manifest(actual) == {m: h for m, h in expected.items() if m not in ASSETS},
                'Staged comparison bundle drift')
        shutil.copytree(self.archives, env / 'build/runner-comparison')
        dockerfile = env / 'Dockerfile'
        original = dockerfile.read_text()
        require('COPY skills/ /workspace/skills/\n' in original, 'Expected native skill copy is unavailable')
        final_user = 'USER agent\n' if original.endswith('USER agent\n') else ''
        dockerfile.write_text(original.removesuffix(final_user) + self.dockerfile + final_user)

    def observe(self, trial, target, present, destination):
        receipts = list(trial.rglob(OBSERVATION))
        require(len(receipts) == 1, 'Missing real-CLI skill bundle observation')
        observation = reports.read_json(receipts[0], limit=65536)
        expected = self.expected(target, present)
        verified = {'workspace': expected, 'codex': expected}
        require(observation == verified, 'Real-CLI skill bundle differs from staged projection')
        # Publish only the validated path/hash mapping, with stable serialization.
        reports.write_json(destination, verified)
        return sha(destination)

    def run_job(self, harbor, trial, config_path, destination, env, log):
        """Retain the real Harbor job and feed the unchanged trial to the collector."""
        from harbor.models.job.config import JobConfig

        job_root = config_path.parent / 'harbor'
        job = JobConfig(job_name=config_path.stem, jobs_dir=job_root, agents=[trial.agent],
                        tasks=[trial.task], environment=trial.environment, verifier=trial.verifier,
                        timeout_multiplier=trial.timeout_multiplier, n_concurrent_trials=1,
                        n_attempts=1, retry={'max_retries': 0}, skip_credential_checks=True)
        job_config = config_path.with_suffix('.harbor.json')
        job_config.write_text(job.model_dump_json(indent=2))
        code = run_native([harbor, 'run', '--config', str(job_config)], env=env, log=log, timeout=1200)
        job_dir = job_root / job.job_name
        if not job_dir.exists():
            require(code != 0, 'Harbor succeeded without a job directory')
            return code, destination
        results = sorted(job_dir.glob('*/result.json'))
        if not results:
            require(code != 0, 'Harbor succeeded without a trial')
            return code, destination
        require(len(results) == 1, 'Unexpected Harbor trial population')
        native = results[0].parent
        require(native.resolve() == native and results[0].resolve() == results[0],
                'Linked Harbor result refused')
        result = reports.read_json(results[0])
        native_config = result['config']
        require(native.name == result['trial_name'] and native.name.startswith(trial.task.path.name + '__')
                and Path(native_config['task']['path']) == trial.task.path
                and native_config['environment']['import_path'] == trial.environment.import_path
                and native_config['agent']['import_path'] == trial.agent.import_path
                and native_config['agent']['model_name'] == trial.agent.model_name
                and native_config['timeout_multiplier'] == trial.timeout_multiplier,
                'Harbor changed trial identity or settings')
        copy = destination.with_name(native.name)
        shutil.copytree(native, copy, symlinks=True)
        return code, copy


def reduced(root):
    ledger = reports.read_json(root / 'evidence/attempt-ledger.json')
    return {
        'cleanup': ledger['cleanup_complete'],
        'rows': [{key: row.get(key) for key in ('case', 'variant', 'state', 'outcome',
                    'cleanup', 'submission', 'custom_metrics', 'comparison_skill_bundle')} for row in ledger['entries']],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage-only', action='store_true')
    parser.add_argument('--probe-only', action='store_true', help='Run only the 16 matched CLI probe trials.')
    parser.add_argument('--apm-deployment', type=Path,
                        help='Use an already verified deployment for local staging only.')
    args = parser.parse_args()
    require(args.apm_deployment is None or args.stage_only, 'External APM deployment is staging only')
    no_credentials()
    tasks = [load(ROOT / definition) for definition in DEFINITIONS]
    modes = ('probe',) if args.probe_only else ('oracle', 'probe')
    runners = ('campaign', 'harbor')
    planned = len(runners) * sum(len(task.cases(mode)) * len(task.definition['variants']) * task.definition['trials']
                                 for task in tasks for mode in modes)
    require(not args.probe_only or planned == 16, 'Unexpected comparison probe trial population')
    output = args.output.absolute()
    require(output.resolve() == output and not output.is_relative_to(ROOT), 'Use an isolated output directory')
    output.mkdir()
    deployment = args.apm_deployment if args.apm_deployment is not None else deploy(output)
    qualification = Qualification(output, deployment)
    if not args.stage_only:
        native_compose_config(ROOT)
    results = []
    summary = {'inference': False, 'revision': revision(), 'complete': False,
               'stage_only': args.stage_only, 'probe_only': args.probe_only, 'planned_trials': planned, 'results': results}
    reports.write_json(output / 'comparison.json', summary)
    for task in tasks:
        slug = task.definition['source_case']
        for mode in modes:
            case = output / slug / mode
            case.mkdir(parents=True)
            if args.stage_only:
                _, _, captures, _ = stage(case, task, mode, qualification=qualification)
                results.append({'case': slug, 'mode': mode, 'profile': purpose(task, mode),
                                'captured_tasks': len(captures)})
                continue
            runs = {}
            for runner in runners:
                qualification.direct = runner == 'harbor'
                started = time.monotonic()
                run(case / runner, task, mode, qualification=qualification)
                runs[runner] = {**reduced(case / runner), 'elapsed_seconds': round(time.monotonic() - started, 3)}
            require(runs['campaign']['rows'] == runs['harbor']['rows'], 'Runner outcome or evidence parity failed')
            results.append({'case': slug, 'mode': mode, **runs})
            reports.write_json(output / 'comparison.json', summary)
    reports.write_json(output / 'comparison.json', {**summary, 'complete': True})


if __name__ == '__main__':
    main()

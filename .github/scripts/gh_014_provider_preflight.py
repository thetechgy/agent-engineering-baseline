"""Require credential-free gh-014 provider connectivity before a paid attempt."""

import argparse
import asyncio
import os
from pathlib import Path
import re
import subprocess

from codex_pilot_boundary import observe
from codex_pilot_descriptors import configuration_digest
from evaluation_campaign import no_credentials, purpose, revision, stage
from evaluation_campaign_core import require
from evaluation_campaign_selection import selected_task
from evaluation_runtime import ROOT, read_profile
from qualify_evaluator_candidate import native_compose_config
import skill_evidence
import skill_reports


CAMPAIGN = 'gh-014-current-v1-1720-sol62'
PROBE = r"""
if ! test -z "${OPENAI_API_KEY+x}${ANTHROPIC_API_KEY+x}${GH_TOKEN+x}${GITHUB_TOKEN+x}"; then
    exit 1
fi
timeout 8 getent ahosts api.openai.com >/dev/null
printf 'dns %s\n' "$?"
for endpoint in https://api.openai.com/v1/models https://example.com/; do
    env -i PATH=/usr/bin:/bin curl -q --noproxy '*' --silent \
        --connect-timeout 8 --max-time 12 --output /dev/null \
        --write-out '%{http_code} %{time_namelookup} %{time_connect} %{time_appconnect} %{ssl_verify_result}\n' \
        "$endpoint"
    printf 'curl %s\n' "$?"
done
"""


def measurements(stdout):
    lines = stdout.splitlines()
    require(len(lines) == 5 and re.fullmatch(r'dns [0-9]{1,3}', lines[0]),
            'Unexpected network probe response')
    results = {'dns_exit': int(lines[0].split()[1])}
    for name, line, code in (('provider', lines[1], lines[2]), ('denied_control', lines[3], lines[4])):
        require(re.fullmatch(r'[0-9]{3}( [0-9]{1,3}\.[0-9]{6}){3} [0-9]{1,3}', line)
                and re.fullmatch(r'curl [0-9]{1,3}', code), 'Unexpected curl measurement')
        http, dns, tcp, tls, verify = line.split()
        results[name] = {'http': int(http), 'dns_seconds': float(dns), 'tcp_seconds': float(tcp),
                         'tls_seconds': float(tls), 'tls_verify_code': int(verify),
                         'curl_exit': int(code.split()[1])}
    return results


def require_ready(receipt):
    require(receipt['containment_verified'], 'Agent containment was not verified')
    require(receipt['cleanup_complete'], 'Connectivity probe cleanup was incomplete')
    for location in ('host', 'agent'):
        row = receipt[location]
        provider = row['provider']
        require(row['dns_exit'] == 0 and provider['curl_exit'] == 0 and provider['http'] == 401
                and provider['tls_seconds'] > 0 and provider['tls_verify_code'] == 0,
                f'Provider DNS or unauthenticated HTTPS check failed on {location}')
    control = receipt['host']['denied_control']
    require(control['curl_exit'] == 0 and 100 <= control['http'] <= 599
            and control['tls_seconds'] > 0 and control['tls_verify_code'] == 0,
            'Host control destination was unavailable')
    blocked = receipt['agent']['denied_control']
    require(blocked['curl_exit'] in (35, 52, 56, 97) and blocked['http'] == 0
            and blocked['tls_seconds'] == 0, 'Agent control destination was not conclusively blocked')


async def run(root, receipt):
    from harbor.models.trial.config import TrialConfig
    from harbor.trial.trial import Trial

    from codex_pilot import resources

    native_compose_config(ROOT)
    task = selected_task(CAMPAIGN)
    owner = read_profile(ROOT / task.definition['runtime_profile'])['resolved']
    profile, _, _ = skill_evidence.custom_contract('gh', purpose=purpose(task, 'live'))
    require(profile['campaign']['environment_import'] == 'evaluation_codex:CampaignGhEnvironment',
            'Unexpected gh environment')
    receipt.update(campaign=CAMPAIGN, source=revision(), cli=owner['cli'], model=owner['model'],
                   inference=False, stage='prepare')
    root.mkdir()
    _, tasks, staged, extra = stage(root, task, 'live')
    native = tasks['current']['gh-014']
    task.launch_context(root, native, True, extra)
    current, = (row for row in staged if row['case_id'] == 'gh-014' and row['arm'] == 'with_skill')
    receipt['task_checksum'] = current['task_checksum']
    receipt['configuration_sha256'] = configuration_digest((native / 'task.toml').read_bytes())
    receipt['remaining_members_sha256'] = skill_evidence.identity(
        {key: value for key, value in current['members'].items() if key != 'task.toml'})

    host = subprocess.run(['sh', '-c', PROBE], text=True, capture_output=True, check=True, timeout=38)
    receipt['host'] = measurements(host.stdout)
    baseline = resources()
    trial = await Trial.create(TrialConfig.model_validate({
        'task': {'path': str(native)}, 'trial_name': 'gh-014-credential-free-connectivity',
        'trials_dir': str(root / 'trials'), 'agent': {'name': 'oracle'},
        'environment': {'import_path': profile['campaign']['environment_import']},
        'timeout_multiplier': 1.0,
    }))
    require(trial.task.checksum == current['task_checksum'], 'Native task checksum drift')
    environment = trial.agent_environment
    require(not set(extra) & os.environ.keys(), 'Unexpected ambient trial metadata')
    os.environ.update(extra)
    try:
        receipt['stage'] = 'container_start'
        trial._init_result()
        await trial._setup_agent_environment()
        await environment.run_healthcheck()
        plan = trial._network_plan()
        receipt['stage'] = 'agent_policy'
        async with trial._phase_network_policy(environment, baseline_policy=plan.agent_env_baseline,
                                               phase_policy=plan.agent_phase):
            boundary = await observe(environment)
            receipt['containment_verified'] = True
            receipt['policy_sha256'] = boundary['policy_sha256']
            receipt['stage'] = 'agent_request'
            result = await environment.exec(
                'test "$(id -u)" = 1000 || exit 1\n' + PROBE, user='agent', timeout_sec=38)
            require(result.return_code == 0, 'Uncredentialed agent probe could not execute')
            receipt['agent'] = measurements(result.stdout or '')
            receipt['stage'] = 'measurement_complete'
    finally:
        try:
            await environment.stop(delete=True)
            receipt['cleanup_complete'] = resources() == baseline
            require(receipt['cleanup_complete'], 'Probe left Docker resources')
        finally:
            trial._close_logger_handler()
            for key in extra:
                os.environ.pop(key, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    no_credentials()
    output = args.output.absolute()
    require(output.resolve() == output and not output.is_relative_to(ROOT), 'Output must be outside checkout')
    output.mkdir()
    receipt = {'ready': False, 'containment_verified': False, 'cleanup_complete': False}
    try:
        asyncio.run(run(output / 'work', receipt))
        require_ready(receipt)
        receipt['ready'] = True
    finally:
        skill_reports.write_json(output / 'connectivity.json', receipt)


if __name__ == '__main__':
    main()

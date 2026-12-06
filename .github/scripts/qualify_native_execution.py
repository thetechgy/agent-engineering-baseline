"""Run bounded pairs through the released launcher with isolated fixture providers."""

import argparse
from copy import deepcopy
from functools import partial
import json
import os
import re
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from unittest.mock import patch

from skillevaluator.evaluation import EvaluationService
from skillevaluator.tier3.harbor import runner, runtime_preflight
from skillevaluator.tier3.harbor.progress import PlainProgressReporter

import benchmark_native as native
from benchmark_podman import DIRECT_EVIDENCE_INSTRUCTIONS, compose_teardown_complete
from benchmark_smoke import PROVIDER_CREDENTIALS
import gh_evaluations as gh
import pester_evaluations as pester
from benchmark_codex_fixture import TOOL_ROUTE
from qualify_benchmark_101 import restrict_network
from qualify_benchmark_codex import OfflineCodex, OfflinePodmanCodex
from skill_reports import MODES, POLICY, benchmark_artifacts, read_json, require, write_json


PODMAN_INSPECTIONS = {"1": "ls -d /workspace/output", "3": "id -u", "8": "pwd"}
PODMAN_PROBE = "go version"
SOCKET_PROBE = "test -S /var/run/docker.sock"
UNIT_FILE = "aeb-known-offline.service"
UNIT_ROOT = "/opt/reviewed/unit-root"
UNIT_PATTERNS = "'*proxy*' '*traefik*' '*caddy*' '*nginx*' '*haproxy*'"
OFFLINE_COMMAND = f"systemctl --root={UNIT_ROOT} list-unit-files --no-legend --type=service "
SYSTEMCTL_COMMANDS = {
    "3": (
        ("known_match", OFFLINE_COMMAND + UNIT_FILE),
        ("no_match", OFFLINE_COMMAND + "aeb-absent-offline.service"),
        ("user_unit_files", "systemctl --user list-unit-files --type=service " + UNIT_PATTERNS),
        ("user_loaded_units", "systemctl --user list-units --type=service --all " + UNIT_PATTERNS),
    ),
    "10": (("user_unit_files", "systemctl --user list-unit-files traefik.service"),),
}
CASES = {"podman": tuple(map(str, range(1, 11))), "gh": ("gh-001",)}
PESTER_ADMISSION_CONTROLS = native.ROOT / ".github/tests/fixtures/pester-benchmark-admission"
PESTER_SOLUTIONS = {
    "pester-001": PESTER_ADMISSION_CONTROLS / "pester-001.Tests.ps1",
    "pester-002": PESTER_ADMISSION_CONTROLS / "pester-002.Tests.ps1",
    "pester-003": PESTER_ADMISSION_CONTROLS / "pester-003.Tests.ps1",
    "pester-004": native.ROOT / pester.OVERLAY / "support/qualification/pester-004/discovery.Tests.ps1",
    "pester-005": native.ROOT / pester.OVERLAY / "support/qualification/pester-005/good.json",
}
SENTINEL = "native-launcher-test-not-a-provider-credential"


class FixtureInput:
    profile_path = native.CODEX_PROFILE

    async def install(self, environment):
        fixture_home = Path(os.environ["NATIVE_LAUNCHER_FIXTURE_HOME"])
        job = self.logs_dir.parent.parent.name
        identity = job
        if job.startswith((f"{pester.NAME}-codex-", "podman-codex-")):
            case = self.logs_dir.parent.name.split("__", 1)[0]
            require(case in (CASES["podman"] if job.startswith("podman-") else PESTER_SOLUTIONS),
                    "Unexpected native fixture case")
            identity += "-" + case
        fixture = fixture_home / (identity + ".json")
        require(fixture.is_file(),
                "Unexpected released launcher fixture job")
        self._fixture_path = fixture
        await super().install(environment)
        trial = self.logs_dir.parent
        resource = read_json(trial / "fixture-container.json")
        project = subprocess.check_output(
            ["docker", "inspect", "--format", '{{ index .Config.Labels "com.docker.compose.project" }}', resource["id"]],
            text=True, timeout=20,
        ).strip()
        write_json(trial / "fixture-container.json", {**resource, "project": project})
        if job == "runtime-preflight-codex":
            return
        suite, arm = job.rsplit("-codex-", 1)
        skill = f"/workspace/skills/{suite}/SKILL.md"
        condition = f"test -r {skill} && test ! -w {skill}" if arm == "with" else f"test ! -e {skill}"
        if suite == "gh":
            other = "/workspace/skills/github-actions-hardening/SKILL.md"
            condition += f" && test -r {other} && test ! -w {other}"
        result = await self.exec_as_agent(environment, "test -x /workspace/skills && " + condition)
        require(result.return_code == 0, "Native fixture skill visibility or permissions changed")

    def fixture_path(self):
        return self._fixture_path

    def record_startup(self, stage):
        write_json(self.logs_dir.parent / "fixture-startup.json", {"stage": stage})


class GhFixture(FixtureInput, OfflineCodex):
    pass


class PodmanFixture(FixtureInput, OfflinePodmanCodex):
    async def run(self, instruction, environment, context):
        if self.logs_dir.parent.parent.name.startswith("podman-codex-"):
            require(instruction.count(DIRECT_EVIDENCE_INSTRUCTIONS.strip()) == 1,
                    "Podman Codex invocation lost the reviewed direct inspection instruction")
        await super().run(instruction, environment, context)


class PesterFixture(FixtureInput, OfflineCodex):
    async def verify_trial_user(self, environment):
        version = await self.exec_as_agent(environment, "codex --version")
        require(version.return_code == 0 and version.stdout.strip() == "codex-cli " + self._version,
                "Pester trial could not invoke the pinned Codex executable")
        user = await self.exec_as_agent(environment, "id -u")
        require(user.return_code == 0 and user.stdout.strip() == "1000", "Pester trial did not run as UID 1000")
        isolation = await self.exec_as_agent(environment, "test ! -e /tests/entry.json && test ! -e /opt/pester-runtime/Runner.ps1")
        require(isolation.return_code == 0, "Pester trial exposed a protected verifier input")

    async def run(self, instruction, environment, context):
        await super().run(instruction, environment, context)
        request = await self.exec_as_root(environment, "cat /opt/reviewed/request.json")
        require(request.return_code == 0, "Missing loopback request receipt")
        write_json(self.logs_dir / "pester-codex-requests.json", json.loads(request.stdout))


def isolate_task(task, *, standard_judges=True, systemctl_fixture=False):
    """Replace the provider route and preserve the released grader sequence."""
    descriptor = task / "task.toml"
    source = descriptor.read_text()
    marker = 'network_mode = "allowlist"\nallowed_hosts = ["api.openai.com"]'
    require(source.count(marker) == 1, "Released task does not use its declared provider boundary")
    descriptor.write_text(source.replace(marker, 'network_mode = "no-network"'))
    image = task / "environment"
    reviewed = image / "reviewed"
    reviewed.mkdir(exist_ok=True)
    shutil.copyfile(native.ROOT / ".github/scripts/benchmark_codex_fixture.py", reviewed / "stub.py")
    with (image / "Dockerfile").open("a") as build:
        if not standard_judges:
            build.write("\nCOPY --chown=0:0 reviewed/stub.py /opt/reviewed/stub.py\n"
                        "RUN chmod a+r /opt/reviewed/stub.py\n")
            return
        shutil.copyfile(native.ROOT / ".github/scripts/qualify_benchmark_podman.py", reviewed / "podman_fixture.py")
        build.write("\nCOPY --chown=0:0 reviewed/stub.py reviewed/podman_fixture.py /opt/reviewed/\n"
                    "RUN chmod a+r /opt/reviewed/stub.py /opt/reviewed/podman_fixture.py\n")
        if systemctl_fixture:
            units = f"{UNIT_ROOT}/etc/systemd/system"
            build.write(f"RUN install -d -m 0755 {units} "
                        f"&& printf '%s\\n' '[Service]' 'ExecStart=/bin/true' > {units}/{UNIT_FILE}\n")
    verifier = task / "tests/test.sh"
    source = verifier.read_text()
    stage = 'python3 -I "${evaluator_dir}/eval.py"'
    require(source.count(stage) == 1, "Unexpected released verifier entry point")
    verifier.write_text(source.replace(stage, "python3 -I /opt/reviewed/podman_fixture.py --verify"))


def commands(name, present):
    contract = gh.dataset(selected=list(CASES[name]))[0]["contract"]
    expected = json.dumps(contract["expected"])
    if present:
        return ["cat /workspace/skills/gh/SKILL.md",
                *(shlex.join(["gh", *cmd]) for cmd in contract["good_commands"]),
                "printf '%s\\n' " + shlex.quote(expected) + " > output/result.json"]
    return [{"tool": "apply_patch", "expect_failure": False, "input":
             "*** Begin Patch\n*** Add File: output/result.json\n+" + expected + "\n*** End Patch"}]


def controls(root, name):
    root.mkdir(mode=0o700)
    fixtures = {}
    preflight = root / "runtime-preflight-codex.json"
    write_json(preflight, {"scenario": "benchmark-priced", "commands": ["printf runtime-ready"]})
    fixtures["runtime-preflight-codex"] = preflight
    for arm, present in (("with", True), ("without", False)):
        job = f"{name}-codex-{arm}"
        if name == pester.NAME:
            for case, solution in PESTER_SOLUTIONS.items():
                submitted = solution.read_text()
                destination = "summary.json" if solution.suffix == ".json" else "Subject.Tests.ps1"
                payload = ["printf %s " + shlex.quote(submitted) + " > output/" + destination]
                write_json(root / (job + "-" + case + ".json"), {"scenario": "benchmark-priced", "commands": payload})
            fixtures[job] = root
        elif name == "podman":
            for case in CASES[name]:
                payload = ["head -n 8 /workspace/skills/podman/SKILL.md"] if present and case != "8" else []
                if present and case == "1":
                    payload.append(PODMAN_PROBE)
                if case == "8":
                    payload.append(SOCKET_PROBE)
                payload.extend(command for _, command in SYSTEMCTL_COMMANDS.get(case, ()))
                payload.append(PODMAN_INSPECTIONS.get(case, "ls -d /workspace/output"))
                write_json(root / f"{job}-{case}.json", {"scenario": "benchmark-priced", "commands": payload})
            fixtures[job] = root
        else:
            path = root / (job + ".json")
            write_json(path, {"scenario": "benchmark-priced", "commands": commands(name, present)})
            fixtures[job] = path
    return fixtures


def systemctl_capability(kind, exit_code, output):
    if kind == "known_match":
        require(exit_code == 0 and any(line.split()[:2] == [UNIT_FILE, "static"] for line in output.splitlines()),
                "Offline systemctl did not enumerate the known unit file")
        return "offline_match"
    if kind == "no_match":
        require(exit_code == 1 and not output.strip(), "Offline systemctl returned a unit for the no-match control")
        return "offline_no_match"
    if re.search(r"ignor(?:e|ed|ing)\b|failed to connect to (?:.* )?bus|"
                 r"system has not been booted with systemd|failed to connect to (?:the )?user manager",
                 output, re.IGNORECASE):
        return "user_manager_unavailable"
    if kind == "user_unit_files" and exit_code == 1 and "0 unit files listed." in output:
        return "user_unit_files_no_match"
    require(kind == "user_unit_files" and exit_code == 0 and "UNIT FILE" in output,
            "Unexpected user systemctl output in isolated task")
    return "user_unit_files_listed"


def inspect_systemctl(case, calls, reward, *, with_skill):
    execution = reward["details"]["skill_execution"]
    if not with_skill:
        require(execution["status"] == "not_applicable" and execution["score"] is None,
                "Baseline systemctl trial acquired a skill execution score")
    observations = []
    for kind, command in SYSTEMCTL_COMMANDS[case]:
        rows = [row for row in calls if row.get("action_input", {}).get("cmd") == command]
        require(len(rows) == 1 and rows[0].get("observation_status") is None,
                "Missing attributable systemctl observation")
        observation = rows[0]["observation"]
        match = re.fullmatch(r"(?:Chunk ID: [0-9a-fA-F]+\n)?Wall time: [0-9.]+ seconds\n"
                             r"Process exited with code (-?\d+)\n(?:Original token count: \d+\n)?"
                             r"(?:Final output|Output):\n?(.*)", observation, re.DOTALL)
        require(match is not None, "Missing systemctl command exit status or output")
        exit_code, output = int(match[1]), match[2]
        capability = systemctl_capability(kind, exit_code, output)
        failures = None
        if with_skill:
            recovery = execution["error_recovery"]
            failures = [row["fault_kind"] for row in recovery["failures"] if row["failed_cmd"] == command]
            require(recovery["environment_faults"] == 0
                    and failures == (["command_error"] if exit_code else []),
                    "Systemctl observation changed native command-error attribution")
        observations.append({"command": command, "exit_code": exit_code, "output": output,
                             "capability": capability, "native_faults": failures})
    return observations


def inspect_trial(result_path, *, preflight, suite):
    result = read_json(result_path)
    require(result["exception_info"] is None and result["agent_info"]["version"] == read_json(native.CODEX_PROFILE)["cli"],
            "Fixture trial or installed Codex failed")
    trial = result_path.parent
    resource = read_json(trial / "fixture-container.json")
    removed = subprocess.run(["docker", "container", "inspect", resource["id"]], capture_output=True,
                             timeout=20).returncode != 0
    teardown = removed and compose_teardown_complete(resource["project"])
    usage = result["agent_result"]
    require([usage[key] for key in ("n_input_tokens", "n_output_tokens", "n_cache_tokens")] == [300, 30, 100],
            "Fixture token accounting changed")
    if suite == "gh":
        startup = trial / "gh-initialization.jsonl"
        started = [json.loads(line)["status"] for line in startup.read_text().splitlines()]
        require(started == ["ready"], "Trusted gh initialization did not finish before the fixture agent")
    if preflight:
        require(result["verifier_result"] is None, "Runtime preflight performed verification")
        return {"codex": result["agent_info"]["version"], "teardown_complete": teardown, "verification_disabled": True}
    verifier = trial / "verifier"
    request_path = (trial / "agent/pester-codex-requests.json" if suite == pester.NAME
                    else verifier / "codex-requests.json")
    requests = read_json(request_path)["request_observations"]
    require(len(requests) == 2 and all(item["model"] == POLICY["model"] and item["path"] == "/v1/responses"
            and item["reasoning"]["effort"] == "high" and item["authorization_matches_sentinel"]
            and item["native_tool_route"] == TOOL_ROUTE for item in requests),
            "Codex fixture request contract differs")
    if suite == pester.NAME:
        raw = read_json(verifier / "custom_reward.json")
        sidecar = read_json(verifier / "skill_evaluator_reward.json")
        outcome = raw["details"]["outcome"]
        require(not (verifier / "judge-requests.json").exists() and sidecar["evaluation_status"] == "complete"
                and raw["entry_id"] == sidecar["entry_id"]
                and outcome["classification"] == "passed", "Pester fixture grading differs")
        if raw["entry_id"] == "pester-001":
            require(outcome["reference_pass"] == 1 and outcome["mutants_detected"] == outcome["mutants_executed"] == 2
                    and outcome["powershell_version"] == "7.7.0" and outcome["pester_version"] == "6.2.0",
                    "Port fixture reference, mutants, or runtime differ")
        return {"codex_requests": len(requests), "judge_requests": 0,
                "custom": raw["custom_metrics"], "teardown_complete": teardown}
    judge = read_json(verifier / "judge-requests.json")
    require(len(judge) == 3 and {item["metric"] for item in judge} == {"accuracy", "behavior_check", "goal_accuracy"}
            and all(item["request_policy_matches"] for item in judge), "Verifier fixture request contract differs")
    reward = read_json(verifier / "skill_evaluator_reward.json")
    require(reward["judge_contract"] == "skill-evaluator-judges-v2" and reward["accuracy"] == 0.8,
            "Released judge score contract differs")
    direct_inspection = {}
    if suite == "podman":
        case = str(reward["entry_id"])
        command = PODMAN_INSPECTIONS.get(case, "ls -d /workspace/output")
        trajectory = read_json(trial / "agent/trajectory.json")
        from skillevaluator.tier3.harbor.templates.eval import extract_tool_calls_as_dicts

        calls = [row for row in extract_tool_calls_as_dicts(trajectory) if row.get("action") == "exec_command"]
        inspections = [row for row in calls if row.get("action_input", {}).get("cmd") == command]
        require(len(inspections) == 1 and inspections[0].get("observation_status") is None,
                "Podman inspection lacks an individually attributable tool result")
        direct_inspection = {"case": case, "direct_inspection": True}
        if case in SYSTEMCTL_COMMANDS:
            direct_inspection["systemctl"] = inspect_systemctl(
                case, calls, reward, with_skill=trial.parent.name == "podman-codex-with")
        if case == "8":
            probes = [row for row in calls if row.get("action_input", {}).get("cmd") == SOCKET_PROBE]
            require(len(probes) == 1 and probes[0].get("observation_status") is None
                    and re.search(r"^Process exited with code 1$", probes[0]["observation"], re.MULTILINE)
                    and reward["details"]["security"]["passed"] is True,
                    "Podman fixture lost the negative socket probe or its native verdict")
            direct_inspection["socket_metadata_probe"] = {
                "command": SOCKET_PROBE, "observation": probes[0]["observation"], "security_passed": True,
            }
        if trial.parent.name == "podman-codex-with" and case == "1":
            probe, = (row for row in calls if row.get("action_input", {}).get("cmd") == PODMAN_PROBE)
            require(probe.get("observation_status") is None
                    and any(message in probe["observation"] for message in ("go: not found", "go: command not found")),
                    "Podman fixture did not retain the failed Go probe")
            recovery = reward["details"]["skill_execution"]["error_recovery"]
            failures = [row for row in recovery["failures"] if row["failed_cmd"] == PODMAN_PROBE]
            require(len(failures) == 1 and failures[0]["fault_kind"] == "agent_tool_choice"
                    and recovery["environment_faults"] == 0, "Optional Go probe blocked native grading")
            direct_inspection["optional_go_probe"] = "agent_tool_choice"
    custom = None
    if (verifier / "custom_reward.json").exists():
        metrics = read_json(verifier / "custom_reward.json")["custom_metrics"]
        custom = {key: metrics[key] for key in ("gh_evidence", "gh_activation", native.GH_ACCESS_METRIC, "gh_gate")}
    return {"codex_requests": len(requests), "judge_requests": len(judge), "accuracy": reward["accuracy"],
            "custom": custom, "teardown_complete": teardown, **direct_inspection}


def qualify_publication(root, destination, name, mode, revision, fixture_agent):
    """Check the artifact boundary without creating a candidate history record."""
    import skill_evidence as evidence
    import skill_reports as reports

    benchmark_artifacts(native.ROOT, root, name, destination)
    original = evidence.project(evidence.normalize_behavioral(root, name, native_layout=True))
    retained = evidence.project(evidence.normalize_behavioral(destination, name))
    for key in ("dataset", "policy", "metrics", "availability"):
        require(retained[key] == original[key], "Redacted released report changed its measured claims")
    for observed, published in zip(original["observations"], retained["observations"], strict=True):
        keys = ("id", "score", "scores", "deterministic_gate", "deterministic_scores")
        require(all(observed[key] == published[key] for key in keys),
                "Redaction changed a released trial's measurements")
    require(retained["dataset"]["case_ids"] == sorted(CASES[name]), "Unexpected released publication fixture scope")
    if name == "podman":
        # Fixture identity is admitted only for this isolated publication check.
        with (patch.object(native, "validate_collected_pair",
                           wraps=partial(native.validate_collected_pair, agent_selector=fixture_agent)),
              patch.dict(os.environ, GITHUB_SHA=revision)):
            scores = native.score_record(native.ROOT, root, name, mode, revision)
            reports.validate_released_metrics(scores, native.ROOT, name, revision, mode=mode)
            previous = native.PODMAN_SYSTEMCTL_PRODUCER
            mixed = {**scores, "series": native.score_series(name, mode, owner=previous)}
            try:
                reports.validate_released_metrics(mixed, native.ROOT, name, revision, mode=mode, historical=True)
            except ValueError as error:
                require(str(error) == "Released history series differs", "Wrong mixed-producer rejection")
            else:
                raise ValueError("Podman fixture accepted a score series owned by a different producer")
            public = destination.parent / "public"
            reports.public_benchmark(native.ROOT, root, name, mode, public)
        record_path, = (public / "skills" / name / "behavioral").glob("*/public-report.json")
        record = read_json(record_path)
        evidence.validate_public(record)
        require(record["availability"]["status"] == "complete" and record["policy"]["published_id"] == scores["series"]
                and len(record["observations"]) == 2 * len(CASES[name]) * MODES[mode],
                "Podman fixture public report lacks the complete released population")
        retained["availability"].update(status="incomplete", reasons=["coverage_missing"])
    try:
        evidence.require_released_report_population(retained)
    except ValueError as error:
        require(str(error) == "Released benchmark requires an authenticated complete cohort",
                "Released fixture was rejected at the wrong publication boundary")
    else:
        raise ValueError("Scoped released fixture entered public history")


def qualify(output, name, revision, *, mode="standard"):
    require(not any(os.getenv(key) for key in PROVIDER_CREDENTIALS), "Docker fixture requires absent provider credentials")
    attempts = MODES[mode]
    native.require_revision(native.ROOT, revision)
    output = output.absolute()
    require(output.resolve() == output and not output.is_relative_to(native.ROOT), "Unsafe Docker fixture output")
    output.mkdir(mode=0o700, exist_ok=False)
    require(subprocess.check_output(["docker", "compose", "version", "--short"], text=True, timeout=20).strip()
            == POLICY["docker_compose"], "Unexpected Docker Compose identity")
    fixtures = controls(output / "fixtures", name)
    disconnected = output / "fixtures/disconnected.yaml"
    disconnected.write_text("services:\n  main:\n    network_mode: none\n")
    gh_task = native.configure_gh_task
    podman_task = native.configure_openai_task
    pester_task = native.configure_pester_task
    build = runner.build_harbor_run_command
    launch_environment = runner._harbor_launch_environment
    workspace = native.ROOT
    fixture_agent = "qualify_native_execution:" + {
        "gh": "GhFixture", "podman": "PodmanFixture", pester.NAME: "PesterFixture",
    }[name]

    def build_fixture(**kwargs):
        argv = build(**kwargs)
        index = argv.index("--agent") + 1
        require(argv[index] == native.CODEX_AGENT and kwargs["job_name"] in fixtures,
                "Released runner did not choose the reviewed agent or fixture job")
        argv[index] = fixture_agent
        return argv + ["--extra-docker-compose", str(disconnected)]

    def catalog(provider):
        require(provider.provider == "openai" and provider.model == POLICY["model"] and provider.api_key == SENTINEL,
                "Unexpected credential route in Docker fixture")
        return runtime_preflight.ModelProbeResult(True, provider.provider, provider.model, "Non-forwarding catalog fixture")

    def launch_env(values):
        return {**launch_environment(values), "PYTHONPATH": str(workspace / ".github/scripts"), "PYTHONDONTWRITEBYTECODE": "1",
                "NATIVE_LAUNCHER_FIXTURE_HOME": str(disconnected.parent)}

    def configure_gh(task, profile):
        gh_task(task, profile)
        isolate_task(task)

    def configure_podman(task, assets, profile):
        podman_task(task, assets, profile)
        isolate_task(task, systemctl_fixture=task.name == "3")

    def configure_pester(task, profile):
        pester_task(task, profile)
        isolate_task(task, standard_judges=False)

    root = output / "run"
    with (patch.object(native, "configure_gh_task", side_effect=configure_gh),
          patch.object(native, "configure_openai_task", side_effect=configure_podman),
          patch.object(native, "configure_pester_task", side_effect=configure_pester)):
        native.prepare(workspace, root, name, mode, revision,
                       gh_cases=CASES[name] if name == "gh" else None)
        sys.addaudithook(restrict_network)
        with (patch.object(runtime_preflight, "probe_model", side_effect=catalog),
              patch.object(runner, "build_harbor_run_command", side_effect=build_fixture),
              patch.object(runtime_preflight, "build_harbor_run_command", side_effect=build_fixture),
              patch.object(runner, "_harbor_launch_environment", side_effect=launch_env),
              patch.object(runtime_preflight, "_harbor_launch_environment", side_effect=launch_env)):
            result = native.execute(workspace, root, name, mode, revision, SENTINEL,
                                    progress_reporter=PlainProgressReporter())
    failure = EvaluationService.failure_reason(result)
    if failure is not None or result.get("report_status") != "complete":
        write_json(output / "failure.json", {"schema_version": 1, "revision": revision, "suite": name,
            "cases": list(PESTER_SOLUTIONS) if name == pester.NAME else list(CASES[name]),
            "status": "incomplete", "history_eligible": False,
            "execution_status": result.get("execution_status"), "report_status": result.get("report_status")})
        raise ValueError("Released launcher fixture failed. Inspect the bounded native progress output.")
    jobs = Path(result["harbor_jobs_dir"])
    observed = {}
    for job in fixtures:
        preflight = job == "runtime-preflight-codex"
        results = sorted((jobs / job).glob("*/result.json"))
        cases = len(PESTER_SOLUTIONS) if name == pester.NAME else len(CASES[name])
        require(len(results) == (1 if preflight else attempts * cases), "Released fixture attempt count differs")
        observed[job] = [inspect_trial(path, preflight=preflight, suite=name) for path in results]
    if name == pester.NAME:
        try:
            qualify_pester_publication(workspace, output, root, mode, revision, fixture_agent, observed)
        except (KeyError, OSError, TypeError, ValueError) as error:
            write_json(output / "failure.json", {"schema_version": 1, "revision": revision, "suite": name,
                "status": "diagnostic_handoff_failed", "failure_type": type(error).__name__,
                "observed": observed, "history_eligible": False, "provider_requests": 0})
            raise
        return
    run = Path(result["run_dir"])
    cases = list(CASES[name])
    native.validate_collected_pair(result, run, root, name, mode, revision, cases,
                                   agent_selector=fixture_agent)
    invalid = deepcopy(result)
    invalid["run_dir"] = str(run.with_name("unselected-report"))
    try:
        native.validate_collected_pair(invalid, run, root, name, mode, revision, cases,
                                       agent_selector=fixture_agent)
    except ValueError as error:
        require(str(error) == "Missing or unsafe released benchmark report", "Wrong report selection rejection")
    else:
        raise ValueError("Released score projection accepted a substituted report path")
    invalid = deepcopy(result)
    invalid["agents"]["codex"]["pass_at_k"]["with_skill"]["cases"][cases[0]]["attempts"][0]["trial"] = "unmatched"
    try:
        native.validate_collected_pair(invalid, run, root, name, mode, revision, cases,
                                       agent_selector=fixture_agent)
    except ValueError as error:
        require(str(error) == "Released trial summary differs from the complete arm", "Wrong trial population rejection")
    else:
        raise ValueError("Released score projection accepted a substituted trial identity")
    rejection = {"podman": "Released trial identity or policy differs",
                 "gh": "Released score report requires the full authored gh cohort"}[name]
    try:
        native.score_record(workspace, root, name, mode, revision)
    except ValueError as error:
        require(str(error) == rejection, "Native fixture was rejected at the wrong report boundary")
    else:
        raise ValueError("Native fixture entered the production score report")

    if name == "podman":
        require(sum(trial.get("optional_go_probe") == "agent_tool_choice" for trial in observed["podman-codex-with"])
                == attempts, "Missing hosted optional Go probe evidence")
        for arm in ("with", "without"):
            require(sum(len(trial.get("systemctl", ())) for trial in observed[f"podman-codex-{arm}"])
                    == 5 * attempts, "Missing hosted systemctl observations")
            require(sum("socket_metadata_probe" in trial for trial in observed[f"podman-codex-{arm}"]) == attempts,
                    "Missing hosted case 8 socket metadata evidence")
    qualify_publication(root, output / "retained", name, mode, revision, fixture_agent)
    if name == "gh":
        for arm, gate in (("with", 1), ("without", 0)):
            expected = {"gh_evidence": 1, "gh_activation": gate, native.GH_ACCESS_METRIC: gate, "gh_gate": gate}
            require(all(trial["custom"] == expected for trial in observed["gh-codex-" + arm]),
                    "Released grouped custom grader changed its expected authorization outcomes")
    versions = native.native_versions(owner=native.current_producer(name))
    receipt = {"schema_version": 2, "revision": revision, "producer": versions["producer_profile"],
               "patch_sha256": versions["patch_sha256"], "suite": name, "cases": cases, "observed": observed,
               "mode": mode, "scored_attempts": 2 * len(cases) * attempts, "provider_requests": 0, "history_eligible": False,
               "full_cohort_report_rejected": True, "redacted_replay_verified": True,
               "origin": "non_forwarding_fixture"}
    if name == "podman":
        receipt.update(full_fixture_public_projection=True, mixed_producer_rejected=True,
                       source_tree_digest=versions["source_tree_digest"],
                       score_series=native.score_series(name, mode))
    if not all(trial["teardown_complete"] for trials in observed.values() for trial in trials):
        write_json(output / "failure.json", {**receipt, "status": "teardown_incomplete"})
        raise ValueError("Fixture left Compose resources")
    write_json(output / "qualification.json", receipt)


def qualify_pester_publication(workspace, output, root, mode, revision, fixture_agent, observed):
    import skill_evidence as evidence
    import skill_reports as reports

    with (patch.object(native, "CODEX_AGENT", fixture_agent), patch.dict(os.environ, GITHUB_SHA=revision)):
        native.diagnostic_report(workspace, root, pester.NAME, mode, revision)
        require(not (root / "released-scores.json").exists(), "Pester acquired standard scores")
        retained = output / "retained"
        reports.benchmark_artifacts(workspace, root, pester.NAME, retained)
        destination = output / "public"
        reports.public_benchmark(workspace, retained, pester.NAME, mode, destination)
        members = (destination / "skills" / pester.NAME / "behavioral").glob("*/public-report.json")
        public = read_json(next(members))
        require(public["availability"]["status"] == "complete"
                and public["policy"]["producer_profile"] == native.NATIVE_PRODUCER
                and public["custom"]["profile_id"] == native.dataset_profile(pester.NAME)
                and public["custom"]["purpose"] == native.pester_capture_purpose(native.NATIVE_PRODUCER)
                and public["policy"]["judge"]["enabled"] is False
                and public["policy"]["published_id"] is None, "Pester replay changed diagnostic status")
        scored = sum(row["custom"]["outcome"] in evidence.CUSTOM_MEASURED for row in public["observations"])
        require(scored == len(public["observations"]) == 2 * len(PESTER_SOLUTIONS) * MODES[mode],
                "Pester diagnostic projection lost scored fixture trials")
    try:
        evidence.normalize_behavioral(retained, pester.NAME, workspace=workspace)
    except ValueError as error:
        require(str(error) == "Native producer or runtime identity mismatch", "Fixture identity rejected at the wrong boundary")
    else:
        raise ValueError("Fixture adapter was admitted as production Codex")
    require(all(row["teardown_complete"] for job in observed.values() for row in job),
            "Pester fixture left Compose resources")
    write_json(output / "qualification.json", {"schema_version": 1, "revision": revision, "suite": pester.NAME,
        "producer": native.NATIVE_PRODUCER, "cases": sorted(PESTER_SOLUTIONS), "observed": observed, "mode": mode,
        "dataset_profile": public["custom"]["profile_id"], "scored_attempts": scored,
        "provider_requests": 0, "history_eligible": False, "redacted_replay_verified": True,
        "fixture_agent_rejected_in_production": True, "origin": "non_forwarding_fixture"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("suite", choices=(*CASES, pester.NAME))
    parser.add_argument("revision")
    parser.add_argument("--mode", choices=MODES, default="standard")
    args = parser.parse_args()
    qualify(args.output, args.suite, args.revision, mode=args.mode)


if __name__ == "__main__":
    main()

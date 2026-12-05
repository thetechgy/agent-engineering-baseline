"""Stage Podman benchmark cases through the released evaluator projector."""

import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tomllib

from skill_reports import POLICY, benchmark_options, read_json, require

CODEX_ROOT = "/opt/reviewed/codex"
CODEX_PROFILE = Path(__file__).resolve().parents[1] / "evals/codex-execution-1730.json"
RETAINED_CODEX_PROFILE = CODEX_PROFILE.with_name("codex-execution-1710.json")
SMOKE_CASE = "1"
DIRECT_EVIDENCE_POLICY = ".github/evals/podman-direct-evidence-v1.json"
DIRECT_EVIDENCE_PRODUCER = "skillevaluator-1.4.0-podman-direct-evidence-v1"
PODMAN_DEPENDENCY_POLICY = ".github/evals/podman-direct-evidence-v2.json"
PODMAN_DEPENDENCY_PRODUCER = "skillevaluator-1.4.0-podman-direct-evidence-v2"
PODMAN_SYSTEMCTL_POLICY = ".github/evals/podman-direct-evidence-v3.json"
PODMAN_SYSTEMCTL_PRODUCER = "skillevaluator-1.4.0-podman-direct-evidence-v3"
PODMAN_SOCKET_POLICY = ".github/evals/podman-direct-evidence-v4.json"
PODMAN_SOCKET_PRODUCER = "skillevaluator-1.4.0-podman-direct-evidence-v4"
PODMAN_SOCKET_PATCH = ".github/patches/skillevaluator-v1.4.0-podman-socket-metadata.patch"
PODMAN_BUILD = ".github/evals/podman-build-v1.json"
PODMAN_BUILD_PACKAGES = ("bash", "curl", "git", "jq", "procps", "ripgrep", "systemd")
PODMAN_DIRECT_POLICIES = {
    DIRECT_EVIDENCE_PRODUCER: DIRECT_EVIDENCE_POLICY,
    PODMAN_DEPENDENCY_PRODUCER: PODMAN_DEPENDENCY_POLICY,
    PODMAN_SYSTEMCTL_PRODUCER: PODMAN_SYSTEMCTL_POLICY,
    PODMAN_SOCKET_PRODUCER: PODMAN_SOCKET_POLICY,
}
PODMAN_DIRECT_PRODUCERS = tuple(PODMAN_DIRECT_POLICIES)
PODMAN_BUILD_PRODUCERS = (PODMAN_SYSTEMCTL_PRODUCER, PODMAN_SOCKET_PRODUCER)
PODMAN_DEPENDENCY_PATCH = ".github/patches/skillevaluator-v1.4.0-podman-dependency-attribution.patch"
DIRECT_EVIDENCE_DATASET = "podman-authored-direct-evidence-v1"
DIRECT_EVIDENCE_SHA256 = "30a9d006f8a351b289b1d975393259e5e20ad92a10b1465e2b16b7b269fb19b2"
DIRECT_EVIDENCE_INSTRUCTIONS = (
    "\n## Benchmark execution evidence\n\n"
    "Run each host or repository inspection as its own direct `exec_command` tool call "
    "with explicit arguments. Inspect only paths relevant to and authorized by the task. "
    "Issue separate tool calls for separate checks, without launching them from a Python "
    "script or grouping them inside a shell wrapper. This guidance applies to inspections "
    "performed during the benchmark. Write the requested deliverables as usual.\n"
)


def direct_evidence_bytes():
    guidance = DIRECT_EVIDENCE_INSTRUCTIONS.encode("utf-8")
    require(hashlib.sha256(guidance).hexdigest() == DIRECT_EVIDENCE_SHA256,
            "Podman direct evidence instructions differ from the reviewed profile")
    return guidance


def stage_tasks(skill: Path, work: Path, *, cases: tuple[str, ...], with_skill: bool) -> tuple[Path, ...]:
    from skillevaluator.tier3.harbor.adapter import generate_harbor_tasks

    options = benchmark_options("podman")
    require((options["workspace_mode"], options["grading_mode"]) == ("isolated", "default"),
            "Unexpected Podman benchmark policy")
    generated = generate_harbor_tasks(skill, work / "generated", with_skill=with_skill,
                                      workspace_mode=options["workspace_mode"], grading_mode=options["grading_mode"],
                                      custom_dockerfile_mode="disabled")
    by_case = {str(read_json(task / "tests/entry.json")["id"]): task for task in generated}
    require(len(by_case) == len(generated) and cases and len(set(cases)) == len(cases)
            and set(cases) <= by_case.keys(), "Unexpected staged Podman case population")
    staged = work / "tasks"
    staged.mkdir()
    tasks = []
    for case in cases:
        selected = by_case[case]
        task = selected.rename(staged / selected.name)
        configure_agent(task, case=case, with_skill=with_skill)
        tasks.append(task)
    return tuple(tasks)


def task_build(workspace, owner):
    policy = read_json(workspace / PODMAN_DIRECT_POLICIES[owner])
    raw = (workspace / PODMAN_BUILD).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    require(policy.get("build_profile") == PODMAN_BUILD and policy.get("build_sha256") == digest,
            "Podman task build profile differs from its producer")
    build = json.loads(raw)
    require(set(build) == {"base_image", "apt_snapshot", "apt_packages"}
            and re.fullmatch(r"python:3\.12-slim-trixie@sha256:[0-9a-f]{64}", build["base_image"])
            and re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", build["apt_snapshot"])
            and set(build["apt_packages"]) == set(PODMAN_BUILD_PACKAGES)
            and all(re.fullmatch(r"[0-9A-Za-z.+:~_-]+", version) for version in build["apt_packages"].values()),
            "Invalid Podman task build profile")
    return build, digest


def configure_image(task, build):
    """Replace the released generic apt layer and keep its generated runtime layers."""
    path = task / "environment/Dockerfile"
    source = path.read_text()
    original = (
        "FROM python:3.12-slim\n\n"
        "RUN apt-get -o Acquire::Retries=3 update && \\\n"
        "    apt-get -o Acquire::Retries=3 install -y --no-install-recommends \\\n"
        "    bash curl git jq procps ripgrep \\\n"
        "    && rm -rf /var/lib/apt/lists/*\n"
    )
    require(source.startswith(original), "Unexpected released Podman task image")
    sources = [
        f"deb [check-valid-until=no signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] "
        f"https://snapshot.debian.org/archive/{archive}/{build['apt_snapshot']}/ {suite} main"
        for archive, suite in (("debian", "trixie"), ("debian-security", "trixie-security"))
    ]
    apt = "-o Acquire::Retries=3 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30"
    packages = shlex.join(f"{package}={build['apt_packages'][package]}" for package in PODMAN_BUILD_PACKAGES)
    version = shlex.quote(build["apt_packages"]["systemd"])
    layer = (
        f"FROM {build['base_image']}\n\n"
        "RUN rm -f /etc/apt/sources.list.d/* && rm -rf /var/lib/apt/lists/* && "
        f"printf '%s\\n' {shlex.join(sources)} > /etc/apt/sources.list && "
        f"apt-get update --error-on=any {apt} && "
        f"apt-get install -y --no-install-recommends {apt} {packages} && "
        f"test \"$(dpkg-query -W -f='${{Version}}' systemd)\" = {version} && "
        "dpkg-query -S /usr/bin/systemctl | grep -Fx 'systemd: /usr/bin/systemctl' && "
        "rm -rf /var/lib/apt/lists/*\n"
    )
    path.write_text(layer + source.removeprefix(original))


def configure_agent(task: Path, *, case: str, with_skill: bool, direct_evidence: bool = False):
    descriptor = task / "task.toml"
    source = descriptor.read_text()
    config = tomllib.loads(source)
    require(config["metadata"]["entry_id"] == case and config["metadata"]["has_skill"] is with_skill,
            "Staged Podman task does not match the requested arm")
    require(config["environment"]["network_mode"] == "public" and "user" not in config["agent"]
            and source.count("[agent]") == 1, "Unexpected released Podman task descriptor")
    if direct_evidence:
        instruction = task / "instruction.md"
        require(instruction.is_file() and not instruction.is_symlink(), "Unsafe Podman benchmark instruction")
        existing = instruction.read_bytes()
        guidance = direct_evidence_bytes()
        require(existing.endswith(b"\n") and guidance not in existing, "Unexpected Podman benchmark instruction")
        instruction.write_bytes(existing + guidance)
    descriptor.write_text(source.replace("[agent]", '[agent]\nuser = "agent"'))
    with (task / "environment/Dockerfile").open("a") as build:
        build.write("\nRUN useradd --create-home --uid 1000 agent "
                    "&& chown agent:agent /workspace/output "
                    "&& chgrp -R agent /workspace/skills && chmod -R g+rX,go-w /workspace/skills\n")


def stage_task(skill: Path, work: Path, *, case: str, with_skill: bool) -> Path:
    task, = stage_tasks(skill, work, cases=(case,), with_skill=with_skill)
    return task

def codex_members(profile):
    require(profile["cli"] in (POLICY["codex"], "0.172.0", "0.173.0"), "Unexpected benchmark Codex pin")
    return {"bin/codex": profile["cli_executable_sha256"], **profile["helper_sha256"]}


def stage_codex(image: Path, source: Path, profile: dict):
    """Install the reviewed native release before opening runtime networking."""
    from qualify_codex_1691 import check_digest

    members = codex_members(profile)
    for name, expected in members.items():
        binary = source / name
        check_digest(binary, expected)
        destination = image / "reviewed/codex" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(binary, destination)
    (image / "reviewed/codex/SHA256SUMS").write_text(
        "".join(f"{expected}  {name}\n" for name, expected in sorted(members.items())))
    with (image / "Dockerfile").open("a") as build:
        build.write(f"\nCOPY --chown=0:0 reviewed/codex {CODEX_ROOT}\n"
                    f"RUN cd {CODEX_ROOT} && sha256sum --check --strict SHA256SUMS "
                    f"&& chmod -R a+rX,go-w {CODEX_ROOT} "
                    f"&& ln -s {CODEX_ROOT}/bin/codex /usr/local/bin/codex\n"
                    f"ENV PATH={CODEX_ROOT}/codex-path:$PATH\n")


def configure_openai_task(task: Path, assets: Path, profile: dict):
    """Bind the published API endpoint and the verified, preinstalled CLI."""
    from harbor.models.task.task import Task

    descriptor = task / "task.toml"
    source = descriptor.read_text()
    marker = 'network_mode = "public"'
    require(source.count(marker) == 1, "Unexpected staged network policy")
    descriptor.write_text(source.replace(marker, 'network_mode = "allowlist"\nallowed_hosts = ["api.openai.com"]'))
    stage_codex(task / "environment", assets, profile)
    native = Task(task)
    network = native.config.environment.resolve_baseline()
    require(network.network_mode.value == "allowlist" and network.allowed_hosts == ["api.openai.com"]
            and native.config.agent.user == "agent", "Unexpected released Podman network or agent policy")
    return native


def compose_teardown_complete(project: str) -> bool:
    require(re.fullmatch(r'[a-z0-9][a-z0-9_-]+', project), 'Invalid native Compose project identity')
    selector = 'label=com.docker.compose.project=' + project
    return all(not subprocess.check_output(
        ['docker', member, 'ls', '--quiet', *extra, '--filter', selector], text=True, timeout=10).strip()
        for member, extra in (('container', ['--all']), ('network', [])))



def scope(workspace: Path, revision: str, *, released=False):
    from evaluator_profiles import CURRENT_RELEASE
    from skill_orchestration import candidate_podman_fingerprint

    profile = CODEX_PROFILE if released else RETAINED_CODEX_PROFILE
    return {
        "revision": revision,
        "fingerprint": candidate_podman_fingerprint(workspace, revision, released=released),
        "skill": "podman",
        "case": SMOKE_CASE,
        "arms": ["with_skill", "without_skill"],
        "planned_trials": 2,
        "attempts_per_arm": 1,
        "agent": {"cli": read_json(profile)["cli"], "model": POLICY["model"], "reasoning_effort": "high",
                  "tool_surface": CURRENT_RELEASE["codex_tool_surface"]},
        "verifier": {"model": POLICY["model"], "reasoning_effort": None},
        "history_eligible": False,
    }

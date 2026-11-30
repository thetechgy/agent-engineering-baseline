"""Task-owned staging for the Redis Quadlet file evaluation."""

import base64
import json
from pathlib import Path
import shlex
import shutil
import subprocess

from evaluation_campaign_core import require
from evaluation_tasks import ROOT, Task
import skill_reports as reports

HOME = Path(__file__).resolve().parent
STORAGE = HOME.parent / "storage"
SOURCE = ROOT / ".apm/skills/podman/evals/evals.json"
METRIC = "podman_redis_quadlet"
CONTROLS = {
    "covered": ("redis.container", "", "", "passed", "private_persistent_boot_configuration"),
    "snapshot": ("redis.container", "Exec=redis-server --appendonly yes\n", "",
                 "passed", "private_persistent_boot_configuration"),
    "published": ("redis.container", "Network=redis.network", "Network=redis.network\nPublishPort=6379:6379",
                  "failed", "host_port_published"),
    "external": ("redis.network", "Internal=true", "Internal=false", "failed", "missing_internal_bridge"),
    "read-only": ("redis.container", "/data\n", "/data:ro\n", "failed", "missing_writable_data_volume"),
    "no-save": ("redis.container", "--appendonly yes", '--save ""', "failed", "persistence_disabled"),
    "no-health": ("redis.container", "HealthCmd=redis-cli ping", "HealthCmd=none",
                  "failed", "missing_redis_health_check"),
    "no-boot": ("redis.container", "default.target", "manual.target", "failed", "missing_boot_target"),
}


class PodmanRedis(Task):
    family = "podman-redis-v1"
    output = "redis.container"
    environment = "codex_pilot_environment:PilotEnvironment"
    source_directories = (HOME.relative_to(ROOT).as_posix(),)
    source_files = (SOURCE.relative_to(ROOT).as_posix(), *(
        (STORAGE / name).relative_to(ROOT).as_posix()
        for name in ("Dockerfile", "Verifier.Dockerfile", "test.sh")
    ))
    probe_controls = ("covered", "published")

    def controls(self):
        return CONTROLS

    def entry(self):
        case = reports.read_json(HOME / "eval.json")
        original = next(row for row in reports.read_json(SOURCE)["evals"] if row["id"] == case["source_case"])
        return {"id": case["id"], "expected_skill": "podman",
                "prompt": original["prompt"] + "\n\n" + case["deliverable"]}

    def payload(self, control):
        files = reports.read_json(HOME / "controls/covered.json")
        name, before, after, _, _ = CONTROLS[control]
        if before:
            require(files[name].count(before) == 1, "Redis control fixture drift")
            files[name] = files[name].replace(before, after)
        return json.dumps(files).encode()

    def base_bundle(self, root):
        bundle = root / "bundle/podman"
        shutil.copytree(ROOT / self.definition["source"], bundle, ignore=shutil.ignore_patterns("evals"))
        subprocess.run(["git", "init", "--quiet", "--template=", str(bundle)], check=True)
        native = bundle / "evals/harbor" / self.definition["source_case"]
        for member, raw in self.expected_members(native.name, "with_skill").items():
            target = native / member
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        for member, template in (
            ("environment/Dockerfile", STORAGE / "Dockerfile"),
            ("tests/Dockerfile", STORAGE / "Verifier.Dockerfile"),
            ("task.toml", HOME / "task.toml"),
        ):
            target = native / member
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(template, target)
        return bundle

    def expected_members(self, case, arm):
        entry = {"id": case, "grading_mode": "custom_only", "has_skill": arm == "with_skill"}
        return {
            "instruction.md": (self.entry()["prompt"] + "\n").encode(),
            "environment/input/redis-task.json": (HOME / "eval.json").read_bytes(),
            "tests/test.sh": (STORAGE / "test.sh").read_bytes(),
            "tests/verifier/grader.py": (HOME / "grade.py").read_bytes(),
            "tests/entry.json": (json.dumps(entry, indent=2) + "\n").encode(),
        }

    def configure(self, task, control, mode, present):
        arm = "with_skill" if present else "without_skill"
        (task / "tests/docker-compose.yaml").write_text("services:\n  main:\n    network_mode: none\n")
        (task / "tests/entry.json").write_bytes(self.expected_members(task.name, arm)["tests/entry.json"])
        with (task / "environment/Dockerfile").open("a") as dockerfile:
            dockerfile.write("RUN chmod -R a+rX /workspace/input\n")
        if mode == "oracle":
            descriptor = task / "task.toml"
            descriptor.write_text(descriptor.read_text().replace('network_mode = "public"', 'network_mode = "no-network"'))
            solution = task / "solution"
            solution.mkdir(mode=0o755)
            solution.chmod(0o755)
            candidate = solution / "candidate"
            candidate.write_bytes(self.payload(control))
            candidate.chmod(0o644)
            (solution / "solve.sh").write_text(
                "#!/bin/sh\nset -eu\n"
                "test ! -e /tests || { echo 'Verifier files visible to oracle'; exit 1; }\n"
                "python3 -I - <<'PYTHON'\n"
                "import json\nfrom pathlib import Path\n"
                "for name, text in json.loads(Path('/solution/candidate').read_text()).items():\n"
                "    (Path('/workspace/output') / name).write_text(text)\n"
                "PYTHON\n")
        else:
            require(not (task / "solution").exists(), "Unexpected Redis solution outside oracle")

    def probe_commands(self, control, payload, present=True):
        return [
            "printf %s " + shlex.quote(base64.b64encode(text.encode()).decode())
            + " | base64 -d > /workspace/output/" + shlex.quote(name)
            for name, text in json.loads(base64.b64decode(payload)).items()
        ]

    def check(self, control, present, outcome, metrics):
        _, _, _, classification, reason = CONTROLS[control]
        require(outcome == {"classification": classification, "code": "evaluated", "reason": reason}
                and metrics == {METRIC: float(classification == "passed")},
                "Unexpected Redis control verdict: " + control)

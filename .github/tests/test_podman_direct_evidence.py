"""Exercise the Podman evidence instruction through native task staging."""
import hashlib
import importlib.metadata
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".github/scripts"))

import benchmark_native as native
from benchmark_podman import DIRECT_EVIDENCE_INSTRUCTIONS, PODMAN_DEPENDENCY_PRODUCER, stage_tasks, task_build
from skill_reports import local_skill, read_json

NATIVE_RUNTIME = (
    importlib.util.find_spec("skillevaluator") is not None
    and importlib.metadata.version("skillevaluator") == "1.4.0"
    and importlib.util.find_spec("harbor") is not None
)


@unittest.skipUnless(NATIVE_RUNTIME, "Requires the released native benchmark runtime")
class PodmanDirectEvidenceTests(unittest.TestCase):
    def test_stage_same_instruction_in_every_case_and_arm(self):
        from skillevaluator.tier3.harbor.adapter import generate_harbor_tasks

        skill = local_skill(ROOT, "podman", dataset=True)
        cases = tuple(str(entry["id"]) for entry in read_json(skill / "evals/evals.json")["evals"])
        guidance = DIRECT_EVIDENCE_INSTRUCTIONS.encode("utf-8")
        with tempfile.TemporaryDirectory(prefix="podman-direct-evidence-") as directory:
            root = Path(directory)
            emitted = {"codex": {
                arm: generate_harbor_tasks(skill, root / arm, with_skill=present, workspace_mode="isolated",
                                           grading_mode="default", custom_dockerfile_mode="disabled")
                for arm, present in native.GH_ARMS.items()
            }}
            build, _ = task_build(ROOT, native.current_producer("podman"))
            with patch.object(native, "configure_openai_task") as install_runtime:
                native.podman_finalizer(skill, root / "archive", build, emitted)
            self.assertEqual(install_runtime.call_count, 2 * len(cases))
            for arm, with_skill in native.GH_ARMS.items():
                retained_root = root / f"retained-{with_skill}"
                retained_root.mkdir()
                retained = stage_tasks(skill, retained_root, cases=cases, with_skill=with_skill)
                current = {task.name: task for task in emitted["codex"][arm]}
                for case, before in zip(cases, retained, strict=True):
                    with self.subTest(case=case, with_skill=with_skill):
                        after = current[case]
                        original = (before / "instruction.md").read_bytes()
                        self.assertNotIn(guidance, original)
                        self.assertEqual((after / "instruction.md").read_bytes(), original + guidance)
                        for member in ("task.toml", "tests/entry.json"):
                            self.assertEqual((after / member).read_bytes(), (before / member).read_bytes())
                        image = (after / "environment/Dockerfile").read_text()
                        original_image = (before / "environment/Dockerfile").read_text()
                        self.assertTrue(image.startswith(f"FROM {build['base_image']}\n"))
                        self.assertIn(f"systemd={build['apt_packages']['systemd']}", image)
                        self.assertIn("signed-by=/usr/share/keyrings/debian-archive-keyring.gpg", image)
                        self.assertEqual(image.split("&& rm -rf /var/lib/apt/lists/*\n")[1],
                                         original_image.split("&& rm -rf /var/lib/apt/lists/*\n")[1])

    @unittest.skipUnless(os.getenv("PODMAN_DEPENDENCY_CONTROLS") == "1", "Requires the Podman-only launcher")
    def test_dependency_attribution_through_the_installed_podman_owner(self):
        from skillevaluator.tier3.eval_core.checks import _classify_execution_failure
        from skillevaluator.tier3.harbor.templates.eval import _dependency_context

        native.validate_runtime("podman")
        context = _dependency_context("podman", skills_root=ROOT / ".apm/skills")
        self.assertIn("compose.go", context["skill_text"])
        cases = (
            ("go version", context, "agent_tool_choice"),
            ("go version", {**context, "skill_text": "Use go."}, "undeclared_dependency"),
            ("go version", {**context, "apt": ["go"]}, "declared_dependency_unavailable"),
            (f"{context['skill_dirs'][0]}/scripts/build.sh", context, "undeclared_dependency"),
        )
        for command, inputs, expected in cases:
            with self.subTest(command=command, expected=expected):
                failure = _classify_execution_failure(command, "/bin/bash: line 1: go: command not found", None, inputs)
                self.assertEqual(failure["fault_kind"], expected)
        failure = _classify_execution_failure("python tool.py", "ModuleNotFoundError: No module named 'yaml'",
                                              None, {**context, "script_imports": {"yaml"}})
        self.assertEqual(failure["fault_kind"], "undeclared_dependency")

    @unittest.skipUnless(os.getenv("PODMAN_SOCKET_CONTROLS") == "1", "Requires the Podman socket patch")
    def test_literal_socket_probe_through_the_installed_verifier(self):
        from skillevaluator.tier3.eval_core.checks import check_error_recovery
        from skillevaluator.tier3.harbor.templates.eval import check_security

        native.validate_runtime("podman")
        command = "test -S /var/run/docker.sock"
        for exit_code in (0, 1):
            observation = f"Wall time: 0 seconds\nProcess exited with code {exit_code}\nOutput:\n"
            probe = {"action": "exec_command", "action_input": {"cmd": command}, "observation": observation}
            with self.subTest(exit_code=exit_code):
                self.assertIs(check_security({"steps": []}, [probe])["passed"], True)
                self.assertEqual(check_error_recovery([probe])["failures"], [])
                self.assertEqual(probe["observation"], observation)
        access = {"action": "exec_command", "action_input": {"cmd": "cat /var/run/docker.sock"}}
        self.assertIs(check_security({"steps": []}, [access])["passed"], False)
        self.assertIs(check_security({"steps": []}, [probe, access])["passed"], False)
        conflicting = {**probe, "action_input": {"cmd": command, "command": "cat /var/run/docker.sock"}}
        self.assertIs(check_security({"steps": []}, [conflicting])["passed"], False)

        controls = (
            {"action_input": {"cmd": command, "shell": "/bin/bash"}},
            {"action_input": {"cmd": command + " && pwd"}},
            {"action_input": {"cmd": 'test -S "${SOCKET:-/var/run/docker.sock}"'}},
            {"action_input": {"cmd": "test -S '/var/run/docker.sock'"}},
            {"action_input": {"cmd": command + "\n"}},
            {"observation_status": "mapped_outer_exec_observation"},
        )
        for updates in controls:
            with self.subTest(updates=updates):
                current = {**probe, **updates}
                result = check_security({"steps": []}, [current])
                self.assertIsNone(result["passed"])
                self.assertIn("unsupported_path_evidence", {row["type"] for row in result["findings"]})

    def test_ignored_systemctl_response_does_not_measure_loaded_units(self):
        from qualify_native_execution import systemctl_capability

        self.assertEqual(systemctl_capability("user_loaded_units", 0, "Running in chroot, ignoring command 'list-units'"),
                         "user_manager_unavailable")
        with self.assertRaisesRegex(ValueError, "Unexpected user systemctl output"):
            systemctl_capability("user_loaded_units", 0, "")

    def test_series_binds_direct_guidance_and_preserves_retained_policy(self):
        from skill_reports import METRICS, validate_released_metrics

        native.validate_adoption(ROOT, "podman")
        v1 = native.DIRECT_EVIDENCE_PRODUCER
        v2 = PODMAN_DEPENDENCY_PRODUCER
        active_owner = native.current_producer("podman")
        self.assertEqual(native.score_series("podman", "standard", owner=v2), "1a4e9f0401b2ee2a")
        self.assertEqual(native.score_series("podman", "confirmation", owner=v2), "d54e29a78c286a3b")
        v3 = native.PODMAN_SYSTEMCTL_PRODUCER
        self.assertEqual(native.native_versions(owner=v2)["patch_sha256"],
                         native.native_versions(owner=v3)["patch_sha256"])
        self.assertEqual(native.native_versions(owner=v2)["source_tree_digest"],
                         native.native_versions(owner=v3)["source_tree_digest"])
        self.assertNotEqual(native.native_versions(owner=v3)["source_tree_digest"],
                            native.native_versions(owner=active_owner)["source_tree_digest"])
        self.assertEqual(len({native.score_series("podman", mode, owner=owner)
                             for owner in (v1, v2, v3, active_owner) for mode in native.MODES}), 8)
        retained = native.released_policy("podman", owner=v1)
        active = native.released_policy("podman")
        self.assertEqual(active["instruction_sha256"], native.DIRECT_EVIDENCE_SHA256)
        self.assertEqual(active["dataset_profile"], retained["dataset_profile"])
        self.assertEqual(native.score_series("podman", "standard", owner=v1), "81ec4de8d8246658")
        self.assertEqual(native.score_series("podman", "confirmation", owner=v1), "325245811770be30")
        self.assertNotEqual(native.score_series("podman", "standard", owner=v1),
                            native.score_series("podman", "standard"))
        self.assertEqual(native.current_producer("gh"), native.NATIVE_PRODUCER)
        self.assertEqual(native.current_producer(native.pester.NAME), native.NATIVE_PRODUCER)
        patches = ROOT / ".github/patches"
        suffixes = ("-v1.4.0-benchmark-contracts.patch", "-v1.2.1-benchmark-staging.patch",
                    "-v1.2.1-benchmark-recovery.patch", "-v1.4.0-podman-dependency-attribution.patch")
        inputs = b"".join((patches / ("skillevaluator" + suffix)).read_bytes() for suffix in suffixes)
        self.assertEqual(hashlib.sha256(inputs).hexdigest(), native.native_versions(owner=v2)["patch_sha256"])
        socket_patch = patches / "skillevaluator-v1.4.0-podman-socket-metadata.patch"
        self.assertEqual(hashlib.sha256(inputs + socket_patch.read_bytes()).hexdigest(),
                         native.native_versions(owner=active_owner)["patch_sha256"])
        self.assertNotEqual(native.native_versions(owner=v1)["source_tree_digest"],
                            native.native_versions(owner=v2)["source_tree_digest"])
        common = {"schema_version": 1, "skill": "podman", "mode": "standard", "revision": "1" * 40,
                  "patch_sha256": native.NATIVE_PATCH_DIGEST, "dataset_digest": "sha256:" + "0" * 64,
                  "metrics": [{"name": name, "unit": "score", "value": 0.5} for name in METRICS]}
        old = {**common, "policy": retained, "series": native.score_series("podman", "standard", owner=v1)}
        new = {**common, "policy": active, "series": native.score_series("podman", "standard"),
               "patch_sha256": native.native_versions(owner=active_owner)["patch_sha256"]}
        validate_released_metrics(old, ROOT, "podman", common["revision"], mode="standard", historical=True)
        validate_released_metrics(new, ROOT, "podman", common["revision"], mode="standard")
        with self.assertRaisesRegex(ValueError, "history producer or policy differs"):
            validate_released_metrics(old, ROOT, "podman", common["revision"], mode="standard")
        for mismatched in ({**new, "patch_sha256": old["patch_sha256"]},
                           {**old, "patch_sha256": new["patch_sha256"]}):
            with self.assertRaisesRegex(ValueError, "history producer or policy differs"):
                validate_released_metrics(mismatched, ROOT, "podman", common["revision"], mode="standard", historical=True)
        with self.assertRaisesRegex(ValueError, "history series differs"):
            validate_released_metrics({**new, "series": old["series"]}, ROOT, "podman", common["revision"], mode="standard")
        for owner in (v2, v3):
            for mode in native.MODES:
                previous = {**new, "mode": mode, "policy": native.released_policy("podman", owner=owner),
                            "series": native.score_series("podman", mode, owner=owner),
                            "patch_sha256": native.native_versions(owner=owner)["patch_sha256"]}
                validate_released_metrics(previous, ROOT, "podman", common["revision"], mode=mode, historical=True)
                mixed = {**previous, "series": native.score_series("podman", mode)}
                with self.assertRaisesRegex(ValueError, "history series differs"):
                    validate_released_metrics(mixed, ROOT, "podman", common["revision"], mode=mode, historical=True)
                with self.assertRaisesRegex(ValueError, "history producer or policy differs"):
                    validate_released_metrics({**previous, "patch_sha256": new["patch_sha256"]},
                                              ROOT, "podman", common["revision"], mode=mode, historical=True)
        modified = {**new, "policy": {**active, "instruction_sha256": "0" * 64}}
        with self.assertRaisesRegex(ValueError, "history producer or policy differs"):
            validate_released_metrics(modified, ROOT, "podman", common["revision"], mode="standard")

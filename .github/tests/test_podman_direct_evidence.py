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
from benchmark_podman import DIRECT_EVIDENCE_INSTRUCTIONS, stage_tasks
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
            with patch.object(native, "configure_openai_task") as install_runtime:
                native.podman_finalizer(skill, root / "archive", emitted)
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
                        for member in ("task.toml", "environment/Dockerfile", "tests/entry.json"):
                            self.assertEqual((after / member).read_bytes(), (before / member).read_bytes())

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

    def test_series_binds_direct_guidance_and_preserves_retained_policy(self):
        from skill_reports import METRICS, validate_released_metrics

        native.validate_adoption(ROOT, "podman")
        v1 = native.DIRECT_EVIDENCE_PRODUCER
        v2 = native.current_producer("podman")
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
        self.assertNotEqual(native.native_versions(owner=v1)["source_tree_digest"],
                            native.native_versions(owner=v2)["source_tree_digest"])
        common = {"schema_version": 1, "skill": "podman", "mode": "standard", "revision": "1" * 40,
                  "patch_sha256": native.NATIVE_PATCH_DIGEST, "dataset_digest": "sha256:" + "0" * 64,
                  "metrics": [{"name": name, "unit": "score", "value": 0.5} for name in METRICS]}
        old = {**common, "policy": retained, "series": native.score_series("podman", "standard", owner=v1)}
        new = {**common, "policy": active, "series": native.score_series("podman", "standard"),
               "patch_sha256": native.native_versions(owner=v2)["patch_sha256"]}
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
        modified = {**new, "policy": {**active, "instruction_sha256": "0" * 64}}
        with self.assertRaisesRegex(ValueError, "history producer or policy differs"):
            validate_released_metrics(modified, ROOT, "podman", common["revision"], mode="standard")

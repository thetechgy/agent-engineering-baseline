"""Exercise the Podman evidence instruction through native task staging."""
import importlib.metadata
import importlib.util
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

    def test_series_binds_direct_guidance_and_preserves_retained_policy(self):
        from skill_reports import METRICS, validate_released_metrics

        native.validate_adoption(ROOT, "podman")
        retained = native.released_policy("podman", owner=native.NATIVE_PRODUCER)
        active = native.released_policy("podman")
        self.assertNotIn("instruction_sha256", retained)
        self.assertEqual(active["instruction_sha256"], native.DIRECT_EVIDENCE_SHA256)
        self.assertNotEqual(active["dataset_profile"], retained["dataset_profile"])
        self.assertNotEqual(native.score_series("podman", "standard", owner=native.NATIVE_PRODUCER),
                            native.score_series("podman", "standard"))
        common = {"schema_version": 1, "skill": "podman", "mode": "standard", "revision": "1" * 40,
                  "patch_sha256": native.NATIVE_PATCH_DIGEST, "dataset_digest": "sha256:" + "0" * 64,
                  "metrics": [{"name": name, "unit": "score", "value": 0.5} for name in METRICS]}
        old = {**common, "policy": retained,
               "series": native.score_series("podman", "standard", owner=native.NATIVE_PRODUCER)}
        new = {**common, "policy": active, "series": native.score_series("podman", "standard")}
        validate_released_metrics(old, ROOT, "podman", common["revision"], mode="standard", historical=True)
        validate_released_metrics(new, ROOT, "podman", common["revision"], mode="standard")
        with self.assertRaisesRegex(ValueError, "history producer or policy differs"):
            validate_released_metrics(old, ROOT, "podman", common["revision"], mode="standard")
        modified = {**new, "policy": {**active, "instruction_sha256": "0" * 64}}
        with self.assertRaisesRegex(ValueError, "history producer or policy differs"):
            validate_released_metrics(modified, ROOT, "podman", common["revision"], mode="standard")

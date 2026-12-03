"""Exercise the Podman evidence instruction through native task staging."""
import importlib.metadata
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".github/scripts"))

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
        skill = local_skill(ROOT, "podman", dataset=True)
        cases = tuple(str(entry["id"]) for entry in read_json(skill / "evals/evals.json")["evals"])
        guidance = DIRECT_EVIDENCE_INSTRUCTIONS.encode("utf-8")
        with tempfile.TemporaryDirectory(prefix="podman-direct-evidence-") as directory:
            root = Path(directory)
            for with_skill in (True, False):
                retained_root = root / f"retained-{with_skill}"
                current_root = root / f"current-{with_skill}"
                retained_root.mkdir()
                current_root.mkdir()
                retained = stage_tasks(skill, retained_root, cases=cases, with_skill=with_skill)
                current = stage_tasks(
                    skill, current_root, cases=cases, with_skill=with_skill, direct_evidence=True,
                )
                for case, before, after in zip(cases, retained, current, strict=True):
                    with self.subTest(case=case, with_skill=with_skill):
                        original = (before / "instruction.md").read_bytes()
                        self.assertNotIn(guidance, original)
                        self.assertEqual((after / "instruction.md").read_bytes(), original + guidance)
                        for member in ("task.toml", "environment/Dockerfile", "tests/entry.json"):
                            self.assertEqual((after / member).read_bytes(), (before / member).read_bytes())

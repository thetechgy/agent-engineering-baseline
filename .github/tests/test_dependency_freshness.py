"""Offline production-path contracts; upstream releases never drive expectations."""

import base64
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("dependency_freshness", ROOT / ".github/scripts/dependency_freshness.py")
fresh = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fresh)
REVISION = "a" * 40


def advisory(id="GHSA-abcd-1234-5678", package="uv", severity="high", affected="< 99.0.0", fixed="99.0.0"):
    return {"ghsa_id": id, "severity": severity, "summary": "Controlled security fixture", "withdrawn_at": None,
            "vulnerabilities": [{"package": {"ecosystem": "pip", "name": package},
                                 "vulnerable_version_range": affected, "first_patched_version": fixed}]}


def pypi_metadata(version):
    files = [{"filename": f"semgrep-{version}-py3-none-any.whl", "yanked": False,
              "digests": {"sha256": "a" * 64}}]
    return {"info": {"name": "semgrep", "version": version}, "releases": {version: files}, "urls": files}


class FixtureAPI(fresh.GitHub):
    """Fixed transport fixtures; the real collectors, pagination and publisher run."""

    def __init__(self, root=ROOT):
        super().__init__()
        definitions, rows, _ = fresh.inventory(root)
        self.definitions = {item["id"]: item for item in definitions}
        self.rows = {row["id"]: row for row in rows}
        self.by_repo = {item["repo"]: item for item in definitions}
        self.latest = {}
        self.notes = {}
        self.publisher = {}
        self.reviewed = {}
        self.affected = {}
        self.failures = {}
        self.calls = []
        self.issues = []
        self.comments = []
        self.mutations = []
        self.lose_response = None
        self.main_revision = REVISION
        self.tree_changed = False
        self.pypi = pypi_metadata(self.rows["semgrep"]["pin"]["version"])

    def semgrep_metadata(self):
        self.requests += 1
        self.calls.append(("GET", fresh.SEMGREP_PYPI, True))
        if fresh.SEMGREP_PYPI in self.failures:
            raise fresh.DiscoveryError(self.failures[fresh.SEMGREP_PYPI])
        return copy.deepcopy(self.pypi)

    def request(self, path, *, public=False, method="GET", data=None):
        self.requests += 1
        self.calls.append((method, path, public))
        for prefix, failure in self.failures.items():
            if path.startswith(prefix):
                raise fresh.DiscoveryError(failure)
        location = urlsplit(path)
        arguments = parse_qs(location.query)
        parts = location.path.split("/")
        if method != "GET":
            self.mutations.append((method, path, copy.deepcopy(data)))
            if path == f"repos/{fresh.REPOSITORY}/issues":
                issue = dict(number=84, state="open", user={"login": fresh.BOT}, **data)
                self.issues.append(issue)
                result = copy.deepcopy(issue)
            elif path.endswith("/comments"):
                self.comments.append({"user": {"login": fresh.BOT}, **data})
                result = {"id": len(self.comments)}
            else:
                self.issues[0].update(data)
                result = copy.deepcopy(self.issues[0])
            if self.lose_response == method + ":" + path.rsplit("/", 1)[-1]:
                self.lose_response = None
                raise fresh.DiscoveryError("timeout")
            return result
        if path == f"repos/{fresh.REPOSITORY}":
            return {"default_branch": "main"}
        if path == f"repos/{fresh.REPOSITORY}/branches/main":
            return {"commit": {"sha": self.main_revision}}
        if location.path == f"repos/{fresh.REPOSITORY}/issues":
            return copy.deepcopy(self.issues)
        if location.path.endswith("/comments"):
            return copy.deepcopy(self.comments)
        if location.path == "advisories":
            identity = arguments["affects"][0]
            return copy.deepcopy(self.affected.get(identity, []) if "@" in identity else self.reviewed.get(identity, []))
        repo = "/".join(parts[1:3])
        item = self.by_repo.get(repo)
        if location.path.endswith("/security-advisories"):
            return copy.deepcopy(self.publisher.get(repo, []))
        if item and location.path.endswith("/releases/latest"):
            pin = self.rows[item["id"]]["pin"]
            version = self.latest.get(item["id"], pin["version"])
            return {"tag_name": item.get("tag_prefix", "v") + version, "draft": False, "prerelease": False,
                    "body": self.notes.get(item["id"], "Controlled ordinary release")}
        if item and "commits" in parts:
            pin = self.rows[item["id"]]["pin"]
            pinned_tag = item.get("tag_prefix", "v") + (pin["version"] or "")
            return {"sha": "b" * 40 if self.tree_changed and parts[-1] != pinned_tag else pin["revision"]}
        if location.path.endswith("/contents/uv.lock"):
            content = "\n".join('[[package]]\nname = "' + name + '"\nversion = "' + self.rows[name]["pin"]["version"] + '"'
                                for name in ("harbor", "openai", "pydantic"))
            return {"encoding": "base64", "content": base64.b64encode(content.encode()).decode()}
        if item and "contents" in parts:
            skill_path = "/".join(parts[4:])
            item = next(entry for entry in self.definitions.values()
                        if entry["repo"] == repo and entry.get("path") == skill_path)
            ref = arguments["ref"][0]
            changed = self.tree_changed and ref != self.rows[item["id"]]["pin"]["revision"]
            return [{"path": item["path"] + "/SKILL.md", "type": "file", "sha": ("b" if changed else "a") * 40}]
        raise AssertionError("Unexpected fixture request: " + path)


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        # Exercise the manual collector's existing transport/advisory contracts
        # independently of production delegation, which has its own tests below.
        ownership = patch.object(fresh, "dependabot_python", return_value=False)
        ownership.start()
        self.addCleanup(ownership.stop)

    def collect(self, api=None, root=ROOT):
        return fresh.collect(root, api or FixtureAPI(root), REVISION)

    def find(self, report, id):
        return next(row for row in report["dependencies"] if row["id"] == id)

    def publish(self, report, api):
        with patch.dict(os.environ, {"GITHUB_REF": "refs/heads/main", "GITHUB_EVENT_NAME": "schedule"}):
            return fresh.publish(report, ROOT, api, REVISION)

    def scratch(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        for name in (fresh.CONFIG, "apm.yml", "apm.lock.yaml", ".apm-version", ".github/dependabot.yml",
                     "scripts/Invoke-Validation.ps1", ".github/evals/evaluator-candidate.json", ".github/evals/evaluator-0.9.json", ".github/evals/codex-pilot-sol62.json", ".github/evals/codex-execution-090-sol62.json",
                     ".github/evals/codex-execution-1710.json", ".github/evals/evaluator-1.4.0-benchmark-launcher-v1.json",
                     ".github/evals/benchmark-native-140-v1.json",
                     ".github/evals/campaigns/case-observation-1710.json",
                     ".github/evals/campaigns/codex-1710-observation.json",
                     ".github/evals/codex-execution-1730.json",
                     ".github/evals/campaigns/case-observation-1730.json",
                     ".github/evals/campaigns/codex-1730-observation.json"):
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        for directory in (".github/workflows", ".github/requirements", ".github/patches", ".github/scripts", ".github/locks"):
            shutil.copytree(ROOT / directory, root / directory, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        return root

    def test_actual_inventory_resolves_authoritative_pins_without_installing_or_importing_consumers(self):
        with patch.object(fresh.subprocess, "run", side_effect=AssertionError("execution forbidden")):
            _, rows, mechanisms = fresh.inventory(ROOT)
        self.assertFalse([r for r in rows if r["errors"]])
        self.assertEqual(mechanisms["dependabot_routine_ecosystems"], ["github-actions", "pip"])
        self.assertIn("not proof", mechanisms["dependabot_python_security_updates"])
        self.assertEqual(self.find({"dependencies": rows}, "ci-powershell")["pin"]["version"], "7.7.0")
        self.assertIn("reviewed CI PowerShell pin", mechanisms["hosted_tools"])
        self.assertEqual(self.find({"dependencies": rows}, "harbor")["pin"]["version"], "0.27.0")
        self.assertEqual(self.find({"dependencies": rows}, "codex")["pin"]["version"], "0.173.0")
        for id in ("harbor", "openai", "pydantic"):
            row = next(r for r in rows if r["id"] == id)
            self.assertEqual(row["policy"]["group"],
                             "evaluation-runtime compatibility group" if id == "harbor" else "review-runtime compatibility group")
            self.assertTrue(row["policy"]["hold"])

    def test_setup_uv_action_inventory_preserves_evaluation_holds(self):
        action = "action-astral-sh-setup-uv"
        _, rows, _ = fresh.inventory(ROOT)
        routine, evaluation, pester_return = (
            next(row for row in rows if row["id"] == key)
            for key in (action, action + "-evaluation-hold", action + "-pester-return-hold")
        )
        self.assertTrue(fresh.delegated(routine))
        for group in (evaluation, pester_return):
            self.assertFalse(fresh.delegated(group))
            self.assertEqual(group["policy"]["owner"], "Maintainer evaluation qualification")
            self.assertTrue(group["policy"]["hold"])

        evaluation_paths = {
            ".github/workflows/codex-1691-qualification.yml",
            ".github/workflows/codex-pilot.yml",
            ".github/workflows/evaluation-campaign.yml",
        }
        pester_return_paths = {".github/workflows/pester-return-qualification.yml"}
        action_paths = {
            path.relative_to(ROOT).as_posix() for path in (ROOT / ".github/workflows").glob("*.y*ml")
            if "uses: astral-sh/setup-uv@" in path.read_text()
        }
        self.assertEqual({source["path"] for source in routine["sources"]},
                         action_paths - evaluation_paths - pester_return_paths)
        self.assertEqual({source["path"] for source in evaluation["sources"]}, evaluation_paths)
        self.assertEqual({source["path"] for source in pester_return["sources"]}, pester_return_paths)

        root = self.scratch()
        for group in (routine, evaluation, pester_return):
            revision = group["pin"]["revision"]
            self.assertRegex(revision, r"^[0-9a-f]{40}$")
            for source in group["sources"]:
                lines = (root / source["path"]).read_text().splitlines()
                self.assertIn("uses: astral-sh/setup-uv@" + revision, lines[source["line"] - 1])
            target = group["sources"][0]
            member = root / target["path"]
            original = member.read_text()
            lines = original.splitlines(keepends=True)
            index = target["line"] - 1
            lines[index] = lines[index].replace("@" + revision, "@" + "0" * 40, 1)
            with self.subTest(group=group["id"]):
                member.write_text("".join(lines))
                _, changed, _ = fresh.inventory(root)
                self.assertEqual({row["id"]: row["errors"] for row in changed if row["errors"]},
                                 {group["id"]: ["contradictory_action_pins"]})
                member.write_text(original)

    def test_independent_active_and_retained_environments_are_visible(self):
        _, rows, _ = fresh.inventory(ROOT)
        by_id = {row['id']: row for row in rows}
        self.assertEqual(by_id['skillevaluator']['pin']['version'], '1.4.0')
        self.assertEqual(by_id['released-evaluator']['pin'], by_id['skillevaluator']['pin'])
        production = json.loads(by_id['production-environment']['pin']['value'])
        self.assertEqual((production['dependencies']['openai'], production['dependencies']['pydantic']), ('2.44.0', '2.14.4'))
        candidate = json.loads(by_id['candidate-environment']['pin']['value'])
        self.assertEqual(candidate['version'], '0.8.0')
        self.assertEqual(candidate['dependencies']['harbor'], '0.24.0')
        observation = json.loads(by_id['observation-environment']['pin']['value'])
        self.assertEqual((observation['cli'], observation['model'], observation['reasoning_effort']),
                         ('0.173.0', 'gpt-6.2-sol', 'high'))
        scanner = json.loads(by_id['scanner-environment']['pin']['value'])
        self.assertEqual(scanner['openai'], '3.56.0')
        self.assertIn('not production adoption', by_id['candidate-environment']['label'])

    def test_apm_generator_version_does_not_override_active_bootstrap_pin(self):
        root = self.scratch()
        lock = root / 'apm.lock.yaml'
        import re
        lock.write_text(re.sub(r'^apm_version: .+$', 'apm_version: 0.1.0', lock.read_text(), flags=re.M))
        definition = next(d for d in fresh.load_config(root) if d['id'] == 'apm')
        pin, sources = fresh.extract(root, definition)
        self.assertEqual(pin['version'], (root / '.apm-version').read_text().strip())
        self.assertEqual({s['path'] for s in sources}, {'.apm-version'})

    def test_missing_production_environment_identity_preserves_partial_inventory(self):
        root = self.scratch()
        (root / ".github/evals/evaluator-1.4.0-benchmark-launcher-v1.json").unlink()
        _, rows, _ = fresh.inventory(root)
        by_id = {row['id']: row for row in rows}
        self.assertEqual(by_id['production-environment']['errors'], ['missing_source'])
        self.assertIsNotNone(by_id['openai']['pin']['version'])
        self.assertFalse(by_id['candidate-environment']['errors'])

    def test_review_lock_overlay_disagreement_remains_visible(self):
        root = self.scratch()
        overlay = root / '.github/requirements/review-140-v3.txt'
        overlay.write_text(overlay.read_text().replace('openai==3.74.1 ', 'openai==3.59.0 '))
        _, rows, _ = fresh.inventory(root)
        sdk = next(row for row in rows if row['id'] == 'openai')
        self.assertIn('contradictory_pins', sdk['errors'])

    def test_uv_inventory_reconciles_all_workflow_and_setup_pins(self):
        import re
        definition = next(item for item in fresh.load_config(ROOT) if item["id"] == "uv")
        pin, sources = fresh.extract(ROOT, definition)
        self.assertEqual({source["path"] for source in sources}, {
            *(p.relative_to(ROOT).as_posix() for p in (ROOT / '.github/workflows').glob('*.yml')
              if 'uses: astral-sh/setup-uv@' in p.read_text()
              and p.name not in ('pester-return-qualification.yml', 'codex-1691-qualification.yml',
                                 'codex-pilot.yml', 'evaluation-campaign.yml', 'cli-observation-comparison.yml')),
            ".github/scripts/setup-skillevaluator.sh",
            ".github/scripts/setup-static-evaluator.sh",
        })
        for selector in definition["sources"]:
            with self.subTest(source=selector["path"]):
                root = self.scratch()
                source = root / selector["path"]
                text = source.read_text()
                match = re.search(selector["pattern"], text, re.MULTILINE)
                self.assertIsNotNone(match)
                replacement = "99.0.0" if pin["version"] != "99.0.0" else "98.0.0"
                source.write_text(text[:match.start("version")] + replacement + text[match.end("version"):])
                with self.assertRaisesRegex(fresh.DiscoveryError, "contradictory_pins"):
                    fresh.extract(root, definition)
                _, rows, _ = fresh.inventory(root)
                uv = next(row for row in rows if row["id"] == "uv")
                self.assertEqual(uv["pin"]["value"], "Unknown")
                self.assertEqual(uv["errors"], ["contradictory_pins"])

    def test_pester_inventory_reconciles_the_shared_workflow_pins(self):
        import re
        definition = next(item for item in fresh.load_config(ROOT) if item["id"] == "pester")
        pin, sources = fresh.extract(ROOT, definition)
        self.assertEqual({source["path"] for source in sources}, {
            ".github/workflows/validate.yml", ".github/workflows/update-baseline.yml",
            "scripts/Invoke-Validation.ps1",
        })
        self.assertEqual(len(sources), 3)
        for selector in definition["sources"]:
            for kind in ("missing", "duplicate", "conflicting"):
                with self.subTest(source=selector["path"], kind=kind):
                    root = self.scratch()
                    source = root / selector["path"]
                    text = source.read_text()
                    match = re.search(selector["pattern"], text, re.MULTILINE)
                    self.assertIsNotNone(match)
                    replacement = "99.0.0" if pin["version"] != "99.0.0" else "98.0.0"
                    if kind == "missing":
                        text = text[:match.start()] + text[match.end():]
                    elif kind == "duplicate":
                        text += "\n" + match[0] + "\n"
                    else:
                        text = text[:match.start("version")] + replacement + text[match.end("version"):]
                    source.write_text(text)
                    expected = "contradictory_pins" if kind == "conflicting" else "missing_or_duplicate_pin"
                    with self.assertRaisesRegex(fresh.DiscoveryError, expected):
                        fresh.extract(root, definition)

    def test_compose_inventory_reconciles_helper_policy_and_runtime_assertion(self):
        import re
        definition = next(item for item in fresh.load_config(ROOT) if item["id"] == "compose")
        pin, sources = fresh.extract(ROOT, definition)
        self.assertEqual({source["path"] for source in sources}, {
            ".github/scripts/skill_reports.py", ".github/scripts/setup-compose.sh",
            ".github/workflows/benchmark-skills.yml",
        })
        for selector in definition["sources"]:
            with self.subTest(source=selector["path"]):
                root = self.scratch()
                source = root / selector["path"]
                text = source.read_text()
                pattern = selector.get("pattern", r'"docker_compose": "(?P<version>[^\"]+)"')
                match = re.search(pattern, text, re.MULTILINE)
                self.assertIsNotNone(match)
                source.write_text(text[:match.start("version")] + "99.0.0" + text[match.end("version"):])
                with self.assertRaisesRegex(fresh.DiscoveryError, "contradictory_pins"):
                    fresh.extract(root, definition)
                _, rows, _ = fresh.inventory(root)
                compose = next(row for row in rows if row["id"] == "compose")
                self.assertEqual(compose["pin"]["value"], "Unknown")
                self.assertEqual(compose["errors"], ["contradictory_pins"])
        self.assertEqual(pin["version"], re.search(r'^compose_version=(\S+)$',
            (ROOT / ".github/scripts/setup-compose.sh").read_text(), re.MULTILINE)[1])

    def test_gh_fixture_contract_is_extracted_separately_from_released_skill_baseline(self):
        root = self.scratch()
        source = root / ".github/scripts/gh_evaluations.py"
        import re
        source.write_text(re.sub(r'("cli_contract": ")[0-9.]+(")', r'\g<1>99.0.0\2', source.read_text()))
        _, rows, _ = fresh.inventory(root)
        runtime = next(row for row in rows if row["id"] == "runtime-selectors")
        self.assertEqual(json.loads(runtime["pin"]["value"])["gh_cli_fixture_contract"], "99.0.0")
        skill = next(row for row in rows if row["id"] == "gh")
        self.assertNotEqual(skill["pin"]["version"], "99.0.0")
        self.assertIn("not installed CLI", runtime["policy"]["hold"])

    def test_current_and_managed_not_checked_are_distinct_from_policy(self):
        report = self.collect()
        self.assertTrue(report["complete"])
        self.assertEqual(self.find(report, "uv")["freshness"], "current")
        self.assertEqual(self.find(report, "openai")["freshness"], "current")
        managed = self.find(report, "action-actions-checkout")
        self.assertEqual(managed["freshness"], "not_checked")
        self.assertIn("Dependabot routine", managed["policy"]["owner"])
        self.assertEqual(self.find(report, "apm")["freshness"], "current")
        fresh.validate_report(report, ROOT, REVISION)

    def test_patch_minor_major_and_multiple_updates_preserve_holds(self):
        api = FixtureAPI()
        for id in ("uv", "openai", "pydantic"):
            major, minor, patch_version = fresh.stable(api.rows[id]["pin"]["version"])
            api.latest[id] = {"uv": f"{major}.{minor}.{patch_version + 1}", "openai": f"{major + 1}.0.0",
                              "pydantic": f"{major}.{minor + 1}.0"}[id]
        report = self.collect(api)
        for id in api.latest:
            self.assertEqual(self.find(report, id)["freshness"], "update_available")
        self.assertTrue(self.find(report, "openai")["policy"]["hold"])
        self.assertTrue(report["complete"])
        self.assertFalse(fresh.risk_events(self.collect()))

    def test_prerelease_draft_malformed_and_ahead_are_unknown_not_current(self):
        for change in ({"prerelease": True}, {"draft": True}, {"tag_name": "0.99.0rc1"},
                       {"tag_name": "0.0.0"}, {"tag_name": "0.99.0\nINJECT=yes"}):
            api = FixtureAPI()
            original = api.request
            def request(path, **kwargs):
                result = original(path, **kwargs)
                return {**result, **change} if path == "repos/astral-sh/uv/releases/latest" else result
            api.request = request
            with self.subTest(change=change):
                report = self.collect(api)
                self.assertFalse(report["complete"])
                self.assertEqual(self.find(report, "uv")["freshness"], "unverified")
                self.assertEqual(self.find(report, "semgrep")["freshness"], "current")
                fresh.validate_report(report, ROOT, REVISION)

    def test_semgrep_pypi_patch_is_current_without_a_github_tag_or_comparison(self):
        root = self.scratch()
        current = next(row for row in fresh.inventory(root)[1] if row["id"] == "semgrep")["pin"]["version"]
        pin = "1.2.1"
        for suffix in ("in", "txt"):
            source = root / f".github/requirements/semgrep.{suffix}"
            source.write_text(source.read_text().replace(f"semgrep=={current}", f"semgrep=={pin}"))
        api = FixtureAPI(root)
        api.latest["semgrep"] = "1.2.0"
        api.notes["semgrep"] = "Security: controlled GitHub-only release note"
        report = self.collect(api, root)
        result = self.find(report, "semgrep")
        self.assertTrue(report["complete"])
        self.assertEqual(result["freshness"], "current")
        self.assertEqual(result["upstream"]["version"], pin)
        self.assertEqual(result["signals"], [], "Older GitHub notes do not describe a new package update")
        text = fresh.render(report, fresh.load_config(root))
        self.assertIn(f"https://pypi.org/project/semgrep/{pin}/", text)
        self.assertNotIn("https://github.com/semgrep/semgrep/compare/", text)
        self.assertIn("https://github.com/astral-sh/uv/compare/", text)
        self.assertIn(("GET", fresh.SEMGREP_PYPI, True), api.calls)
        self.assertTrue(any(path.startswith("repos/semgrep/semgrep/security-advisories") for _, path, _ in api.calls))
        self.assertTrue(any(path.startswith("advisories?") and "affects=semgrep" in path for _, path, _ in api.calls))
        fresh.validate_report(report, root, REVISION)

    def test_semgrep_newer_pypi_stable_release_is_an_update_and_prereleases_are_not(self):
        api = FixtureAPI()
        major, minor, patch_version = fresh.stable(api.rows["semgrep"]["pin"]["version"])
        latest = f"{major}.{minor}.{patch_version + 1}"
        api.pypi = pypi_metadata(latest)
        for candidate in ("99.0.0rc1", "99.0.0.dev1"):
            api.pypi["releases"][candidate] = pypi_metadata(candidate)["urls"]
        api.pypi["releases"]["99.0.0"] = pypi_metadata("99.0.0")["urls"]
        api.pypi["releases"]["99.0.0"][0]["yanked"] = True
        api.pypi["releases"]["98.0.0"] = []
        report = self.collect(api)
        self.assertTrue(report["complete"])
        self.assertEqual(self.find(report, "semgrep")["freshness"], "update_available")
        self.assertEqual(self.find(report, "semgrep")["upstream"]["version"], latest)
        self.assertEqual(self.find(report, "uv")["freshness"], "current")

    def test_semgrep_stale_or_inconsistent_registry_metadata_is_unverified(self):
        for kind in ("behind_pin", "behind_inventory", "missing_selected", "urls_disagree", "yanked_latest", "prerelease_latest"):
            api = FixtureAPI()
            pin = api.rows["semgrep"]["pin"]["version"]
            if kind == "behind_pin":
                api.pypi = pypi_metadata("0.0.0")
            elif kind == "behind_inventory":
                api.pypi["releases"]["99.0.0"] = pypi_metadata("99.0.0")["urls"]
            elif kind == "missing_selected":
                api.pypi["releases"][pin] = []
            elif kind == "urls_disagree":
                api.pypi["urls"] = []
            elif kind == "yanked_latest":
                api.pypi["releases"][pin][0]["yanked"] = True
            else:
                api.pypi = pypi_metadata("99.0.0rc1")
            with self.subTest(kind=kind):
                report = self.collect(api)
                self.assertFalse(report["complete"])
                self.assertEqual(self.find(report, "semgrep")["freshness"], "unverified")
                self.assertEqual(self.find(report, "semgrep")["security"]["status"], "checked")
                self.assertEqual(self.find(report, "rumdl")["freshness"], "current")
                fresh.validate_report(report, ROOT, REVISION)

    def test_semgrep_malformed_registry_responses_fail_without_fallback(self):
        for kind in ("not_object", "identity", "info", "version", "releases", "files", "artifact", "filename", "digest", "yanked"):
            api = FixtureAPI()
            if kind == "not_object": api.pypi = []
            elif kind == "identity": api.pypi["info"]["name"] = "other-package"
            elif kind == "info": api.pypi["info"] = None
            elif kind == "version": api.pypi["info"]["version"] = "latest"
            elif kind == "releases": api.pypi["releases"] = []
            elif kind == "files": api.pypi["releases"][api.pypi["info"]["version"]] = {}
            elif kind == "artifact": api.pypi["urls"][0] = None
            elif kind == "filename": api.pypi["urls"][0]["filename"] = "other-package-1.0.0.whl"
            elif kind == "digest": api.pypi["urls"][0]["digests"]["sha256"] = "untrusted"
            else: api.pypi["urls"][0].pop("yanked")
            with self.subTest(kind=kind):
                report = self.collect(api)
                self.assertFalse(report["complete"])
                self.assertEqual(self.find(report, "semgrep")["freshness"], "unverified")
                self.assertTrue(self.find(report, "semgrep")["errors"])
                self.assertEqual(self.find(report, "uv")["freshness"], "current")
                fresh.validate_report(report, ROOT, REVISION)

    def test_semgrep_registry_and_github_failures_remain_independent(self):
        for path in (fresh.SEMGREP_PYPI, "repos/semgrep/semgrep/releases/latest", "repos/semgrep/semgrep/security-advisories"):
            for failure in ("timeout", "http_429", "invalid_or_unavailable_response"):
                api = FixtureAPI()
                api.failures[path] = failure
                with self.subTest(path=path, failure=failure):
                    report = self.collect(api)
                    result = self.find(report, "semgrep")
                    self.assertFalse(report["complete"])
                    self.assertEqual(result["freshness"], "current" if "security-advisories" in path else "unverified")
                    self.assertEqual(result["security"]["status"], "partial" if "security-advisories" in path else "checked")
                    self.assertEqual(self.find(report, "uv")["freshness"], "current")
                    fresh.validate_report(report, ROOT, REVISION)

    def test_old_github_notes_do_not_signal_a_new_pypi_security_update(self):
        pin = next(row for row in fresh.inventory(ROOT)[1] if row["id"] == "semgrep")["pin"]["version"]
        major, minor, patch_version = fresh.stable(pin)
        latest = f"{major}.{minor}.{patch_version + 1}"
        for github_version in ("0.0.0", pin, latest, f"{major}.{minor + 1}.0"):
            api = FixtureAPI()
            api.pypi = pypi_metadata(latest)
            api.latest["semgrep"] = github_version
            api.notes["semgrep"] = "Security: controlled release-note signal"
            with self.subTest(github_version=github_version):
                report = self.collect(api)
                result = self.find(report, "semgrep")
                self.assertTrue(report["complete"])
                self.assertEqual(result["freshness"], "update_available")
                events = list(fresh.risk_events(report).values())
                ordinary_update = "Semgrep: direct pin is behind a stable release; review required"
                self.assertIn(ordinary_update, events)
                if github_version == latest:
                    self.assertIn(f"GitHub v{latest}:", result["signals"][0]["text"])
                    self.assertEqual(len(events), 2)
                    self.assertTrue(any("upstream security signal" in event for event in events))
                else:
                    self.assertEqual(result["signals"], [])
                    self.assertEqual(events, [ordinary_update])

    def test_pypi_source_is_limited_to_semgrep(self):
        root = self.scratch()
        config = root / fresh.CONFIG
        data = json.loads(config.read_text())
        next(item for item in data["dependencies"] if item["id"] == "rumdl")["release_source"] = "pypi"
        config.write_text(json.dumps(data))
        with self.assertRaisesRegex(fresh.DiscoveryError, "invalid_release_source"):
            fresh.load_config(root)

    def test_content_sha_holds_and_tag_commit_mismatch(self):
        api = FixtureAPI()
        api.tree_changed = True
        major, minor, patch_version = fresh.stable(api.rows["gh"]["pin"]["version"])
        api.latest["gh"] = f"{major}.{minor + 1}.{patch_version}"
        report = self.collect(api)
        self.assertEqual(self.find(report, "git-commit")["freshness"], "update_available")
        self.assertTrue(self.find(report, "git-commit")["policy"]["hold"])
        self.assertEqual(self.find(report, "gh")["freshness"], "update_available")
        self.assertFalse(fresh.risk_events(report), "Uninterpreted skill commits must not notify")
        api.failures["repos/NVIDIA/SkillEvaluator/commits/"] = "pin_tag_mismatch"
        report = self.collect(api)
        self.assertEqual(self.find(report, "skillevaluator")["freshness"], "unverified")

    def test_reviewed_imports_poll_each_skill_directory_at_pin_and_upstream(self):
        api = FixtureAPI()
        current = self.collect(api)
        api.tree_changed = True
        api.calls.clear()
        changed = self.collect(api)
        for name in ("code-simplification", "dependabot", "github-actions-hardening", "microsoft-code-reference"):
            with self.subTest(skill=name):
                item = api.definitions[name]
                row = self.find(changed, name)
                self.assertEqual(self.find(current, name)["freshness"], "current")
                self.assertEqual(row["freshness"], "update_available")
                self.assertEqual(row["policy"]["owner"], "Maintainer review")
                location = f"repos/{item['repo']}/contents/skills/{name}?ref="
                for revision in (row["pin"]["revision"], row["upstream"]["revision"]):
                    self.assertIn(("GET", location + revision, False), api.calls)

    def test_held_skill_content_changes_update_issue_but_unrelated_commits_do_not(self):
        api = FixtureAPI()
        api.tree_changed = True
        report = self.collect(api)
        before = fresh.render(report, fresh.load_config(ROOT))
        unrelated = copy.deepcopy(report)
        self.find(unrelated, "git-commit")["upstream"]["revision"] = "c" * 40
        self.assertEqual(before, fresh.render(unrelated, fresh.load_config(ROOT)))
        changed = copy.deepcopy(unrelated)
        self.find(changed, "git-commit")["upstream"]["content_digest"] = "d" * 64
        self.assertTrue(before != fresh.render(changed, fresh.load_config(ROOT)),
                        "A newly changed held skill directory must update the persistent issue")
        self.assertEqual(fresh.risk_events(report), fresh.risk_events(changed))

    def test_missing_contradictory_and_unsupported_pins_remain_visible(self):
        for kind in ("missing", "contradictory", "format", "duplicate"):
            root = self.scratch()
            source = root / ".github/requirements/rumdl.in"
            text = source.read_text()
            pin = fresh.extract(root, next(d for d in fresh.load_config(root) if d["id"] == "rumdl"))[0]["version"]
            replacement = {"missing": "", "contradictory": "99.0.0", "format": "latest", "duplicate": pin}[kind]
            source.write_text((text + f"rumdl=={pin}\n") if kind == "duplicate" else text.replace("rumdl==" + pin, "rumdl==" + replacement if replacement else ""))
            report = self.collect(FixtureAPI(root), root)
            self.assertEqual(self.find(report, "rumdl")["freshness"], "unverified")
            self.assertFalse(report["complete"])
            self.assertEqual(self.find(report, "uv")["freshness"], "current")
            fresh.validate_report(report, root, REVISION)

    def test_failed_api_timeout_rate_limit_and_advisory_failure_retain_successes(self):
        for failure in ("http_403", "http_429", "timeout", "invalid_metadata"):
            api = FixtureAPI()
            api.failures["repos/astral-sh/uv/releases/latest"] = failure
            api.failures["repos/rvben/rumdl/security-advisories"] = failure
            report = self.collect(api)
            self.assertFalse(report["complete"])
            self.assertEqual(self.find(report, "uv")["freshness"], "unverified")
            self.assertEqual(self.find(report, "semgrep")["freshness"], "current")
            rumdl = self.find(report, "rumdl")
            self.assertEqual(rumdl["freshness"], "current", "Version freshness is independent of failed advisory coverage")
            self.assertEqual(rumdl["security"]["status"], "partial")
            body = fresh.render(report, fresh.load_config(ROOT))
            self.assertIn("INCOMPLETE", body)
            self.assertIn(fresh.escape(failure), body)
            fresh.validate_report(report, ROOT, REVISION)

    def test_advisory_identity_version_evidence_and_source_severity_are_retained(self):
        api = FixtureAPI()
        current = api.rows["uv"]["pin"]["version"]
        source = advisory()
        api.publisher["astral-sh/uv"] = [source]
        api.reviewed["uv"] = [{**source, "severity": "critical"}, advisory(id="GHSA-aaaa-bbbb-cccc", affected="< 0.0.1")]
        api.affected["uv@" + current] = [{**source, "severity": "critical"}]
        report = self.collect(api)
        records = self.find(report, "uv")["security"]["advisories"]
        self.assertEqual({r["severity"] for r in records}, {"high", "critical"})
        self.assertEqual({r["applicability"] for r in records}, {"unknown", "confirmed_version_match", "not_matched"})
        confirmed = next(r for r in records if r["applicability"] == "confirmed_version_match")
        self.assertEqual(confirmed["packages"][0]["name"], "uv")
        self.assertIn("uv@" + current, confirmed["evidence"])
        self.assertIn("platform", confirmed["evidence"])
        fresh.validate_report(report, ROOT, REVISION)

    def test_modified_evaluator_match_is_potential_and_withdrawn_records_are_excluded(self):
        api = FixtureAPI()
        source = advisory(package="skillevaluator")
        api.reviewed["skillevaluator"] = [source, {**source, "withdrawn_at": "2026-01-01"}]
        api.affected["skillevaluator@" + api.rows["skillevaluator"]["pin"]["version"]] = [source]
        report = self.collect(api)
        records = self.find(report, "skillevaluator")["security"]["advisories"]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["applicability"], "potentially_affected")
        self.assertIn("Locally modified", records[0]["evidence"])

    def test_untrusted_notes_and_advisory_text_are_bounded_escaped_and_never_commands(self):
        api = FixtureAPI()
        api.latest["uv"] = "99.0.0"
        attack = 'Security: @everyone [click](javascript:alert(1)) <img src=x> | `$(touch /tmp/pwn)` ${{ secrets.TOKEN }}\x1b[31m\u202e'
        api.notes["uv"] = attack + "x" * 10000
        source = advisory()
        source["summary"] = attack
        api.publisher["astral-sh/uv"] = [source]
        with patch.object(fresh.subprocess, "run", side_effect=AssertionError("must not execute")):
            report = self.collect(api)
            body = fresh.render(report, fresh.load_config(ROOT))
        self.assertNotIn("@everyone", body)
        self.assertNotIn("<img", body)
        self.assertNotIn("[click](javascript:", body)
        self.assertNotIn("\x1b", body)
        self.assertNotIn("\u202e", body)
        self.assertLessEqual(len(self.find(report, "uv")["signals"][0]["text"]), 240)
        self.assertLess(len(body.encode()), fresh.MAX_BODY)

    def test_no_current_release_signal_notifications_and_ordinary_held_drift_is_quiet(self):
        api = FixtureAPI()
        api.notes["skillspector"] = "Security: already installed release fix"
        report = self.collect(api)
        self.assertFalse(fresh.risk_events(report))
        api.latest["pydantic"] = ".".join(str(v + (1 if i == 2 else 0)) for i, v in enumerate(fresh.stable(api.rows["pydantic"]["pin"]["version"])))
        self.assertFalse(fresh.risk_events(self.collect(api)))
        api.latest["uv"] = "99.0.0"
        events = fresh.risk_events(self.collect(api))
        api.latest["uv"] = "99.0.1"
        self.assertEqual(events, fresh.risk_events(self.collect(api)), "Routine patch drift must not repeat material alerts")

    def test_report_is_deterministic_and_frozen_sdk_lock_disagreement_is_visible(self):
        self.assertEqual(self.collect(), self.collect())
        report = self.collect()
        shifted = copy.deepcopy(report)
        shifted["source_revision"] = "b" * 40
        for result in shifted["dependencies"]:
            for source in result["sources"]:
                source["line"] += 10
        self.assertEqual(fresh.render(report, fresh.load_config(ROOT)), fresh.render(shifted, fresh.load_config(ROOT)),
                         "Unrelated commits and pin line-number shifts must not churn the issue")
        api = FixtureAPI()
        original = api.request
        def request(path, **kwargs):
            result = original(path, **kwargs)
            if "/contents/uv.lock" in path:
                result["content"] = base64.b64encode(b'[[package]]\nname="openai"\nversion="99.0.0"').decode()
            return result
        api.request = request
        report = self.collect(api)
        self.assertIn("release:frozen_lock_mismatch", self.find(report, "harbor")["errors"])
        for id in ("openai", "pydantic"):
            self.assertFalse(self.find(report, id)["errors"], "Current reviews use their own lock overlay")

    def test_failed_reviewed_lookup_retains_publisher_unknown_and_rejects_skipped_assessments(self):
        api = FixtureAPI()
        api.publisher["astral-sh/uv"] = [advisory(affected="unsupported custom range")]
        api.failures["advisories?ecosystem=pip&affects=uv"] = "http_429"
        report = self.collect(api)
        result = self.find(report, "uv")
        self.assertEqual(result["security"]["advisories"][0]["applicability"], "unknown")
        self.assertEqual(result["security"]["status"], "partial")
        self.assertFalse(report["complete"])
        fresh.validate_report(report, ROOT, REVISION)
        for field in ("upstream", "security"):
            candidate = self.collect()
            result = self.find(candidate, "uv")
            result[field]["status"] = "not_checked"
            if field == "upstream":
                result["freshness"] = "not_checked"
            with self.assertRaises(fresh.DiscoveryError):
                fresh.validate_report(candidate, ROOT, REVISION)

    def test_failed_version_match_query_retains_successful_reviewed_advisory_metadata(self):
        api = FixtureAPI()
        api.reviewed["uv"] = [advisory()]
        api.failures["advisories?ecosystem=pip&affects=uv%40"] = "timeout"
        report = self.collect(api)
        security = self.find(report, "uv")["security"]
        self.assertEqual(security["status"], "partial")
        self.assertEqual(len(security["advisories"]), 1, "Successful package metadata must survive a failed version query")
        self.assertEqual(security["advisories"][0]["source"], "github_reviewed")
        self.assertEqual(security["advisories"][0]["applicability"], "unknown")
        fresh.validate_report(report, ROOT, REVISION)

    def test_security_signal_deduplicates_against_advisory_and_substantive_breaking_changes_notify(self):
        api = FixtureAPI()
        api.latest["uv"] = "99.0.0"
        source = advisory()
        api.reviewed["uv"] = [source]
        api.affected["uv@" + api.rows["uv"]["pin"]["version"]] = [source]
        report = self.collect(api)
        before = fresh.risk_events(report)
        api.notes["uv"] = "### Security\n\nGHSA-abcd-1234-5678: same known fix described again"
        self.assertEqual(before, fresh.risk_events(self.collect(api)))
        first = fresh.signals("### BREAKING CHANGES\n\n- Removes interface A")
        second = fresh.signals("### BREAKING CHANGES\n\n- Removes interface B")
        self.assertNotEqual(first, second)

    def test_unidentified_security_fix_notifies_once_even_with_an_existing_advisory(self):
        api = FixtureAPI()
        api.latest["uv"] = "99.0.0"
        source = advisory()
        api.reviewed["uv"] = [source]
        api.affected["uv@" + api.rows["uv"]["pin"]["version"]] = [source]
        self.publish(self.collect(api), api)
        self.assertEqual(len(api.comments), 1)
        api.notes["uv"] = "Security: fix unrelated credential disclosure without an assigned advisory ID"
        updated = self.collect(api)
        self.assertEqual(self.publish(updated, api)["new_notifications"], 1)
        self.assertEqual(len(api.comments), 2)
        self.assertEqual(self.publish(updated, api)["new_notifications"], 0)
        self.assertEqual(len(api.comments), 2)

    def test_real_check_entrypoint_writes_partial_report_and_returns_failure(self):
        api = FixtureAPI()
        api.failures["repos/astral-sh/uv/releases/latest"] = "timeout"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result"
            with patch.object(fresh, "GitHub", return_value=api), patch.dict(os.environ, {"GITHUB_SHA": REVISION}), redirect_stdout(io.StringIO()):
                code = fresh.main(["check", "--output", str(output)])
            self.assertEqual(code, 1)
            report = json.loads((output / "report.json").read_text())
            self.assertFalse(report["complete"])
            self.assertEqual(self.find(report, "semgrep")["freshness"], "current")
            self.assertIn("INCOMPLETE", (output / "report.md").read_text())

    def test_single_issue_and_notification_are_idempotent_including_partial_reports(self):
        api = FixtureAPI()
        api.latest["uv"] = "99.0.0"
        report = self.collect(api)
        first = self.publish(report, api)
        self.assertEqual(first["issue"], 84)
        self.assertEqual(len(api.issues), 1)
        self.assertEqual(len(api.comments), 1)
        changes = len(api.mutations)
        second = self.publish(report, api)
        self.assertFalse(second["body_changed"])
        self.assertEqual(len(api.mutations), changes)
        api.failures["repos/astral-sh/uv/releases/latest"] = "timeout"
        partial = self.collect(api)
        self.publish(partial, api)
        self.assertIn("INCOMPLETE", api.issues[0]["body"])
        self.assertEqual(len(api.comments), 1)
        del api.failures["repos/astral-sh/uv/releases/latest"]
        self.publish(self.collect(api), api)
        self.assertEqual(len(api.comments), 1, "Recovery must not repeat previously identified risks")
        self.assertTrue(all(f"repos/{fresh.REPOSITORY}/issues" in path for _, path, _ in api.mutations))

    def test_uncertain_create_comment_and_body_writes_reconcile_without_duplicates(self):
        for failure in ("POST:issues", "POST:comments", "PATCH:84"):
            api = FixtureAPI()
            api.latest["uv"] = "99.0.0"
            report = self.collect(api)
            if failure == "PATCH:84":
                self.publish(self.collect(), api)
            api.lose_response = failure
            with self.assertRaises(fresh.DiscoveryError):
                self.publish(report, api)
            self.publish(report, api)
            self.assertEqual(len(api.issues), 1)
            self.assertEqual(len(api.comments), 1)
            self.assertEqual(api.issues[0]["body"], fresh.render(report, fresh.load_config(ROOT)))

    def test_duplicate_closed_foreign_issue_and_forged_notification_boundaries(self):
        report = self.collect()
        for kind in ("duplicate", "closed", "foreign"):
            api = FixtureAPI()
            issue = {"number": 84, "state": "closed" if kind == "closed" else "open", "user": {"login": fresh.BOT}, "body": fresh.ISSUE_MARKER}
            api.issues = [issue, copy.deepcopy(issue)] if kind == "duplicate" else [issue]
            if kind == "foreign":
                api.issues[0]["user"]["login"] = "someone-else"
                self.publish(report, api)
                self.assertEqual(len(api.issues), 2, "Foreign issue text is not a bot-owned tracking target")
            else:
                with self.assertRaises(fresh.DiscoveryError):
                    self.publish(report, api)
                self.assertFalse(api.mutations)

    def test_publisher_rejects_bad_artifact_revision_inventory_status_and_source_without_writes(self):
        report = self.collect()
        mutations = [lambda r: r.update(source_revision="b" * 40), lambda r: r.update(complete=False),
                     lambda r: r["dependencies"].pop(), lambda r: r["dependencies"][0]["pin"].update(value="injected"),
                     lambda r: r["dependencies"][0]["sources"][0].update(path="../../secret"),
                     lambda r: r["dependencies"][0].update(freshness="current")]
        for mutate in mutations:
            candidate = copy.deepcopy(report)
            mutate(candidate)
            api = FixtureAPI()
            with self.assertRaises(fresh.DiscoveryError):
                self.publish(candidate, api)
            self.assertFalse(api.calls, "Artifact rejection must precede API access")
        api = FixtureAPI()
        api.main_revision = "b" * 40
        with self.assertRaisesRegex(fresh.DiscoveryError, "superseded_snapshot"):
            self.publish(report, api)
        self.assertFalse(api.mutations)
        for event, ref in (("pull_request", "refs/heads/main"), ("workflow_dispatch", "refs/heads/feature")):
            api = FixtureAPI()
            with patch.dict(os.environ, {"GITHUB_REF": ref, "GITHUB_EVENT_NAME": event}), self.assertRaises(fresh.DiscoveryError):
                fresh.publish(report, ROOT, api, REVISION)
            self.assertFalse(api.mutations)

    def test_live_transport_bounds_credentials_redirects_and_http_errors(self):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, size):
                return b'{}'
        api = fresh.GitHub("secret-fixture-token")
        with patch.object(api.opener, "open", return_value=Response()) as opened:
            api.request("repos/astral-sh/uv/security-advisories", public=True)
            request = opened.call_args.args[0]
            self.assertIsNone(request.get_header("Authorization"))
            api.request("advisories?affects=uv")
            self.assertEqual(opened.call_args.args[0].get_header("Authorization"), "Bearer secret-fixture-token")
            api.request("advisories?affects=uv")
            self.assertEqual(opened.call_count, 2, "Duplicate lookups are cached within a run")
        with patch.object(api.opener, "open", side_effect=HTTPError(fresh.API, 429, "untrusted", {}, None)):
            with self.assertRaisesRegex(fresh.DiscoveryError, "^http_429$"):
                api.request("advisories?affects=other")
        with patch.object(api.opener, "open", side_effect=AssertionError("A failed lookup must not be polled again")):
            with self.assertRaisesRegex(fresh.DiscoveryError, "^http_429$"):
                api.request("advisories?affects=other")
        with self.assertRaisesRegex(fresh.DiscoveryError, "unsafe_redirect"):
            fresh.SameOrigin().redirect_request(None, None, 302, "", {}, "https://example.invalid/steal")
        for path in ("https://example.invalid", "//example.invalid", "/repos/other"):
            with self.assertRaises(fresh.DiscoveryError):
                api.request(path)
        with patch.object(api, "request", return_value=[{}] * 100), self.assertRaisesRegex(fresh.DiscoveryError, "pagination_limit"):
            api.pages("advisories")

    def test_pypi_transport_is_unauthenticated_fixed_origin_cached_and_budgeted(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, size):
                self.size = size
                return b'{}'
        api = fresh.GitHub("secret-fixture-token")
        response = Response()
        with patch.object(api.opener, "open", return_value=response) as opened:
            api.semgrep_metadata()
            request = opened.call_args.args[0]
            self.assertEqual(request.full_url, fresh.SEMGREP_PYPI)
            self.assertEqual(request.get_method(), "GET")
            self.assertIsNone(request.get_header("Authorization"))
            self.assertIsNone(request.get_header("X-github-api-version"))
            self.assertEqual(request.get_header("Accept"), "application/json")
            self.assertEqual(response.size, fresh.MAX_BYTES + 1)
            self.assertEqual(opened.call_args.kwargs["timeout"], 10)
            api.semgrep_metadata()
            self.assertEqual(opened.call_count, 1)
            api.request("advisories?affects=uv")
            self.assertEqual(opened.call_args.args[0].get_header("Authorization"), "Bearer secret-fixture-token")
            self.assertEqual(api.requests, 2)
        for target in (fresh.API, "https://pypi.org/other", "http://pypi.org/pypi/semgrep/json",
                       "https://pypi.org.evil.invalid/pypi/semgrep/json"):
            with self.subTest(target=target), self.assertRaisesRegex(fresh.DiscoveryError, "unsafe_redirect"):
                fresh.SameOrigin().redirect_request(request, None, 302, "", {}, target)
        for kind in ("requests", "elapsed"):
            api = fresh.GitHub("secret-fixture-token")
            if kind == "requests": api.requests = 100
            else: api.started -= 181
            with patch.object(api.opener, "open") as opened, self.assertRaisesRegex(fresh.DiscoveryError, "request_budget_exceeded"):
                api.semgrep_metadata()
            opened.assert_not_called()

    def test_pypi_transport_failures_are_bounded_and_not_retried(self):
        class Response:
            def __init__(self, raw): self.raw = raw
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, size): return self.raw
        for value, code in ((b'x' * (fresh.MAX_BYTES + 1), "oversized_response"),
                            (b'not json', "invalid_or_unavailable_response"),
                            (TimeoutError(), "timeout"),
                            (HTTPError(fresh.SEMGREP_PYPI, 503, "untrusted", {}, None), "http_503")):
            api = fresh.GitHub("secret-fixture-token")
            kwargs = {"side_effect": value} if isinstance(value, Exception) else {"return_value": Response(value)}
            with self.subTest(code=code), patch.object(api.opener, "open", **kwargs) as opened:
                for _ in range(2):
                    with self.assertRaisesRegex(fresh.DiscoveryError, "^" + code + "$"):
                        api.semgrep_metadata()
                self.assertEqual(opened.call_count, 1)


class DelegationTests(unittest.TestCase):
    def test_production_collection_omits_delegated_lookups_rows_and_alerts(self):
        api = FixtureAPI()
        api.latest.update(semgrep="99.0.0", rumdl="99.0.0", pydantic="99.0.0")
        report = fresh.collect(ROOT, api, REVISION)
        fresh.validate_report(report, ROOT, REVISION)
        body = fresh.render(report, fresh.load_config(ROOT))
        self.assertIn("Dependabot pull requests", body)
        for label in ("Action: actions/checkout", "Semgrep", "rumdl"):
            self.assertNotIn(label, body)
        for _, path, _ in api.calls:
            self.assertNotEqual(path, fresh.SEMGREP_PYPI)
            self.assertNotIn("repos/semgrep/semgrep/", path)
            self.assertNotIn("repos/rvben/rumdl/", path)
            self.assertNotIn("affects=rumdl", path)
            self.assertNotIn("affects=semgrep", path)
        self.assertTrue(any("pydantic" in path for _, path, _ in api.calls))
        self.assertIn("Pydantic", body)
        self.assertFalse(any("Semgrep" in value or "rumdl" in value
                             for value in fresh.risk_events(report).values()))
        forged = copy.deepcopy(report)
        managed = next(row for row in forged["dependencies"] if row["id"] == "semgrep")
        managed["signals"] = [{"kind": "security", "text": "forged"}]
        with self.assertRaisesRegex(fresh.DiscoveryError, "modified_delegated_inventory"):
            fresh.validate_report(forged, ROOT, REVISION)

    def test_restricted_or_disabled_python_coverage_retains_monitoring(self):
        source = (ROOT / ".github/dependabot.yml").read_text()
        variants = [source.replace("/.github/requirements", "/other"),
                    source.replace("dependency-type: all", "dependency-name: rumdl"),
                    source.replace("package-ecosystem: pip", "package-ecosystem: uv"),
                    source + "    ignore:\n      - dependency-name: semgrep\n",
                    source.replace("open-pull-requests-limit: 5", "open-pull-requests-limit: 0"),
                    source.replace("open-pull-requests-limit: 5", 'open-pull-requests-limit: "0"'),
                    source.replace("directory: /.github/requirements", "directory: /.github/requirements\n    directory: /other")]
        original = fresh.read
        for variant in variants:
            with self.subTest(config=variant), patch.object(
                    fresh, "read", side_effect=lambda root, path: variant if path == ".github/dependabot.yml"
                    else original(root, path)):
                self.assertFalse(fresh.dependabot_python(ROOT))
                api = FixtureAPI()
                report = fresh.collect(ROOT, api, REVISION)
                self.assertTrue(any(path == fresh.SEMGREP_PYPI for _, path, _ in api.calls))
                self.assertIn("Semgrep", fresh.render(report, fresh.load_config(ROOT)))

    def test_managed_pin_errors_remain_visible(self):
        root = FreshnessTests.scratch(self)
        source = root / ".github/requirements/semgrep.in"
        source.write_text(source.read_text().replace("semgrep==", "semgrep==99"))
        report = fresh.collect(root, FixtureAPI(root), REVISION)
        fresh.validate_report(report, root, REVISION)
        managed = next(row for row in report["dependencies"] if row["id"] == "semgrep")
        self.assertEqual(managed["errors"], ["contradictory_pins"])
        self.assertFalse(report["complete"])
        body = fresh.render(report, fresh.load_config(root))
        self.assertIn("Semgrep", body)
        self.assertIn("contradictory", body)


class HTTPDiagnosticTests(unittest.TestCase):
    def failure(self, status=403, headers=None, message="untrusted", raw=None):
        body = json.dumps({"message": message}).encode() if raw is None else raw
        return HTTPError(fresh.API, status, "never log this reason", headers or {}, io.BytesIO(body))

    def request_failure(self, api, error, path="repos/pester/Pester/security-advisories?state=published", public=True):
        output = io.StringIO()
        with patch.object(api.opener, "open", side_effect=error) as opened, redirect_stderr(output):
            with self.assertRaisesRegex(fresh.DiscoveryError, f"^http_{error.code}$"):
                api.request(path, public=public)
        line = output.getvalue().strip()
        self.assertTrue(line.startswith("Dependency HTTP failure: "))
        return json.loads(line.split(": ", 1)[1]), opened

    def test_real_transport_classifies_rate_limits_authorization_and_other_failures(self):
        cases = [
            (403, {"x-ratelimit-remaining": "0"}, "hidden address", "primary_rate_limit"),
            (403, {}, "API rate limit exceeded for private-address", "primary_rate_limit"),
            (403, {"x-ratelimit-remaining": "12"}, "You have exceeded a secondary rate limit", "secondary_rate_limit"),
            (429, {"retry-after": "60"}, "hidden", "rate_limit_unspecified"),
            (403, {"retry-after": "60"}, "hidden", "rate_limit_unspecified"),
            (403, {}, "Resource not accessible by integration", "authorization_failure"),
            (403, {}, "Resource not accessible by personal access token", "authorization_failure"),
            (403, {}, "Requires authentication", "authentication_failure"),
            (401, {}, "Bad credentials", "authentication_failure"),
            (403, {}, "unknown forbidden response", "forbidden_unclassified"),
            (503, {}, "unavailable", "http_failure"),
        ]
        for status, headers, message, category in cases:
            with self.subTest(category=category, message=message):
                diagnostic, opened = self.request_failure(fresh.GitHub("fixture-secret"), self.failure(status, headers, message))
                self.assertEqual(diagnostic["category"], category)
                self.assertEqual(diagnostic["source"], "publisher_advisories")
                self.assertEqual(diagnostic["repository"], "pester/Pester")
                self.assertEqual(diagnostic["authentication"], "unauthenticated")
                self.assertIsNone(opened.call_args.args[0].get_header("Authorization"))
                self.assertNotIn(message, json.dumps(diagnostic))

    def test_allowlisted_headers_never_emit_credentials_bodies_or_arbitrary_header_values(self):
        headers = {"x-ratelimit-limit": "60", "x-ratelimit-used": "60", "x-ratelimit-remaining": "0",
                   "x-ratelimit-reset": "1793116568", "retry-after": "60", "x-ratelimit-resource": "core",
                   "x-github-request-id": "ABCD:1234:5678", "authorization": "fixture-secret",
                   "set-cookie": "fixture-secret"}
        diagnostic, _ = self.request_failure(fresh.GitHub("fixture-secret"), self.failure(headers=headers, message="fixture-secret private-address"))
        self.assertEqual(diagnostic["rate_limit"], 60)
        self.assertEqual(diagnostic["rate_reset"], 1793116568)
        self.assertEqual(diagnostic["request_id"], "ABCD:1234:5678")
        self.assertNotIn("fixture-secret", json.dumps(diagnostic))
        for key in headers:
            headers[key] = "fixture-secret\n::error::injected"
        diagnostic, _ = self.request_failure(fresh.GitHub("fixture-secret"), self.failure(headers=headers))
        self.assertEqual(set(diagnostic), {"host", "status", "authentication", "category", "source", "repository"})
        self.assertNotIn("fixture-secret", json.dumps(diagnostic))

    def test_malformed_oversized_or_unreadable_body_cannot_hide_the_http_failure(self):
        for body in (b"not-json", b"[", b"[]", b"\xff", b"x" * 8193, b'[' * 2000):
            with self.subTest(body_length=len(body)):
                diagnostic, _ = self.request_failure(fresh.GitHub(), self.failure(raw=body))
                self.assertEqual(diagnostic["category"], "forbidden_unclassified")
        error = self.failure()
        with patch.object(error, "read", side_effect=TimeoutError()):
            diagnostic, _ = self.request_failure(fresh.GitHub(), error)
        self.assertEqual(diagnostic["category"], "forbidden_unclassified")

    def test_exhausted_public_budget_defers_new_requests_but_preserves_independent_sources(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, size): return b"[]"
        api = fresh.GitHub("fixture-secret")
        self.request_failure(api, self.failure(headers={"x-ratelimit-remaining": "0", "x-ratelimit-resource": "core"}))
        with patch.object(api.opener, "open", return_value=Response()) as opened:
            with self.assertRaisesRegex(fresh.DiscoveryError, "^rate_limit_deferred$"):
                api.request("repos/other/project/security-advisories?state=published", public=True)
            self.assertEqual(opened.call_count, 0)
            self.assertEqual(api.request("advisories?affects=pester"), [])
            self.assertEqual(opened.call_args.args[0].get_header("Authorization"), "Bearer fixture-secret")
            self.assertEqual(api.semgrep_metadata(), [])
            self.assertIsNone(opened.call_args.args[0].get_header("Authorization"))
        self.assertEqual(api.requests, 3)

    def test_partial_production_collection_retains_findings_and_defers_exhausted_budget(self):
        api = FixtureAPI()
        transport = fresh.GitHub("fixture-secret")
        original = api.request
        def request(path, *, public=False, method="GET", data=None):
            if "/security-advisories" in path:
                return transport.request(path, public=public, method=method, data=data)
            return original(path, public=public, method=method, data=data)
        api.request = request
        with patch.object(transport.opener, "open", side_effect=self.failure(headers={"x-ratelimit-remaining": "0"})) as opened, redirect_stderr(io.StringIO()):
            report = fresh.collect(ROOT, api, REVISION)
        self.assertEqual(opened.call_count, 1)
        definitions = fresh.validate_report(report, ROOT, REVISION)
        self.assertFalse(report["complete"])
        active = [row for row in report["dependencies"] if row["security"]["status"] == "partial"]
        self.assertGreater(len(active), 1)
        self.assertTrue(any("publisher_advisories:http_403" in row["errors"] for row in active))
        self.assertTrue(any("publisher_advisories:rate_limit_deferred" in row["errors"] for row in active))
        self.assertTrue(any(row["upstream"]["status"] == "verified" for row in active))
        self.assertIn("INCOMPLETE", fresh.render(report, definitions))


class WorkflowTests(unittest.TestCase):
    def test_partial_failure_handoff_and_least_privilege_contract(self):
        import yaml  # Already supplied by the pinned repository test environment.
        path = ROOT / ".github/workflows/dependency-freshness.yml"
        workflow = yaml.safe_load(path.read_text())
        triggers = workflow.get("on", workflow.get(True))
        self.assertEqual(set(triggers), {"schedule", "workflow_dispatch"})
        self.assertEqual(triggers["schedule"], [{"cron": "43 13 * * *"}])
        self.assertEqual(workflow["permissions"], {})
        discover, publish = workflow["jobs"]["discover"], workflow["jobs"]["publish"]
        self.assertEqual(discover["permissions"], {"contents": "read"})
        self.assertEqual(publish["permissions"], {"contents": "read", "issues": "write"})
        collect = next(s for s in discover["steps"] if s.get("id") == "collect")
        artifact = next(s for s in discover["steps"] if s.get("id") == "artifact")
        self.assertNotIn("continue-on-error", collect)
        self.assertIn("always()", artifact["if"])
        self.assertEqual(discover["outputs"]["artifact_ready"], "${{ steps.artifact.outcome == 'success' }}")
        self.assertIn("always()", publish["if"])
        self.assertIn("!cancelled()", publish["if"])
        self.assertIn("artifact_ready == 'true'", publish["if"])
        self.assertIn("github.ref == 'refs/heads/main'", publish["if"])
        self.assertNotIn("success()", publish["if"])
        for job in (discover, publish):
            for step in job["steps"]:
                self.assertNotIn("${{", step.get("run", ""))
                if "uses" in step:
                    self.assertRegex(step["uses"], r"@[0-9a-f]{40}$")
                if step.get("uses", "").startswith("actions/checkout@"):
                    self.assertIs(step["with"]["persist-credentials"], False)
                    self.assertEqual(step["with"]["ref"], "${{ github.sha }}")
        self.assertFalse(any("setup-skillevaluator" in s.get("run", "") for s in publish["steps"]))


if __name__ == "__main__":
    unittest.main()

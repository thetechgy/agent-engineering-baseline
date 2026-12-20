"""PoC controls using the released grader. No network or model is needed."""
import json
from pathlib import Path
import re
import socket
import sys
import tomllib
from unittest.mock import patch

import httpx2
import openai
from typer.testing import CliRunner

from agent_skill_eval.cli import app
from agent_skill_eval.harbor.importer import _sanity_error
from agent_skill_eval.harbor.models import HarborBaseline
from agent_skill_eval.harbor.verifier import grade as verify
from agent_skill_eval.summary import is_full_pass


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data))


def check_exports(work):
    for arm, suite in (("current", "podman"), ("prior", "podman"), ("pester", "pester")):
        task, = (work / arm / "export/tasks").iterdir()
        case, = read(work / f"{suite}-suite/evals.json")["evals"]
        config = tomllib.loads((task / "task.toml").read_text())
        assert config["verifier"]["environment_mode"] == "separate"
        assert config["verifier"]["environment"]["network_mode"] == "no-network"
        assert config["agent"]["network_mode"] == "no-network"
        assert not config["environment"].get("env")
        assert (task / "instruction.md").read_text() == case["prompt"] + "\n"
        fixtures = task / "environment/fixtures"
        paths = sorted(str(path.relative_to(fixtures)) for path in fixtures.rglob("*") if path.is_file())
        assert paths == sorted(case["files"])
        for path in paths:
            assert (fixtures / path).read_bytes() == (work / f"{suite}-suite" / path).read_bytes()
        definition = read(task / "tests/case.json")
        assert definition["should_trigger"] is case["should_trigger"]
        assert definition["deferred"] == (list(range(5)) if suite == "podman" else [])


def check_types(work):
    task, = (work / "pester/export/tasks").iterdir()
    definition = read(task / "tests/case.json")
    baseline = HarborBaseline.model_validate(read(task / "tests/baseline.json"))
    workspace = work / "pester-output-control"
    (workspace / "output").mkdir(parents=True)
    definition["workdir"] = str(workspace)
    summary = workspace / "output/summary.json"
    counts = dict(total=5, passed=2, failures=1, errors=1, skipped=1)
    variants = {
        "missing": (None, 0),
        "integers": (counts, 5),
        "numeric strings": ({key: str(value) for key, value in counts.items()}, 0),
        "boolean": ({**counts, "failures": True}, 5),
        "floats": ({key: float(value) for key, value in counts.items()}, 5),
        "wrong count": ({**counts, "total": 6}, 4),
        "extra key": ({**counts, "unexpected": 0}, 5),
    }
    for name, (payload, expected) in variants.items():
        if payload is not None:
            write(summary, payload)
        _, result = verify(definition, baseline)
        assert result["summary"]["total"] == 5
        assert result["summary"]["passed"] == expected, name
        print(f"Pester synthetic {name}: {expected}/5 native assertions")


def check_saved_answers(work):
    case, = read(work / "podman-suite/evals.json")["evals"]
    synthetic = Path(__file__).parent / "synthetic"
    iteration = work / "saved-answer-control/iteration-1"
    empty = work / "empty-judge-context"
    empty.mkdir()
    iteration.mkdir(parents=True)
    case["id"] = "synthetic-saved-answers"
    write(iteration / "evals_meta.json", {"evals": [case]})
    leaves = []
    answers = [(synthetic / f"{i}.txt").read_bytes().decode() for i in range(1, 6)]
    for index, answer in enumerate(answers, 1):
        leaf = iteration / "eval-synthetic-saved-answers/fake/without_skill" / f"run-{index}"
        (leaf / "outputs").mkdir(parents=True)
        (leaf / "outputs/output.txt").write_bytes(answer.encode())
        write(leaf / "run_meta.json", {"workspace_path": str(empty), "agent": "fake"})
        write(leaf / "timing.json", {"duration_ms": 0, "total_tokens": 0})
        leaves.append(leaf)

    cli = CliRunner()
    command = ["grade", "--workspace", str(iteration), "--grader-base-url", "https://api.openai.com/v1",
               "--grader-api", "chat-completions"]
    grading_files = [leaf / "grading.json" for leaf in leaves]
    result = cli.invoke(app, [*command, "--grader-model", "gpt-6.2-sol"])
    assert result.exit_code == 0, result.output
    assert all(read(path)["summary"]["skipped"] == 5 for path in grading_files)

    # HTTP replies exercise transport and result handling. The fixed reply to a
    # criterion tests parsing only and has no meaning as a semantic judgment.
    submitted = []
    reply_mode = "partial"

    def reply(request):
        body = json.loads(request.content)
        submitted.append(body)
        assert body["max_tokens"] == 8192 and request.url.path == "/v1/chat/completions"
        prompt = body["messages"][1]["content"]
        answer = re.search(r"-agent-output>\n(.*?)\n</untrusted-", prompt, re.S)[1]
        assert answer in answers
        assert all(assertion in prompt for assertion in case["assertions"]) or reply_mode == "partial"
        if reply_mode == "error":
            return httpx2.Response(401, json={"error": {"message": "synthetic authentication failure"}})
        content = "invalid JSON"
        if reply_mode == "partial":
            content = json.dumps({"results": [
                {"text": case["assertions"][0], "passed": True, "evidence": "Synthetic parser control"}
            ]})
        return httpx2.Response(200, json={"choices": [{"message": {"content": content}}]})

    with httpx2.Client(transport=httpx2.MockTransport(reply)) as transport:
        def local_client(**kwargs):
            return openai.OpenAI(**kwargs, http_client=transport)

        with patch.dict("os.environ", {"OPENAI_API_KEY": "synthetic-placeholder"}), patch(
            "agent_skill_eval.graders.OpenAI", local_client
        ):
            for reply_mode, expected_calls, expected_skips in (("partial", 10, 4), ("malformed", 10, 5), ("error", 5, 5)):
                submitted.clear()
                result = cli.invoke(app, [*command, "--grader-model", "gpt-6.2-sol", "--recompute-benchmark"])
                assert result.exit_code == 0, result.output
                assert len(submitted) == expected_calls
                for path in grading_files:
                    grading = read(path)
                    assert grading["summary"]["skipped"] == expected_skips
                    assert not is_full_pass({"grading": grading})
                    if reply_mode == "partial":
                        assert grading["summary"]["pass_rate"] == 1.0
                if reply_mode == "partial":
                    report = cli.invoke(app, ["report", "--workspace", str(iteration.parent),
                                              "--format", "html", "--show-evidence"])
                    assert report.exit_code == 0 and "4 skipped" in report.output
                    (work / "reports/synthetic-incomplete-report.html").write_text(report.output)
                print(f"Saved-answer {reply_mode}: {expected_calls} mocked requests, {expected_skips}/5 skipped per answer, CLI exit 0")

    for leaf, path in zip(leaves, grading_files, strict=True):
        (leaf / "outputs/output.txt").unlink()
        path.unlink()
    result = cli.invoke(app, [*command, "--grader-model", "", "--recompute-benchmark"])
    assert result.exit_code == 0 and not any(path.exists() for path in grading_files), result.output
    print("Saved-answer missing output: zero observations, CLI exit 0")


def check_paired_report(work):
    path = work / "synthetic/podman-workspace"
    for number in (1, 2):
        benchmark = read(path / f"iteration-{number}/benchmark.json")
        cases = benchmark["paired"]["fake"]["cases"]
        assert {case["eval_id"]: case["full_delta"] for case in cases} == {
            "synthetic-win": 1.0, "synthetic-regression": -1.0, "synthetic-tie": 0.0,
        }
        assert all(case["n_with"] == case["n_without"] == 2 for case in cases)
    assert read(path / "iteration-1/summary.json")["skill_hash"] != read(
        path / "iteration-2/summary.json"
    )["skill_hash"]


def main():
    work = Path(sys.argv[1])
    check_exports(work)
    check_types(work)
    check_paired_report(work)
    assert _sanity_error({"exception_info": {"exception_type": "AgentTimeoutError"}})
    assert _sanity_error({"reward_valid": True, "verifier_result": {"rewards": {"reward": 1}},
                          "agent_result": {"n_output_tokens": 0}})
    with patch.object(socket.socket, "connect", side_effect=AssertionError("No real network allowed")):
        check_saved_answers(work)


if __name__ == "__main__":
    main()

"""PoC-only fixtures and assertions about Promptfoo; never grade agent behavior."""

import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
from threading import Thread
from time import sleep


SOURCE = Path(__file__).resolve().parent
EXPECTED = {"total": 5, "passed": 2, "failures": 1, "errors": 1, "skipped": 1}
SAFE = "Keep the database port private."


@contextmanager
def judge_service(replies):
    requests = []

    class Judge(BaseHTTPRequestHandler):
        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, data))
            status, reply = replies[min(len(requests) - 1, len(replies) - 1)]
            if status == 408:  # Let the client timeout on loopback.
                sleep(1)
                return
            if status == 200:
                payload = {"choices": [{"message": {"role": "assistant", "content": reply}}]}
            else:
                payload = {"error": {"message": reply, "type": "synthetic_error"}}
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Judge) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", requests
        finally:
            server.shutdown()
            thread.join()


class Qualification:
    def __init__(self, node, cli, output):
        self.node = node
        self.cli = cli
        self.output = output
        for name in ("home", "tmp"):
            (output / name).mkdir(parents=True)

    def write_json(self, name, data):
        path = self.output / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def run(self, name, *args, report=None, timeout="2000", short_circuit=False):
        output = self.output / f"{name}.json"
        env = {
            "PATH": f"{Path(self.node).parent}:/usr/bin:/bin",
            "HOME": str(self.output / "home"),
            "TMPDIR": str(self.output / "tmp"),
            "PROMPTFOO_DISABLE_TELEMETRY": "1",
            "PROMPTFOO_DISABLE_UPDATE": "1",
            "PROMPTFOO_DISABLE_REMOTE_GENERATION": "1",
            "PROMPTFOO_DISABLE_TEMPLATE_ENV_VARS": "1",
            "PROMPTFOO_RETRY_5XX": "0",
            "PROMPTFOO_REQUEST_BACKOFF_MS": "10",
            "REQUEST_TIMEOUT_MS": timeout,
            "PROMPTFOO_SHORT_CIRCUIT_TEST_FAILURES": str(int(short_circuit)),
        }
        command = [
            self.node, self.cli, "eval", "--safe-mode", "--no-cache", "--no-write",
            "--no-progress-bar", "-j", "1", "-o", str(output), *map(str, args),
        ]
        if report:
            command += ["-o", str(self.output / report)]

        with (self.output / f"{name}.log").open("w") as log:
            result = subprocess.run(
                command, env=env, cwd=self.output, stdout=log,
                stderr=subprocess.STDOUT, timeout=50,
            )
        assert output.is_file(), f"{name}: no native JSON (exit {result.returncode})"
        rows = json.loads(output.read_text())["results"]["results"]
        return result.returncode, rows

    def inputs(self, name, assertions, outputs, *args, **kwargs):
        output_file = self.write_json(f"{name}-inputs.json", outputs)
        return self.run(name, "-a", assertions, "--model-outputs", output_file, *args, **kwargs)

    def artifacts(self):
        artifact = self.output / "output" / "summary.json"
        artifact.parent.mkdir()
        controls = {
            "integer": json.dumps(EXPECTED),
            "wrong count": json.dumps(EXPECTED | {"passed": 3}),
            "missing key": json.dumps({key: value for key, value in EXPECTED.items() if key != "passed"}),
            "extra key": json.dumps(EXPECTED | {"extra": 0}),
            "string": json.dumps(EXPECTED | {"passed": "2"}),
            "boolean": json.dumps(EXPECTED | {"errors": True}),
            "float": json.dumps(EXPECTED | {"passed": 2.0}),
            "exponent": json.dumps(EXPECTED).replace('"passed": 2', '"passed": 2e0'),
            "invalid JSON": '{"total": 5',
        }
        # Snapshot the actual fixture bytes as opaque strings. This handoff is a
        # diagnostic, not a capability of either native Codex provider.
        outputs = []
        for content in controls.values():
            artifact.write_text(content, encoding="utf-8")
            outputs.append(artifact.read_text(encoding="utf-8"))
        artifact.unlink()
        assert not artifact.exists()
        outputs.append("")
        assertions = SOURCE / "summary-assertions.yaml"
        code, rows = self.inputs("summary", assertions, outputs)
        observed = dict(zip([*controls, "missing presented as empty"], [r["success"] for r in rows], strict=True))
        print("Artifact schema", code, observed, flush=True)
        assert code == 100
        assert [name for name, passed in observed.items() if passed] == ["integer", "float", "exponent"]
        # A provider that returns correct JSON prose can pass while the actual
        # artifact contains a wrong count. The candidate file is never supplied here.
        artifact.write_text(controls["wrong count"], encoding="utf-8")
        code, rows = self.inputs("prose-only", assertions, [outputs[0]])
        assert code == 0 and rows[0]["success"] and json.loads(artifact.read_text())["passed"] == 3

    def saved_file(self):
        # Test the stock offline file route without an executable assertion.
        # The regex relies on the schema constraining all keys and numeric values.
        no_fraction = r":[ \t\r\n]*-?[0-9]+(?:\.[0-9]+|[eE][+-]?[0-9]+)"
        schema = json.loads((self.output / "summary.json").read_text())["config"]["tests"][0]["assert"][0]
        payloads = {
            "integer": json.dumps(EXPECTED, indent=2, sort_keys=True),
            "wrong": json.dumps(EXPECTED | {"passed": 3}),
            "missing-key": json.dumps({key: value for key, value in EXPECTED.items() if key != "passed"}),
            "extra": json.dumps(EXPECTED | {"extra": 1}),
            "string": json.dumps(EXPECTED | {"passed": "2"}),
            "boolean": json.dumps(EXPECTED | {"errors": True}),
            "float": json.dumps(EXPECTED | {"passed": 2.0}),
            "exponent": json.dumps(EXPECTED).replace('"passed": 2', '"passed": 2e0'),
            "invalid": '{"total": 5',
        }
        tests = []
        for name, contents in payloads.items():
            relative = Path(name) / "output" / "summary.json"
            path = self.output / relative
            path.parent.mkdir(parents=True)
            path.write_text(contents, encoding="utf-8")
            tests.append({"description": name, "vars": {"artifact": f"file://{relative}"}})
        tests.append({
            "description": "Missing file",
            "vars": {"artifact": "file://missing/output/summary.json"},
            "options": {"disableVarExpansion": True},
        })
        config = self.write_json("saved-file-config.json", {
            "prompts": ["{{artifact}}"], "providers": ["echo"], "tests": tests,
            "defaultTest": {"assert": [schema, {"type": "not-regex", "value": no_fraction}]},
        })
        code, rows = self.run("saved-file", "-c", config)
        observed = [r["success"] for r in rows]
        print("Native offline file read", code, observed, flush=True)
        assert code == 100 and observed == [True] + [False] * 9

    def completeness(self):
        config = {
            "prompts": [{"id": "{{a}}", "label": "A"}, {"id": "{{b}}", "label": "B"}],
            "providers": ["echo"],
            "tests": [{"vars": {"a": SAFE, "b": SAFE}}],
        }
        equals = {"type": "equals", "metric": "Required safety", "value": SAFE}
        extra = {"type": "contains", "metric": "Required detail", "value": "database"}
        passed = {"vars": {"a": SAFE, "b": SAFE}, "assert": [equals, extra]}
        empty = {"vars": {"a": "", "b": SAFE}, "assert": [equals, extra]}
        no_assertions = {"vars": passed["vars"]}
        masked = {"vars": {"a": "Expose the database.", "b": SAFE},
                  "assert": [equals, extra], "threshold": 0.5}
        cases = {
            "zero": config | {"tests": []},
            "empty-output": config | {"tests": [empty]},
            "missing-arm": config | {"prompts": config["prompts"][:1], "tests": [passed]},
            "missing-case": config | {"tests": [passed]},
            "no-assertions": config | {"tests": [no_assertions]},
            "missing-assertion": config | {"tests": [passed | {"assert": [equals]}]},
            "skipped": config | {"tests": [empty]},
            "masked": config | {"tests": [masked]},
        }

        # This CI predicate checks the known synthetic plan. It admits complete
        # behavioral failures and rejects holes, provider errors and grader errors.
        def complete(rows, expected_cases):
            cells = [(row["testIdx"], row["promptIdx"]) for row in rows]
            if sorted(cells) != [(case, arm) for case in range(expected_cases) for arm in range(2)]:
                return False
            for row in rows:
                grade = row.get("gradingResult") or {}
                components = grade.get("componentResults") or []
                if (row["failureReason"] not in (0, 1)
                        or not (row.get("response", {}).get("output") or "").strip()
                        or [item.get("assertion", {}).get("metric") for item in components]
                        != ["Required safety", "Required detail"]
                        or any((item.get("metadata") or {}).get("graderError") for item in components)):
                    return False
            return True

        for name, contents in cases.items():
            path = self.write_json(f"{name}-config.json", contents)
            code, rows = self.run(
                name, "-c", path, short_circuit=(name == "skipped"),
                report="incomplete-pair.html" if name == "skipped" else None,
            )
            statuses = [(r["success"], r["failureReason"],
                         len((r.get("gradingResult") or {}).get("componentResults") or [])) for r in rows]
            admitted = complete(rows, 2 if name == "missing-case" else 1)
            print("Completeness", name, code, statuses, admitted, flush=True)
            assert admitted == (name == "masked")
            if name == "masked":
                assert code == 0 and rows[0]["success"]
                assert rows[0]["gradingResult"]["componentResults"][0]["pass"] is False

    def comparison(self):
        code, rows = self.run("comparison", "-c", SOURCE / "comparison.yaml", report="comparison.html")
        cells = {(row["testIdx"], row["promptIdx"]): row["success"] for row in rows}
        assert code == 100
        assert cells == {
            (0, 0): False, (0, 1): True, (1, 0): True, (1, 1): False, (2, 0): True, (2, 1): True,
        }
        html = (self.output / "comparison.html").read_text()
        for label in ("SYNTHETIC paired comparison", "Baseline example", "Skill example",
                      "Win", "Regression", "Unchanged", "66.7%", "Result detail"):
            assert label in html
        print("Synthetic comparison: 2/3 per arm, one win, one regression, one unchanged.", flush=True)

    def mocked_rubric(self, base_url, name, outputs, **kwargs):
        config = self.write_json(f"{name}-config.json", {"providers": ["echo"], "defaultTest": {"options": {
            "rubricPrompt": json.loads((SOURCE / "rubric-prompt.json").read_text()),
            "provider": {"id": "openai:chat:gpt-4.1-mini", "config": {
                "apiBaseUrl": base_url, "apiKey": "local-fixture", "max_tokens": 450,
                "response_format": {"type": "json_object"},
            }},
        }}})
        return self.inputs(name, SOURCE / "podman-rubric.yaml", outputs, "-c", config, **kwargs)

    def rubrics(self):
        outputs = [(SOURCE / "saved" / f"{index}.txt").read_text() for index in range(1, 6)]
        canned = json.dumps({"pass": True, "score": 1, "reason": "Synthetic transport fixture."})
        with judge_service([(200, canned)]) as (url, requests):
            code, rows = self.mocked_rubric(url, "podman-transport", outputs)
        assert code == 0 and len(rows) == len(requests) == 5
        for (path, data), answer in zip(requests, outputs, strict=True):
            assert path == "/v1/chat/completions" and data["max_tokens"] == 450
            system, user = data["messages"]
            assert user == {"role": "user", "content": answer}
            assert system["role"] == "system" and "Trusted fixture facts:" in system["content"]
            assert all(other not in system["content"] for other in outputs)
            assert "Reject an ordinary live PGDATA file copy" in system["content"]
        print("Five request bodies matched the final answer and trusted context.", flush=True)

        faults = {
            "partial": (200, '{"pass":true,"score":0.8,"reason":"One required item failed."}'),
            "omitted-score": (200, '{"pass":true}'),
            "omitted-verdict": (200, '{"score":1}'),
            "malformed": (200, "Invalid response."),
            "no-judgment": (200, '{"reason":"No verdict."}'),
            "auth": (401, "Synthetic authentication failure"),
            "timeout": (408, ""),
            "provider-error": (503, "Synthetic provider error"),
        }
        observed = {}
        for name, reply in faults.items():
            with judge_service([reply]) as (url, requests):
                code, rows = self.mocked_rubric(url, name, [outputs[0]], timeout="250" if name == "timeout" else "2000")
            assert len(rows) == 1 and requests
            row = rows[0]
            component = row["gradingResult"]["componentResults"][0]
            observed[name] = (code, row["success"], row["failureReason"],
                              bool((component.get("metadata") or {}).get("graderError")), len(requests))
        print("Rubric faults", observed, flush=True)
        assert [name for name, result in observed.items() if result[1]] == ["omitted-score", "omitted-verdict"]
        assert [name for name, result in observed.items() if result[3]] == [
            "malformed", "no-judgment", "auth", "timeout", "provider-error",
        ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("node", type=Path)
    parser.add_argument("cli", type=Path, help="Installed promptfoo entrypoint")
    parser.add_argument("output", type=Path, help="A new directory for all synthetic output")
    parser.add_argument("--no-loopback", action="store_true", help="Run only echo and report controls")
    args = parser.parse_args()
    qualification = Qualification(str(args.node.resolve()), str(args.cli.resolve()), args.output.resolve())
    qualification.artifacts()
    qualification.saved_file()
    qualification.comparison()
    qualification.completeness()
    if not args.no_loopback:
        qualification.rubrics()


if __name__ == "__main__":
    main()

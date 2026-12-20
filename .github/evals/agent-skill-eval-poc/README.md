# agent-skill-eval and Harbor proof of concept

**Decision: reject agent-skill-eval 0.24.0 as a replacement for the behavioral
evaluation stack.** The native report makes paired outcomes visible, and the
runner can install a staged skill through Harbor. Two stock grading behaviors
break the observable contracts. Harbor sends combined agent logs to the prose
judge, and its JSON assertions accept booleans and floats as equal to integers.
The PoC also reproduced a successful regrade exit with no usable judgments.
No model inference ran, so skill effectiveness and semantic accuracy are
unmeasured. The [evidence notes](EVIDENCE.md) explain the gates and costs.

## Stage cases and run the offline checks

Use Linux x86-64, the repository's pinned APM 0.39.4, CPython 3.13.18 and uv.
The workflow uses the repository bootstrap's checksummed APM release. Choose
fresh absolute paths outside the checkout. Keep retained results in a private
workspace.

```bash
poc=.github/evals/agent-skill-eval-poc
uv venv --python 3.13.18 "$venv"
uv pip sync --python "$venv/bin/python" --only-binary :all: --require-hashes "$poc/requirements.lock"
uv pip check --python "$venv/bin/python"
bash "$poc/stage.sh" "$work" "$apm"
bash "$poc/run-offline.sh" "$work" "$venv"
# Requires disposable Docker with Compose. No provider credentials are used.
bash "$poc/check-runtime.sh" "$work" "$venv"
```

APM installs each checked-out skill in a disposable local Codex consumer.
Staging compares the complete installation against its source, then exports
only its verified `SKILL.md` and `references/` to a second disposable tree.
Harbor uploads that directory for the treatment. The no-skill job omits
`agents[].skills`. Keep both the APM consumer and the repository outside the
agent image. The Podman prior arm uses
`3d6c55e21aaa8d4c69b16c03a9c9d8a28bb124aa`, before #227. The case fixture is
byte-identical across both revisions. The Podman case keeps its prompt and
five requirements. The Pester case keeps its Python report and input schema.

To add a case, use the [native suite format](https://tardigrde.github.io/agent-skill-eval/evals/).
Use a stable case ID and stage only benign inputs at the paths named in the
prompt. Paths resolve from the staged suite directory. The `files/` prefix has
special normalization rules, so check the exported fixture tree and instruction.
Use structured assertions for files and values. Use prose for semantic
criteria and inspect `validate` output because some phrases route to
deterministic checks. Podman's reference output instructs the judge to assess
the final recommendation, including negation, contradiction and omission.
Keep expected outputs and tests out of the fixture tree. Keep
`force_skill_invocation: false` for natural discovery. Mark negative controls
`should_trigger: false`. To add a skill, stage its APM deployment and review
its exact runtime file inventory before passing that local directory to
`--skill`.

## Compare and interpret results

Stock `run --backend harbor --baseline` schedules with-skill and without-skill
jobs. Repeating it with the same suite and a second staged skill revision
under the same workspace and a new `--iteration` creates a revision comparison.
Use the same model, effort, runtime, fixtures, judge, concurrency, timeouts and
predeclared attempts. The runtime probe demonstrates the command with an
unreachable loopback endpoint. It checks startup, with zero usable results
expected. Its single attempt per arm serves a different purpose from a
behavioral comparison.

```bash
ase="$venv/bin/agent-skill-eval"
"$ase" report --workspace "$work/synthetic/podman-workspace" --format html --show-evidence
"$ase" compare --workspace "$work/synthetic/podman-workspace" 1 2 --format markdown
```

Open `reports/synthetic-paired-report.html`. Iteration 1 used the prior
staged bytes and iteration 2 used the current bytes. In each, the fake harness
has four of six full passes in each arm. The equal-case paired delta is zero,
with a win and a loss in the two positive cases. The negative control is a
separate tie. Expand **eval-synthetic-regression** to see the two with-skill
failures (0/1 each) alongside the two without-skill passes (1/1 each).
**eval-synthetic-win** shows the opposite. `synthetic-comparison.md` shows
different skill hashes and changed files with the same synthetic rates.
The fake harness chooses its output based on installation and a cue in the
prompt. Every report number here is synthetic, including its timing and token
counters.

Open `synthetic-incomplete-report.html` to see how one mocked pass and four
skips generate a 100% assertion rate and a 0% full-pass rate. The skipped rows
show missing judge evidence. Native HTML shows failed and skipped assertion
evidence and run-level counts. The task prompt, final answer or transcript,
and passing-assertion evidence require the suite and result files. Native
revision comparison emits text, Markdown or JSON. Open private live reports
locally if a future workflow is approved. The public PR job uploads only the
explicitly synthetic reports.

Assertion rate excludes skips. The headline arm rates average attempt rates.
Paired differences first average each arm's attempts within each matched case,
then weight each case equally. The full-pass metric requires every assertion.
Missing pairs and errors can reduce the primary denominator. The JSON benchmark
has per-case attempt counts and error-as-failure sensitivity fields. Confirm
complete counts against the planned runs before interpreting any percentage.
Use full passes divided by eligible attempts for an attempt-level absolute
difference. For example, 8/10 versus 5/10 is +30 percentage points.
The report's cost column covers agent estimates where recorded. It cannot
establish the judge bill or replace provider reconciliation.

## Future protected execution

A future job needs a manual dispatch from an approved revision on the default
branch and the existing `skill-benchmark` reviewer gate. Restrict the job to
one approved execution at a specific revision. Pin the complete dependency
environment, run from a fresh home, scope agent inference credentials to the
agent execution, and supply a different judge key only to host grading.
Disable credential persistence in checkout. Keep external publishing and raw
artifacts outside the job. Before attaching keys, verify the verifier sees
only the trial's evidence, its network is disconnected, and the agent's
inference endpoint is the only allowed egress. Resolve the final-answer and
JSON gates and independently bound all chargeable requests. Stock regrading
of the result directory still reads the combined Harbor output.

If those gates are resolved, the first fresh study would use Podman case 9
with each of no skill, current and prior, and pester-005 with and without
Pester. With three attempts per configuration that is 15 agent executions.
Stock two-iteration `--baseline` would repeat the Podman no-skill arm and
increase that to 18 executions, so predeclare which design is used.
Six Podman treatment trials plus three baseline trials would give 45 initial
judge operations at five assertions per trial, or 60 with the repeated
baseline. Disable Harbor trial retries, keep concurrency at one, and stop on
identity, evidence or isolation failure. See the [cost analysis](EVIDENCE.md)
before seeking separate approval. The behavioral PoC has no secret-bearing
trigger.

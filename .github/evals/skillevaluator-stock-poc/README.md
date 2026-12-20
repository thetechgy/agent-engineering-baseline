# Stock SkillEvaluator proof of concept

This PoC uses the released SkillEvaluator 1.5.0 command to qualify grading of
five saved answers to [Podman case 9](../../../.apm/skills/podman/evals/evals.json).
The [assessment suite](suite.json) keeps the answer bytes from
PRs #240 and #242 in synthetic ATIF files. Each has the same task and facts from the
[Quadlet fixture](../../../.apm/skills/podman/evals/files/postgres.container).
The answers are authored examples. The suite omits tool calls and skill-use
claims.

The label rationale in each suite case explains the expected decision against
the five requirements. The two complete answers must pass, including the
paraphrase. The reversal, omission and contradiction must fail. The
[policy](policy.json) sets coverage floors for all five frozen cases and
zero tolerated measured error rates at the requirement and aggregate
levels. Check the inventory of attempts and step verdicts separately. The 1.0 Behavior threshold
requires all five requirements. The 1.0 Overall threshold prevents a clean
deterministic dimension from compensating for a failed behavior in this
suite. These thresholds apply only to this PoC.

## Reproduce the offline checks

The [read-only pull request workflow](../../workflows/skillevaluator-stock-poc.yml)
verifies the published wheel and upstream lock by SHA-256 and installs the
base distribution with hash-locked dependencies. It runs the CLI with no
network or provider credentials. Use the same pinned environment and run from
the repository root.

```bash
suite=.github/evals/skillevaluator-stock-poc
skillevaluator --version
skillevaluator tier3 validate-grader "$suite" --check-suite \
  --qualification-policy "$suite/policy.json" --json
```

Exit 0 with `qualification.status: ready` confirms expected label coverage.
Scored coverage and rates are unavailable during preflight.

Use a new output directory outside the checkout to reproduce the incomplete
selection control. The policy makes this a preflight failure before grading.

```bash
skillevaluator tier3 validate-grader "$suite" --case answer-01 \
  --qualification-policy "$suite/policy.json" \
  --output "$OUTPUT_ROOT/incomplete-selection"
```

Expect exit 1 and a native `grader-validation.json` with
`execution_status: not_run`, `attempts: []`, and an
`insufficient_evidence` qualification decision. The workflow's
`skillevaluator-stock-native-receipts` artifact includes this JSON, the
terminal output and the five-case preflight receipt. Open
`SYNTHETIC-report/full.html` to see the with-skill and baseline results from
NVIDIA's bundled browser test inputs. Those synthetic trials are separate
from the five saved Podman answers.

## Read an evaluated report

A covered grading run requires the locked Tier 3 extra and a judge endpoint.
The native grader qualification report includes a console summary,
`grader-validation.json`, and per-attempt observations, rewards and judge
attempts. Compare the five numbered verdicts and their reasons with the saved
answer and the label rationale. Unjudgeable observations and missing coverage
are decision inputs even when there are zero reported false passes.

Both real runs used a disposable Ollama runtime with an isolated loopback-only
network namespace, no inherited environment and verified local-only model
files. With that boundary already in place, the exact evaluator invocation was:

```bash
suite=.github/evals/skillevaluator-stock-poc
judge_model=qwen3:4b-instruct-2507-q4_K_M
SKILL_EVAL_LLM_PROVIDER=openai-compatible \
SKILL_EVAL_LLM_BASE_URL=http://127.0.0.1:11434/v1 \
SKILL_EVAL_LLM_API_KEY=local-fixture \
SKILL_EVAL_LLM_MODEL="$judge_model" \
LLM_JUDGE_RETRY_POLICY=strict \
LLM_JUDGE_FALLBACK_POLICY=replace \
SKILL_EVAL_LLM_MAX_RETRIES=0 \
PYTHON_DOTENV_DISABLED=1 LITELLM_LOCAL_MODEL_COST_MAP=True \
  skillevaluator tier3 validate-grader "$suite" --qualification-policy "$suite/policy.json" \
  --repeats 2 --concurrency 1 --timeout 90 --output "$OUTPUT_ROOT/evaluated"
```

Use `qwen2.5:1.5b-instruct-q4_K_M` and a separate output directory to
reproduce the other profile. Both tested models failed qualification.
Treat the report as a diagnostic and
inspect exact attempt and step coverage before using any future result.

The native workspace check `file_exists` is unavailable in this retained
trajectory suite. Check [the evidence record](EVIDENCE.md) for the workspace
artifact and paired reporting assessment.

[Upstream grader validation at the reviewed release](https://github.com/NVIDIA/SkillEvaluator/blob/29deb79c358789b415f474922db81139fb5b1f3e/docs/grader-validation.mdx)

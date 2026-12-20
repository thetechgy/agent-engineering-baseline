# Native skill evaluation proof of concept

**Decision: reject skill-up v0.17.0 as a replacement for the current behavioral stack.**
The native reports make a grading problem easy to see. The available deterministic
checks miss meaning in this review task, and the released Docker adapter cannot
enforce the required credential, egress and spend boundary for a live trial.
Keep the Podman skill unchanged on this evidence. The PoC measures setup and
grading behavior. Skill effectiveness remains unmeasured.

## Run the credential-free checks

On Linux x86-64, use the repository's pinned APM 0.39.4 and the
[skill-up v0.17.0 release](https://github.com/alibaba/skill-up/releases/tag/v0.17.0).
The [PoC workflow](../../workflows/native-skill-eval-poc.yml) contains the exact
download, checksum and GitHub attestation commands. It also builds a disposable
image for the reference Codex CLI 0.173.0 from its checksummed release and a
digest-pinned Linux base. The stock CLI sees one single-turn Podman review case
with `gpt-6.2-sol` selected and `model_reasoning_effort = "high"` in the isolated
Codex configuration. Provider acceptance of those settings requires a live test.

From the repository root, pass absolute paths and choose a fresh output directory
outside the checkout. For retained output, use a persistent directory you control.

```bash
bash .github/evals/poc/verify.sh "$work" "$apm" "$skill_up"
```

APM installs the exact current and historical local source directories into fresh
Codex consumers. The prior tree comes from
`3d6c55e21aaa8d4c69b16c03a9c9d8a28bb124aa`, before the target discovery update.
Both inventories are checked against their sources. Case 9's fixture is copied
byte for byte and is identical in the prior revision. The ordinary APM deployment
includes `evals/`. skill-up reads the staged directory using `local_path` and
installs the allowed files under `.agents/skills/podman` in its runtime. The
offline check deliberately requests `evals/**` and checks that skill-up still
excludes it. Only the benign `postgres.container` is copied to the prompt's
`evals/files/` input path. No PostgreSQL service is started.

The workflow exercises four fresh, network-disabled Docker containers with no
credentials or mounts. The extra control tests omission of the `skills` key
alongside the explicit empty list. This is a Codex startup and discovery check.
Codex's prompt-input diagnostic can confirm that the skill is listed in the
context. A listing cannot show that Codex opened the file, applied its guidance,
or benefited from it. The expected startup attempts have no task answer.

## Add a case or compare revisions

Define a case in the native format used by [case.json](case.json) and add its path
to `cases.files` in [eval.json](evals/eval.json). Give each case a stable ID,
a task, the smallest fixture and assertions for observable outcomes. Stage the new
case and fixture in the same scratch layout in the verification step. Keep answer
keys and grading data outside the supplied fixture. The diagnostic script's five
fixed responses apply to case 9 only. Test new rules with `debug judge` using
both a correct paraphrase and an answer that contains the expected words while
recommending the opposite action.

The verification command writes the three study configurations and an omission control under
`$work/evals`. Each uses the same case, agent settings and runtime. To select
another historical or candidate revision, stage that revision into another fresh
APM consumer and change only `skills[0].path` in its config. Use `skills: []` for
the control. The stock `--baseline --dry-run --iteration 3` plans six case
executions. It neither executes them nor bounds inference requests. In an
actual `--baseline` run, the agent environment exposes `SKILL_UP_VARIANT`. Use
separate runs to keep the variable identical. All standalone configs are
internally labeled `with_skill`, so label actual inputs in the offline comparison.

With admitted results from equivalent completed runs, compare one attempt per
input. Open the output HTML locally. Keep attempt numbers explicit and tally
valid passes and denominators per arm when repeating. The tool writes separate
iteration directories and prints an iteration summary. It does not produce a
single uncertainty estimate or a repeated-attempt revision comparison.

```bash
skill-up compare no-skill/result.json prior/result.json current/result.json \
  --format html --output comparison.html \
  --baseline-label 'No skill' --candidate-label 'Prior' --candidate-label 'Current'
```

Before comparing, check that prompt, fixture, model, effective runtime and
assertions match, and inspect every case status. Comparison aligns primary results
by ID and prefers `with_skill` in paired files. It treats some transitions from
errors or skips as fixes and some transitions into them as regressions. A
missing or failed execution is inconclusive. The run exit status alone can miss
baseline errors. Use case passes / valid cases for each arm and subtract the two
rates in percentage points. Keep assertion counts separate. Use the case viewer
for failures and the recorded token/time data as execution observations. Tokens
and durations alone cannot establish charges.

## Open the native report

Open `$work/synthetic/comparison.html` and choose **Comparison**. The input
labels and case ID begin with **SYNTHETIC**. The case matrix shows incomplete at
0/1 and complete at 1/1, so the native view reports +100 percentage points and one
fix. Select complete and contradictory to see both at 1/1 despite opposite
recommendations. Select **SYNTHETIC incomplete** in **Run details** and expand
**Formal Grades** in the case to see the failed restore-and-ownership rule. The native debug reports show regex evidence.
They omit the original prompt and full response, which are available in
[case.json](case.json) and [responses.json](responses.json). The 1,000 ms debug
duration is a placeholder. No inference ran.

| Synthetic response | Rules passed | Case verdict | Review outcome |
| --- | ---: | --- | --- |
| Complete | 5/5 | Pass | Meets all five requirements |
| Reversed | 2/5 | Fail | Matches some rules in negated text |
| Incomplete | 4/5 | Fail | Omits restore and ownership |
| Contradictory | 5/5 | Pass | Incorrectly approves the design |
| Paraphrase | 0/5 | Fail | Meets all five requirements in different words |

The rules detect textual signals for live-copy rejection, a backup method,
restore and ownership, port privacy and startup versus readiness. They do not
prove a snapshot meets PostgreSQL consistency requirements, a restore plan is
valid, or a recommendation is endorsed in context. The existing skill already
tells the agent to use consistent backup and test restores with correct
ownership. The demonstrated maintenance decision is to preserve that guidance
and treat this case's semantics as a human review requirement. A future native
judge should be qualified against these controls before relying on its verdicts.

## Protection, cost and adoption

This PR has a single pull-request workflow with read-only checkout, zero
inference, and no artifact upload. Keep generated reports local. A live report
may include prompts, raw sessions, environment context and artifacts. Any live
trial would require a reviewed private destination and a separate manual job
approved through `skill-benchmark`; a new dispatch workflow normally must exist
on the default branch. Existing protected jobs select the production evaluator
and cannot dispatch this PoC. No secret-bearing entry point is installed here.
[GitHub dispatch requirements](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)

skill-up's Docker adapter copies inputs without bind mounts, but turns off
Codex's inner sandbox and may pass the inference key in the container environment
and host Docker CLI arguments. Stock Docker mode offers disconnected networking
or default Docker networking, and no native egress allowlist or resource limits.
The PoC preloads the verified Codex binary and helpers with networking disabled.
Stock fallback installation would otherwise use an nvm installer, a Node major
version selection and npm. The compiled evaluator includes transitive Go
dependencies, API clients and telemetry exporters. The PoC starts skill-up
with a clean environment and private home.
[Docker runtime](https://github.com/alibaba/skill-up/blob/v0.17.0/internal/runtime/docker.go)
[Codex adapter](https://github.com/alibaba/skill-up/blob/v0.17.0/internal/agent/codex.go)
[Go dependencies](https://github.com/alibaba/skill-up/blob/v0.17.0/go.mod)

skill-up is Apache-2.0 with no required hosted evaluator. GitHub-hosted execution
uses Actions minutes, and standard hosted runners are free for public
repositories. Agent API usage is separate from a ChatGPT subscription. Standard
GPT-6.2 Sol short-context pricing is $2 per million input tokens, $0.10 cached
input and $10 output. Cache writes and longer contexts have different rates.
A native model judge adds its own inference costs and was excluded. There were
no model or judge charges for the PoC.
[GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
[OpenAI model prices](https://developers.openai.com/api/docs/models/gpt-6.2-sol)

The existing environment requires a reviewer, but an approval and a timeout do
not cap model charges. skill-up has no per-request spend authorization and the
provider documents accounting delays even for monthly hard limits. No attempt
count qualifies for the $5 live ceiling. Revisit a live test only with a reviewed
path that bounds every request before execution, contains the credential and
keeps reports private. Use the original one-case pilot to judge feasibility,
with a broader matched suite needed to assess skill effectiveness.
[OpenAI spend enforcement](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform)

The released skill-up CLI was the smallest candidate with native Codex,
local skills, standalone HTML and offline comparisons. Its bundled Action
image lags the CLI. Stock SkillEvaluator 1.5.0 has stronger comparison
eligibility checks, but stages this fixture under `input/` while the unchanged
prompt names `evals/files/`, and uses Codex 0.161.0. Harbor 0.30.0 provides trial
execution and verifiers but leaves this prose rubric to a verifier we would
maintain. Inspect AI 0.3.298 and Promptfoo 0.128.0 have native reporting, but
the APM staging, matched native CLI isolation and prose grading do not come
together as a stock workflow in the reviewed release paths. This PoC implements
only skill-up.
[SkillEvaluator release](https://github.com/NVIDIA/SkillEvaluator/releases/tag/v1.5.0)
[Harbor release](https://github.com/harbor-framework/harbor/releases/tag/v0.30.0)
[Inspect AI release](https://github.com/UKGovernmentBEIS/inspect_ai/releases/tag/0.3.298)
[Promptfoo release](https://github.com/promptfoo/promptfoo/releases/tag/0.128.0)

Keep static/security checks, runtime qualification, production behavioral
grading and protected paid evaluation independent. Preserve the historical
benchmark records and ledger. A future qualified evaluator might replace
behavioral orchestration and report rendering. This evidence supports no
retirement today. Linux Docker Codex is the tested path. Native Windows and
GitHub Copilot CLI execution were outside this PoC. Single-run HTML can fetch
Google Fonts and includes a feedback API path. The native comparison is the
self-contained offline view. Pester, its typed artifact
checks and every other skill remain unmeasured.

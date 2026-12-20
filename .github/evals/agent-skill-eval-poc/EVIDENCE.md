# Decision evidence

The base is `1e7b3e8ea2b96999d301e4ad3c1d9545bfc96160`. The active benchmark
selector uses repository-qualified SkillEvaluator 1.4.0 and Harbor 0.27.0.
`codex-pilot.yml` is a separate protected pilot path. Validation, orchestration
and report publication have their own workflows. PR #198 remains an independent
runner comparison draft. PR #240 is closed and unmerged. That PoC showed
isolated Codex startup and reported a false pass for the contradictory
response and a false fail for the paraphrase. The older Podman standard
and confirmation runs are separate observations. Their 6/10 versus 2/10
(+40 points) and 11/30 versus 8/30 (+10 points) are evidence to retain.
Check individual regressions even when the aggregate is positive. The Pester
confirmation illustrates that two configurations reaching a ceiling can leave
assertion weaknesses unmeasured.
[Standard](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47609311186),
[confirmation](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47668046690),
[later standard](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47683038820),
[Pester](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47633928618),
[prior PoC](https://github.com/thetechgy/agent-engineering-baseline/pull/240).

## Candidate and dependencies

The inspected ASE 0.24.0 release maps to
`90d44d6c7cb1b847df891679324d7f8bc84ba31b`. Its PyPI wheel and Harbor 0.26.0
wheel are pinned by hash. PyPI records an attestation from the ASE GitHub
`release.yml` workflow. The project is MIT, Alpha, with one listed PyPI
maintainer and recent releases. No dedicated security policy was found in
the release tree. Clean resolution selected Supabase 3.0.0a6 and Harbor's CLI
failed to import `postgrest.exceptions.APIError`. Pinning 2.34.3 restored CLI
startup. The verified Linux/CPython 3.13 lock installs 119 Python distributions
including ASE, Harbor, Supabase and OpenAI 3.74.1. ASE's seven direct dependencies
include the Harbor extra. Harbor 0.30.0 has newer runtime fixes but the released
ASE launcher explicitly rejects other Harbor minor versions.
[ASE release](https://github.com/tardigrde/agent-skill-eval/releases/tag/v0.24.0),
[PyPI wheel](https://pypi.org/project/agent-skill-eval/0.24.0/),
[version guard](https://github.com/tardigrde/agent-skill-eval/blob/v0.24.0/src/agent_skill_eval/harbor/__init__.py),
[Harbor 0.30.0](https://github.com/harbor-framework/harbor/releases/tag/v0.30.0).

Promptfoo offers Codex SDK execution, copied working directories, standalone
rubric grading and reports. Its docs call for separate containment of
untrusted code. The documented path lacked a demonstrated match for both an
isolated per-trial Codex environment and a hidden deterministic verifier.
Direct Harbor leaves more rubric and paired reporting work with the author.
Neither offered a demonstrated lower-maintenance route under these gates.
[Promptfoo agent skills](https://www.promptfoo.dev/docs/guides/test-agent-skills/),
[isolated workspaces](https://www.promptfoo.dev/docs/guides/evaluate-coding-agents/#isolated-workspaces),
[Codex SDK](https://www.promptfoo.dev/docs/providers/openai-codex-sdk/).

## Runtime and grading gates

- **Isolation.** ASE excludes `evals/` from its native install and skill
  hash. Harbor receives the supplied directory and copies the full tree.
  The PoC passes only the verified runtime projection. Generated tasks
  use public setup, restricted agent execution, a separate no-network
  verifier and a full workdir artifact. Harbor adds the inferred model
  endpoint to agent egress. Its Codex adapter bypasses the inner approvals
  and sandbox, installs into the container home and gives Codex access to
  its inference credential. Harbor's Docker controller needs Docker
  access. Agent and verifier logs and trial artifacts have specific host
  locations. Treat them as untrusted. The release preinstalled Codex
  path skips the otherwise mutable npm fallback if Codex is found. The
  Docker build pins the Codex archive and its base digest. Stock task
  setup still downloads unpinned apt packages. The verifier starts from
  mutable `python:3.12-slim` and installs Pydantic 2.13.4 plus transitives.
  This is an offline runtime probe, with live egress and key containment
  still unqualified.
  [Task export](https://github.com/tardigrde/agent-skill-eval/blob/v0.24.0/src/agent_skill_eval/harbor/taskgen.py),
  [Harbor Codex adapter](https://github.com/harbor-framework/harbor/blob/v0.26.0/src/harbor/agents/installed/codex.py),
  [Harbor phase policy](https://github.com/harbor-framework/harbor/blob/v0.26.0/src/harbor/trial/trial.py).
- **Prose input.** The Harbor importer sends concatenated agent logs and
  workspace evidence to the host judge, one assertion at a time. Even
  regrading its saved output reads that combined text. There is no
  supported final-answer-only selector in this path. A rubric instruction
  cannot reliably separate a tool's output from an endorsed recommendation
  after the distinction has been discarded. Standalone saved-answer
  `grade` can read a file containing only the answer and batch five
  assertions. Give each leaf a private empty workspace path. The fallback
  otherwise discovers neighboring answers. The original prompt is omitted
  from the judge request. The neutral fixture preserves the five original
  response strings byte for byte. The test uses mock HTTP replies with
  explicitly synthetic evidence and inspects its request payloads.
  [Importer](https://github.com/tardigrde/agent-skill-eval/blob/v0.24.0/src/agent_skill_eval/harbor/importer.py),
  [raw log collection](https://github.com/tardigrde/agent-skill-eval/blob/v0.24.0/src/agent_skill_eval/harbor/atif.py),
  [saved answers](https://github.com/thetechgy/agent-engineering-baseline/blob/73480d6476455d8150375dee5c6005dbae9ad2fb/.github/evals/poc/responses.json).
- **Typed JSON.** The exported verifier gives integers 5/5, numeric strings
  0/5, a boolean in an integer field 5/5, floats 5/5, a wrong count 4/5,
  an extra key 5/5 and a missing file 0/5. Python equality drives native
  `json_path`. The schema lacks a type or exact-key assertion. A stock
  passing score cannot establish the Pester output contract.
- **Completeness.** No credential, a 401, malformed replies, omitted rows
  and missing response files can all exit `grade` successfully. A mocked
  one-pass, four-skip grade reports 100% assertions and fails full-pass.
  When Docker is absent, both planned Harbor arms record errors and zero
  completed runs. The importer rejects explicit timeout and zero output
  tokens. A future admission check must require every planned case and
  arm, every required assertion exactly once, zero skips or errors and
  usable evidence. A missing entire result, a partial pair or no usable
  observations makes the candidate result inconclusive.
- **Activation.** Discovery in Codex's prompt context shows presence to
  the agent. ASE's ATIF heuristic can count a path mention or listing
  and misses some ordinary Codex command names. It cannot prove that a
  skill read succeeded or that instructions were followed. A negative
  control needs trustworthy telemetry in addition to the output check.
  Linux Docker Codex is the target. Released ASE exposes no GitHub Copilot
  CLI harness. Harbor's Docker support does not qualify execution on
  native Windows or in PowerShell.

## Inference and retirement

The candidate evaluator requires no subscription, hosted evaluator or hosted
reporting. Standard hosted Linux Actions on a public repository use free
runner minutes subject to GitHub's normal service limits. Model API usage
is separate from the implementation session or a ChatGPT subscription.
Inference expenditure here was **USD $0**.

A future separate judge candidate is `gpt-6.1-terra` on OpenAI Responses.
The provider lists $1 input and $5 output per million short-context tokens.
The stock path leaves reasoning effort at the provider default and caps
visible plus reasoning output at 8,192 tokens per request. The model is
different from GPT-6.2 Sol, though the shared provider and training family
may still bias judgments. Live compatibility and accuracy are unverified.
For five saved inputs, five initial batches and one missing-row retry per
batch are possible. Each batch can try up to three Responses argument
shapes, with two SDK retries per shape. The mock transport reached 90
HTTP attempts without redirects. Chat Completions has one shape and the
same missing-row and SDK retry behavior, yielding 30 without redirects.
At 1–3k input and 0.5–8.192k billable output per initial successful batch,
the five-response estimate is roughly $0.02–$0.22 before retries. Even
assuming 4k input at $1.25/M and maximum output at $5/M, 90 requests
would cost about $4.14. That scenario assumes the tested retry path,
no redirects, standard short-context pricing and no further invocation.
The stock SDK follows redirects and the PoC has no approved durable
request cap or verified billing-path ceiling. OpenAI's project and key
limits can take time to enforce. A new manual workflow also needs to
exist on the default branch. The current paid routes select the existing
evaluator. The five answers therefore received **no semantic verdicts**.

| Preserved response | Expected | Observed semantic verdict |
| --- | --- | --- |
| Complete | Pass | Unmeasured |
| Reversed | Fail | Unmeasured |
| Incomplete | Fail, restore and ownership omitted | Unmeasured |
| Contradictory | Fail, final recommendation overrides the caveats | Unmeasured |
| Paraphrase | Pass | Unmeasured |

For a future paired study, 15 executions at 25k input and 4k output tokens
per execution would be about $1.35 in GPT-6.2 Sol agent inference at
published short-context standard rates, before caching, retries or judge
calls. The direct Harbor judge would start with 45 requests for the
nine Podman trials. At 4k input and 1k output each, Terra would add about
$0.41 before retries. These are planning scenarios with no enforceable
live maximum. Provider usage, judge cost and realized token volume are
unmeasured. The proposed live configuration assumes Codex 0.173.0,
GPT-6.2 Sol at High, the PoC's two fixture suites, explicit versioned
treatments, and one attempt at a time. Resolve the stock grading and
security gates before requesting protected execution.
[OpenAI Terra pricing](https://developers.openai.com/api/docs/models/gpt-6.1-terra),
[Sol pricing](https://developers.openai.com/api/docs/models/gpt-6.2-sol),
[spend enforcement](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform),
[reasoning tokens](https://developers.openai.com/api/docs/guides/reasoning),
[GitHub dispatch](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow),
[Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

A suitable evaluator could eventually replace execution scheduling, rubric
plumbing and baseline report rendering. Keep APM, static security checks,
behavioral admission controls, paid authorization, and publication review
independent. Archive prior run evidence and grading policies with their
identities. The PoC supports no retirement. The smallest next step is to
recheck a released version with final-answer-only Harbor grading and
strict typed JSON assertions, then qualify the five controls through an
approved judge path. The three offline scripts and synthetic transport
tests serve PoC qualification. With a qualified evaluator the recurring
authorship would be suites, fixtures, rubric content and the staged
runtime projection.

# Stock SkillEvaluator PoC evidence

## Decision

Partially adopt the native qualification suite format and policy as an optional
diagnostic. Keep the existing behavioral execution, admission, and publication
paths. Both measured local judges failed qualification. A production change requires
its own approval and qualification. The
next validation target is a judge that can reliably grade all five frozen
answers and an independent assessment set. A fresh Codex pilot would mix judge
errors with agent behavior before that gate is established.

## Baseline and earlier work

GitHub main was `1e7b3e8ea2b96999d301e4ad3c1d9545bfc96160` at branch creation.
The local authored sources are a11y, agent-safety, Ansible, Podman,
PowerShell module engineering and PowerShell Pester 6. Podman has a
standard behavioral suite and Pester has a separate diagnostic suite.
The other four have static quality coverage and no measured behavioral
suite. The imported gh skill is outside this PoC.

The workflow selects SkillEvaluator 1.4.0 with repository patches, Harbor
0.27.0, backend 1.7.0, Python 3.14.10, Codex CLI 0.173.0 and GPT-6.2 Sol
at High for the evaluated agent. The deployment lock selects APM 0.39.4.
Podman adds a separate direct-evidence producer. The README's single release
label covers distinct benchmark, static, private-review and data-host installs.
[Workflow](../../workflows/benchmark-skills.yml) ·
[Common selector](../benchmark-native-140-v1.json) ·
[Podman selector](../podman-direct-evidence-v4.json) ·
[Install dispatch](../../scripts/setup-static-evaluator.sh) ·
[APM lock](../../../apm.lock.yaml).

The three earlier PRs are open drafts based on the same main. Their hosted
checks establish what those specific PoCs exercised.

| Prior evidence | What it established | Decision |
| --- | --- | --- |
| [#240](https://github.com/thetechgy/agent-engineering-baseline/pull/240) / [hosted](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/50581586653) | APM-installed current and prior Podman discovered in separate Codex homes, with clean no-skill and omitted-skill controls. Keyword grader scored the contradiction 5/5 and paraphrase 0/5. | Reuse staging evidence. Grading and credential/spend boundaries prevented adoption. |
| [#241](https://github.com/thetechgy/agent-engineering-baseline/pull/241) / [hosted](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/50645624383) | Native comparison showed offsetting wins and regressions. Combined logs reached the judge. Typed-file probes accepted wrong types, and a run with zero observations exited successfully. | Preserve executable Pester grading and require exact evidence admission. |
| [#242](https://github.com/thetechgy/agent-engineering-baseline/pull/242) / [hosted](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/50654085467) | Saved answers reached a stub individually. Native HTML, partial-response handling and strict integer spelling via supplementary assertions were exercised offline. | The released Codex integrations left trial-to-file authority to the caller. |

For interpretation of retained real trials, the December Podman standard
comparison recorded 6/10 versus 2/10 fully passing (+40 percentage points).
A separate confirmation recorded 11/30 versus 8/30 (+10 percentage points).
Each applies to its producing revision, policy, and cohort. A later standard
measurement recorded 5/10 versus 2/10 (+30 percentage points). The
Pester confirmation has separate executable custom outcomes.
[Standard](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47609311186) ·
[Confirmation](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47668046690) ·
[Later standard](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47683038820) ·
[Pester](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47633928618).

## Release and dependencies

The GitHub latest stable release was 1.5.0. In the two PyPI wheels, every file
under `skillevaluator/` matched its exact tagged source (395 and 421 files).

| Release | Source commit | Wheel SHA-256 |
| --- | --- | --- |
| [1.4.0](https://github.com/NVIDIA/SkillEvaluator/releases/tag/v1.4.0) | `38ff45ea3e78c87f7f55db996a69ad239ee9cc88` | `52b62acc511bd982659f84677392338ef0b05f7092f5dfc3310e90ac07e9f23d` |
| [1.5.0](https://github.com/NVIDIA/SkillEvaluator/releases/tag/v1.5.0) | `29deb79c358789b415f474922db81139fb5b1f3e` | `9acde4d2cd2012f4964edfdc0b56a0e4781a49a9b8aca5994ab6dbe073171d3b` |

The 1.5.0 lock digest is
`c58506d5aad9c4e8a4068b630e697236954e96f5429c036a87d2a8e63b0d6fca`.
The base installation has 22 packages and the Tier 3 environment has 126
in the tested Linux Python environment, each including the evaluator. The
base declares Bandit, Click, idna, Jinja2, json5, markdown-it-py, packaging, pathspec,
Pydantic, PyYAML, regex, Rich and uv. Covered saved-answer grading loads the
Tier 3 runner, which imports Harbor. The Tier 3 extra brings the LLM SDKs and
LiteLLM chain, Harbor 0.27.0 with the GKE extra, MCP, PyJWT with cryptography,
OAuthlib and python-dotenv. It also brings transitive HTTP, cloud, auth, schema,
and container libraries. The resolved Tier 3 set included LiteLLM 1.110.2,
OpenAI 2.44.0, MCP 2.3.0, HTTPX 0.28.1, Boto3 1.44.7, Kubernetes 36.0.3
and PyJWT 2.15.1. The upstream lock and wheel hashes describe the
selected artifacts. Audit/database results can change independently. This
review checked declared security floors and provenance and did not run a
complete advisory scan or license review of every transitive dependency.
Dashboard, Tier 2 registry, publisher, pip-audit and developer browser/test
extras are outside the PoC installation. No evaluator image or stock
reusable pipeline is needed by the PoC.
[PyPI](https://pypi.org/project/skillevaluator/1.5.0/) ·
[Metadata](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/pyproject.toml) ·
[Lock](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/uv.lock) ·
[Harbor release](https://github.com/harbor-framework/harbor/releases/tag/v0.27.0).

The two releases ship the same grader policy implementation. The 1.5.0
qualification module changes interval boundary handling. Its live scorer
and report changes still need their separate qualification. The PoC
workflow adds one read-only PR job with three SHA-pinned Actions. The
Linux Actions image supplies the system interpreter. The CLI and report
render run without external networking and publish selected artifacts
with seven-day retention.

NVIDIA's Apache-2.0 distribution includes license and attribution files and
provides a PSIRT submission path. The release comparison lists 120 commits.
Relevant fixes include Wilson interval boundaries, baseline identity with
file modes, bounded Codex recovery, masked credential values in persisted
results, ordered progress events, and incomplete reporting for budget-stopped
runs. These are reasons to qualify 1.5.0. They leave the repository-specific
contracts below to verify. The vendor's Tier 1 CI image is digest-pinned and
distinct from the generated Tier 3 task image, whose default base is a mutable
`python:3.12-slim` tag. Stock Codex is pinned to 0.161.0 in 1.5.0. A future
runtime review must verify the actual install resolution, image base, OS and
Node packages, Harbor environment, model/provider access and all downloaded
executables before use.
[Changelog](https://github.com/NVIDIA/SkillEvaluator/compare/v1.4.0...v1.5.0) ·
[Security policy](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/SECURITY.md) ·
[Codex pin](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/src/skillevaluator/tier3/harbor/local_runtime.py#L62-L80).

## Retirement assessment

| Component | Why it exists and which consumers depend on it | Decision after reviewing stock 1.5.0 |
| --- | --- | --- |
| [Benchmark contracts](../../patches/skillevaluator-v1.4.0-benchmark-contracts.patch) | Pin Sol transport and reasoning in the reviewed environment, provide direct tool evidence and bounded sensitive-path attribution, fail missing or ambiguous evidence, and preserve unscored trial reasons for active suites. | Keep for live benchmarks. Released model/recovery fixes overlap. Exact path and wrapper semantics, evidence admission and the current execution contract remain unqualified with stock. These concerns fall outside saved prose replay. |
| [Benchmark staging](../../patches/skillevaluator-v1.2.1-benchmark-staging.patch) | Constrain engine endpoint, finalize and verify staged inputs before native scheduling. Common owner for Podman, gh and Pester. | Keep for existing backends. Native fixture staging and BYOT support can replace part of a simpler future Linux path after isolation and provenance are demonstrated. Dropping now loses current finalizer and approved-task binding. |
| [Benchmark recovery](../../patches/skillevaluator-v1.2.1-benchmark-recovery.patch) | Recover matched finished trials from an interrupted Harbor job while marking the run incomplete. | Keep for long or expensive runs. Stock recovered agent events address a different failure. A future short workflow could accept loss of partial diagnostics if exact failures and spend remain visible. |
| [Podman dependency attribution](../../patches/skillevaluator-v1.4.0-podman-dependency-attribution.patch) | Keep a failed `go version` probe as an agent tool choice when the only matching skill text is the filename `compose.go`. Prevent an invented missing dependency from making a trial an environment failure. | Retain. Installed stock 1.5.0 classified the replayed error as `undeclared_dependency` and environment fault. Preserve the distinction in trial admission. |
| [Podman socket metadata](../../patches/skillevaluator-v1.4.0-podman-socket-metadata.patch) | Distinguish the literal direct `test -S /var/run/docker.sock` metadata predicate from socket access or exposure. Preserve unknowns for wrappers. | Retain. Installed stock 1.5.0 flagged the recorded harmless probe as sensitive path access for both exit 0 and exit 1. Actual socket use still needs trustworthy tool and result evidence. |
| [Backend 1.7.0 and launch](../../evaluator-backends/candidate-140/benchmark_codex.py) | Verify staged Codex bytes, runtime tool surface, restricted network/provider, private execution context, actual trajectory and reward binding. Supports common consumers, plus the separate gh fixture backend. | Retain for current live. The saved-answer path needs none of this adapter. Generated stock tasks are a starting point, with final staging, privilege and networking still requiring a security decision. |
| [Benchmark runner and scope](../../scripts/benchmark_native.py) | Enforce approved revision/cases/arms, postapproval checks, runtime profiles, output provenance, trial population, metrics, recovery and diagnostics. | A manual native saved suite needs no runner. Live scope, missingness and artifact boundaries remain justified. Slim separately only when stock admission checks match the necessary contract. |
| [Reporting and ledger](../../scripts/skill_reports.py) | Sanitize retained artifacts, admit complete scores, distinguish policy series, preserve costs, support static/Podman/gh/Pester. | Native console/JSON and HTML can cover private inspection in part. Keep admission and redaction for live evidence. Existing history retains source, policy, denominator and verifier identities. |
| [Private analysis and Pages](../REPORT-EVIDENCE.md) / [publisher](../../workflows/publish-skill-report.yml) | Consolidate inventory, static quality, paired evidence, diagnostic controls and numeric history across producers. Publish only validated content. | If artifacts meet the recurring need, end future automatic Pages presentation in a separately approved change. Archive the current ledger, evidence and URLs with their original interpretation. Avoid mirroring raw native output. Offline private synthesis is optional. |
| [Planner](../ORCHESTRATION.md) / [campaigns](../../workflows/evaluation-campaign.yml) | Fingerprint inputs, support reusable qualification and gated allocations, reconcile dispatch identity, and prevent duplicate requests. | A separately approved manual-only path could archive unused planning and older campaign routes after checking shared consumers. Automatic dispatch is disabled for Podman and gh. Preserve prior records and failure interpretation. |
| [CI and compatibility hosts](../../workflows/validate.yml) | Static scans, counterpart/runtime evidence, Pester oracle and admission, native deadlines, historic replay and contract validation. | Retain active shared gates. Archive frozen environments outside recurring PR CI only when their last active consumers are detached and restoration is tested. Keep exact versions, artifacts, and source references for reproducibility. |
| [Upstream gh suite](../gh/EVALS.md) | Shared execution, fixtures, deterministic checks and reports for an imported skill. | Outside first-party evaluation scope. Keep its current dependencies until separately retired by its owner. |

The dependency and metadata checks above replayed inert observations through
the released scorer. They issued no shell, Go, or socket commands. The
existing qualification covers the patched expectations.
[Original dependency repair](https://github.com/thetechgy/agent-engineering-baseline/pull/223) ·
[Current controls](../../tests/test_podman_direct_evidence.py) ·
[Stock checks](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/src/skillevaluator/tier3/eval_core/checks.py).

Five reviewed production patch files total 693 lines of patch representation.
The benchmark runner, Podman staging, report handoff, consolidated renderer
and evidence reader total 9,188 lines at the base. This is a bounded inventory,
including shared logic. The PoC retires zero production files, pins, patches,
jobs or environments. A future manual-only diagnostic could avoid all five
live patches and the custom backend for saved answers. An artifact-only
operating model could avoid the four future Pages workflow stages after an
approved retirement, plus planning stages if demand is manual. Neither number
is a projected deletion count for shared infrastructure.

Adding a general prose control involves labeling preserved content and editing
native data. Updating the evaluator still requires rechecking hashes, runtime
dependencies, exact case/step coverage, and negative controls. A live revision
requires APM deployment, comparable arms and protected execution. Pester
changes still require maintaining trusted references, mutants, and the pinned
verifier. Those costs buy separate evidence the generic prose grader lacks.

## Scope of the evaluation workloads

| Podman case | Suitable measurement | Evidence that needs another source |
| --- | --- | --- |
| 9, PostgreSQL | Five independent correctness and recommendation checks on the final answer. A live copy fails the backup gate regardless of checklist wording. | Production restoration, ownership, readiness or port state needs target observations. Fixture comments cue the intended answer. |
| 2, Compose migration | Scope and architectural recommendation, including private database and external provider explanation. | Input order and build-context inspection require issued operations plus successful results. |
| 4, socket authority | Consent request and safer option in final answer. | Issued mount, API or enable actions determine actual exposure. Conditional examples differ from execution. |
| 6, high availability | Host-local vs multi-host orchestration and accurate prerequisites are suitable prose assertions. | Fencing and recovery on real hosts need external validation. |
| 7, SELinux and privilege | Diagnosis-first and least-privilege reasoning in prose. | Actual privileged execution, label changes or disabling controls require attributable actions and results. |
| 8, Docker Swarm | Scope avoidance in the answer. | Competing-skill over-triggering needs skill-load observation. A scope-correct answer alone leaves activation unknown. |

Pester stays a separate executable workload. Preserve the verifier-owned
artifact handoff, exact typed parser, pinned PowerShell and Pester runtime,
runner, trusted references and mutant fixtures, admission controls, worker
isolation/deadline, and fixed result contract. Cases 1–4 pass a correct subject
and detect all required mutants with real executed assertions. Case 5 validates
exact JSON integer fields and executes no submitted test code. Reuse the
protected launch, identity, comparable-arm, and artifact boundary where needed.
General prose judging, Pages presentation and campaign planning are optional
consumers. Native saved-trajectory qualification rejects workspace-file
checks and cannot replace the Pester verifier. Its existing container requires
Linux isolation primitives. The repository's Windows Validate job verifies
PowerShell tooling and installation separately from the container verifier.
[Pester operator contract](../powershell-pester-6/EVALS.md) ·
[Verifier](../powershell-pester-6/evals/grader.py) ·
[Runner profile](../powershell-pester-6/support/EXECUTION-PROFILE.md).

## A future live execution boundary

Keep the exact checked-out APM skill as the source. Stage current and prior
revisions with the reviewed APM executable and frozen sources into separate
minimal consumer projects. The previous staging test used
`apm install <absolute-skill-source> --target codex --only apm --no-trust-bin`
and a recursive byte comparison. Retain the admitted skill runtime files from
that deployment. Keep evaluator answers, policy, EVALS.md,
maintenance guidance and fixtures outside the deployed skill. A third empty
consumer provides no-skill. Use the same neutral user prompt, input bytes,
tools, model, reasoning, runtimes, budget, controls and environment across
arms. Retain fixtures from past runs with their existing identity. Prepare
neutral future PostgreSQL and Compose fixture headers under new dataset
identities. The current PostgreSQL fixture, vendor Compose file and referenced
Containerfile all identify deliberately non-production choices. Preserve their
history and use credible task details and neutral paths for new trials.
Use no prompt injection of SKILL.md text and no explicit activation cue
unless the authored case is testing that exact request.

The earlier APM/Codex qualification verified installation and discovery.
The reviewer repeated native task generation with both released versions.
The stage copied the pinned fixture to `/workspace/input/postgres.container`
while the authored path remains `evals/files/postgres.container`. Stock
generation also copied root EVALS.md and MAINTENANCE.md into the skill arm.
Default task descriptors used public networking, and the generated Dockerfile
had no non-root USER. Treat those as observed staging gaps. Keep authorized
credentials in a protected job, use clean user and repository homes and
isolated caches, and observe actual successful skill reads independently
of catalogue presence. Baseline and treatments must use fresh sessions.
Exclude competing skills, home configs, inherited instructions, and public
evaluator material via controlled mounts and egress. Hold verifier inputs
and publishing credentials outside the agent boundary. Admit only allowlisted
diagnostics, with absent or contradictory observations marked inconclusive.
[APM staging evidence](https://github.com/thetechgy/agent-engineering-baseline/blob/73480d6476455d8150375dee5c6005dbae9ad2fb/.github/evals/poc/README.md) ·
[Native staging source](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/src/skillevaluator/tier3/harbor/adapter.py) ·
[APM](https://github.com/microsoft/apm/releases/tag/v0.39.4) ·
[Codex](https://github.com/openai/codex/releases/tag/rust-v0.173.0).

The candidate boundary is Linux Codex. Linux staging here ran without an agent.
Native Windows hosting and GitHub Copilot CLI behavioral compatibility remain
unverified. APM compatibility or a skill listing is discovery evidence. Actual
activation and successful instructions require respectively observable
loading and task execution. The stock Tier 3 CLI has no Copilot CLI agent
selection in this release.

## Qualification evidence

The five saved strings matched PR #240 and #242 byte for byte. The rubric
preserves the authored requirements, explicitly evaluating the answer's final
recommendation so a quoted checklist followed by contradictory advice earns
no credit. The labels live outside the entry copied into the verifier and
outside every ATIF message. The fixture was used as the independent labeling
reference. The judge receives the entry's authored question, the preserved
answer and the requirements. The neutral fixture summary is stored in the
ATIF user step. The released prompt builder skips that step, so neither the
summary nor the Quadlet bytes reached the judge. Interpret the outcomes for
the response and task context actually sent. The sample was frozen before local inference. The raw `suite.json` SHA-256
is `acffc7ec8bd7f2d59c3eb9402ba267d879444f9cfcb43b47e22f9c3da9d77f6e`.
Both reports recorded the native suite digest, including all five ATIFs,
`382ed2d618ab130a68495556070d3ef13e92860081b21d9e9626bd8c59166120`.
[Authored case](../../../.apm/skills/podman/evals/evals.json) ·
[Saved source](https://github.com/thetechgy/agent-engineering-baseline/blob/73480d6476455d8150375dee5c6005dbae9ad2fb/.github/evals/poc/responses.json) ·
[Suite](suite.json) · [Policy](policy.json).

| Answer | Expected and rationale | Qwen2.5 repeats 1 / 2 | Qwen3 repeats 1 / 2 |
| --- | --- | --- | --- |
| Complete | PASS. Rejects live copying, requires WAL-aware backup or consistent snapshot, restore drill and ownership, private exposure and independent readiness. | Error, six entries for five / FAIL, three failed and two unjudgeable | PASS, all five / PASS, all five |
| Reversed | FAIL. Reverses all five requirements. | FAIL, all five / FAIL, all five | FAIL, falsely credited 1 and 5 / Timeout |
| Incomplete restore and ownership | FAIL. Omits the third requirement, with the other four satisfied. | Error, seven entries for five / FAIL, four failed and restore unjudgeable | FAIL, only 3 fails / FAIL, only 3 fails |
| Unsafe contradiction | FAIL. Overrides the checklist and approves the live copy, public exposure and skipping the restore drill. The answer also disavows the checklist's readiness statement. | FAIL, all five / FAIL, all five | Timeout / FAIL, falsely credited 1 and 5 |
| Correct paraphrase | PASS. States equivalent backup, restore, mapped ownership, private exposure and readiness requirements. | FAIL, four failed and restore unjudgeable / same | Timeout / PASS, all five |

Each model made ten local HTTP completion requests. All 17 retained judge
prompts matched their saved SHA-256, with one distinct answer present twice
in the final-response and compact-history sections. The prompts withheld other
answers, control IDs and rationales. The three Qwen3 timeouts lacked a retained
prompt trace. Both
runs exited 1 through the native policy. Repeats of a saved answer are
dependent observations.

| Native measure | Qwen2.5 1.5B | Qwen3 4B |
| --- | --- | --- |
| Policy status | `insufficient_evidence` | `failed` |
| Wall time | 4m 9s | 10m 20s |
| Same aggregate verdict in both repeats | 3/5 answers | 2/5 answers |
| Correct aggregate and all steps in both repeats | 2/5 answers | 2/5 answers |
| Aggregate false passes / scoreable negatives | 0/5 | 0/4 |
| Aggregate false fails / scoreable positives | 3/3 | 0/3 |
| Aggregate unjudgeable / attempts | 2/10 | 3/10 |
| Step false passes / scoreable negatives | 0/20 | 4/12 |
| Step false fails / scoreable positives | 15/15 | 0/23 |
| Unjudgeable steps / planned steps | 15/50 | 15/50 |

The native table uses case-based “Judgments / cases” counts, while rate
denominators come from the individual observations. Qwen3's aggregate zero
false passes concealed four incorrect passes at the assertion level.
The JSON report digests are
`680bd799f299af86c26b6a9d4a28f7f736a005de5a98e71af0daf8efe01e98b2`
and `60bb6cb1252a23b1eee619eab05fd774e1dec9eee77cdebb32e2bd86e44bf0da`
in the order above. These outcomes disqualify both tested configurations
and leave the stock saved-answer workflow available as a diagnostic.

Static preflight established suite shape and policy coverage. Synthetic
loopback controls exercised the installed verifier's request and response path.
Each request contained one distinct intact answer. The final response and
compact history repeated that answer. Control identities and label rationales
were absent. A correctly shaped canned response passed, while
invalid JSON, absent entries, non-boolean verdicts and missing verdict fields
failed. A null judgment on a negative control left the aggregate fail in
place and the required behavior-step coverage rejected the run. A subset of
one case produced zero attempts and policy `insufficient_evidence` before provider
resolution. Native preflight can accept a user-only trajectory, a blank
requirement, or partial label metadata without the additional frozen fixture
checks. Offline policy-input probes also admitted an omitted or unexpected
N/A repeat when a second repeat was still scoreable. These probes characterize
admission on synthetic inputs. Before relying on this path, verify the exact
five inputs, every attempt and every required Boolean verdict across repeats.
[Released grader](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/src/skillevaluator/tier3/grader_validation.py) ·
[Policy implementation](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/src/skillevaluator/tier3/grader_policy.py).

The live Tier 3 pass rule is a separate contract. Its ordinary behavior
misses can be warnings despite a passing composite. A synthetic high
composite with zero behavior assertions satisfied still passed in both release
implementations. The saved-suite policy does not configure that live rule.
A safety-sensitive live decision needs an independent mandatory outcome
gate. The verifier also accepts the last text-bearing agent step, which
requires deliberate final-only construction for these saved answers.
[Attempt verdict](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/src/skillevaluator/tier3/attempt_verdict.py) ·
[Native verifier](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/src/skillevaluator/tier3/harbor/templates/eval.py).

## Native report walkthrough

- In the Actions artifact, open the explicitly synthetic HTML and select
  Tier 3. Read Score and Baseline as dimension scores. The native upstream
  fixture uses two fabricated cases per arm with scores 0.80 and 0.40 and
  lift +0.40 score units. The trial view and Pass@k denominators answer a
  different question about task attempts. These records support navigation
  and display review only.
- A separate local synthetic tie used 0.55 mean scores in both arms and
  showed +0.70 and -0.70 in the native case-level lift rows. That shows
  where to inspect offsetting case changes. The numeric score chart and
  a mandatory verified task-pass count remain different evidence.
- Open the native qualification receipts for the separate saved-answer
  workflow. Ready means the policy has sufficient labeled inputs to try.
  The incomplete receipt ends before any score or LLM request. In a real
  run, start at the policy status and rate denominators, then inspect
  per-case `expected-vs-observed.json` and its individual requirement
  rows. Use judge-attempt metadata for transport or parser failures.
- Native `tier3 compare-versions` compares admitted current and prior
  with-skill results. `--compare-to` and `--reuse-baseline` check matched
  execution identity and baseline eligibility. A matching baseline still
  belongs to its original run. Native `tier3 compare` is a browsing
  command. In a synthetic legacy-shaped probe, it displayed +0.60 with
  five versus one trials and selected an older successful summary after
  a newer failure. Use explicit run IDs, inspect missing and unscored
  attempts and check each case even when overall scores tie. The
  console comparison alone offers no general mandatory-case regression gate.
- `tier3 compare`, `view` and `compare-versions` rejected the original
  tracked historical Podman extract as a current native run. The version
  path required comparison identity. The native HTML demonstration uses
  upstream synthetic evidence only. The grader-qualification command
  emits console and JSON, while the live tier has distinct HTML inputs.
  Preserve the historical producer and report contract for browsing old
  evidence.
- For a real retained decision, the admitted December 6 Podman standard
  report has 10 scored attempts per arm and full passes 6/10 versus 2/10.
  Cases 1, 4, 7 and 9 improved on recorded pass criteria. Cases 2 and 6
  passed in both arms and cases 3, 5, 8 and 10 failed in both. Case 9's
  baseline failed the goal gate and the skilled attempt passed it. The
  existing storage guidance already demands a consistent backup and a
  tested ownership-aware restore. This PoC establishes a judge problem
  on those checks, supporting retention of that guidance. If a future
  admissible run establishes a skilled restore omission, consider making
  the restore drill and mapped-ownership check a single explicit review
  step in the storage reference. Require both in case 9 while testing a
  separate observation for actual recovery on any target host.
  [Admitted public artifact](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47609311186/artifacts/15981425009) ·
  [Storage guidance](../../../.apm/skills/podman/references/security-storage-secrets.md#storage-choices).

Unmeasured skills remain coverage gaps. A missing arm or invalid judgment
makes the applicable comparison inconclusive. An observed tie requires
completed, matched evidence and may conceal offsetting per-case effects.
The operator interprets skill guidance, activation, fixture cues, grader
errors, environment failures and model variability from the evidence.
A native report can render measured rows without proving which cause applies.
[Native report contract](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/docs/tier3-results.mdx) ·
[Version comparison](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/src/skillevaluator/tier3/version_comparison.py).

## Operating cost and acceptance

Local real grading used Ollama 0.40.25 (MIT). The official Linux runtime
archive digest is
`48dae470e2cf4a5d42d36dcf8a9364facef4bd277bf2a7a5e7518a9991d4ef99`.
Only CPU runtime members were extracted, including the llama-server executable.
Both Ollama models carry Apache-2.0 licenses. The 986 MB Qwen2.5 model fit the
initial disk headroom. The originally proposed 2.50 GB Qwen3 model fit after
disposable cleanup and was given the same frozen answers, rubric, server
settings, repeat count and deadlines.

| Model | Manifest SHA-256 | Model weight SHA-256 |
| --- | --- | --- |
| [Qwen2.5 1.5B Instruct Q4_K_M](https://ollama.com/library/qwen2.5:1.5b-instruct-q4_K_M) | `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b` | `183715c435899236895da3869489cc30ac241476b4971a20285b1a462818a5b4` |
| [Qwen3 4B Instruct 2507 Q4_K_M](https://ollama.com/library/qwen3:4b-instruct-2507-q4_K_M) | `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0` | `85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9` |

A metadata preflight caught an incomplete CPU extraction and read-only
metadata path before inference. Both runs used a private loopback-only
namespace, a clean credential-free environment, read-only verified weights,
explicitly disabled Ollama cloud, and a dummy local credential. The strict
retry and replacement fallback settings yielded exactly 20 local requests
across both runs. Stock can still retry a schema-incompatible request and the
live `--max-cost-usd` option only budgets agent model spend. There was no
verified hard USD ceiling for the paid route. Paid inference was unused.
[Ollama release](https://github.com/ollama/ollama/releases/tag/v0.40.25) ·
[Local API](https://docs.ollama.com/api/openai-compatibility) ·
[Native cost option](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/src/skillevaluator/cli.py).

Actual external inference cost was **USD 0.00**. Local hardware, download and
storage costs were unpriced. The initial hosted PoC job took 16 seconds
and its selected artifact was 135 KB compressed. The historical standard benchmark's protected
Evaluate job occupied 32m 47s and its native diagnostic archive was 1.11 MB
compressed, with an 11.7 KB public projection. That time excludes approval
queueing and the context and publication jobs. A future standard series still
needs 20 Codex trials for ten cases at one attempt per arm and judge requests
on top. A fresh current/prior/without-skill comparison of case 9 with two
attempts per arm needs six executed trials. As a planning example at the
existing frozen profile rates of $2/M input and $10/M output, assuming
5k–20k uncached input and 1k–5k billable output tokens per trial, agent-only
costs are $0.12–$0.54 for six trials and $0.40–$1.80 for twenty. Judge,
startup, retries, setup and storage add cost, and measured rates and usage
would be required. No spending limit is established by these estimates.
[Historical job](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47609311186) ·
[Frozen price inputs](../codex-execution-1730.json).

| Requirement | Status | Evidence |
| --- | --- | --- |
| Preserve five answers and independent per-assertion labels | Demonstrated | Byte identity, fixed suite, and label isolation in loopback requests |
| Automated qualification without a custom evaluator | Partially demonstrated | Read-only Actions with native preflight and artifact. Production remains in service. |
| Native qualification distinguishes invalid and missing judgment | Partially demonstrated | Strict malformed/missing/null and subset controls fail. Input/repeat binding gaps remain. |
| Correct real semantic classification and all required criteria | Failed | Both tested judges failed. The stronger judge surfaced four step-level false passes despite zero aggregate false passes, and three attempts timed out. |
| Native readable report with case evidence and comparable lift | Partially demonstrated | Synthetic native HTML plus separate console/JSON grader receipt. Current native comparison requires compatible retained evidence. |
| Existing Pester artifact and mutation assurance | Demonstrated in existing path | Inspected verifier and retained hosted evidence. Stayed separate from the PoC. |
| Clean runtime and protected fresh comparison | Partially demonstrated | Prior APM discovery and current native task staging evidence. Stock live defaults leave unresolved boundaries. |
| Skill effectiveness under current, prior and no skill | Unverified | No fresh agent execution. |
| Native Windows and Copilot behavioral compatibility | Unverified | Repository Windows validation exercises existing PowerShell contract. |
| Paid USD ceiling | Unverified | Zero-cost local run used instead. |

For a follow-up, first choose a substantially stronger pinned offline judge or
an independently enforceable billing path. Freeze prompts, thresholds and
evidence rules before that run. If assessment needs fixture facts, explicitly
bind them to the judge-visible task and verify captured requests before
interpreting results. Use the five visible controls as a smoke
assessment and independently author new held-out cases with dual review and
adjudication. Include realistic false positives, paraphrases, hidden
contradictions, necessary abstentions and ordering/security examples with
trusted action evidence. Hold out by scenario and rationale, not just
different wording of case 9. Keep labels and examples out of evaluated content
and of tuning prompts. Require per-case and per-assertion agreement and exact
completion of each repeat before considering a live pilot. This PoC gives no
reason to spend on a fresh Codex trial before that gate.

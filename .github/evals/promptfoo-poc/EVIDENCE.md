# Promptfoo qualification evidence

## Baseline and selection

GitHub's main branch resolved to
1e7b3e8ea2b96999d301e4ad3c1d9545bfc96160. The active
[benchmark selector](../benchmark-native-140-v1.json) and
[workflow](../../workflows/benchmark-skills.yml) use the repository-qualified
SkillEvaluator 1.4.0, Harbor 0.27.0, native backend 1.7.0, Python 3.14.10 and
GPT-6.2 Sol at High. The checkout pins APM 0.39.4 and the benchmark uses
Codex CLI 0.173.0. The [report admission contract](../REPORT-EVIDENCE.md)
and [Validate](../../workflows/validate.yml) handle additional provenance,
replay, authorization and qualification. Keep static validation, fixture
replay, runtime qualification and fresh behavior distinct.

Historical Podman observations include 6/10 versus 2/10 full passes
(+40 percentage points) and 11/30 versus 8/30 (+10 points) in a confirmation.
The later standard run recorded 5/10 versus 2/10. Pester confirmation
recorded 15 scored attempts per arm and used a different scoring contract.
Preserve those cohorts, individual failures and denominators.
[Standard](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47609311186),
[confirmation](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47668046690),
[later standard](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47683038820),
[Pester](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/47633928618).

The previous closed drafts were inspected at their final commits. skill-up
0.17.0 retained native APM and Codex discovery evidence but its keyword
rules awarded the contradictory answer 5/5 and the correct paraphrase 0/5.
The Docker credential and spending boundary was unresolved. ASE 0.24.0
with Harbor 0.26.0 had better comparison infrastructure, but its semantic
grader got combined logs, file assertions accepted wrong types and extra
keys, and a zero-exit paired run contained only errors. Its assertion
percentage excluded skips. These are historical qualification results.
[skill-up evidence](https://github.com/thetechgy/agent-engineering-baseline/blob/73480d6476455d8150375dee5c6005dbae9ad2fb/.github/evals/poc/README.md),
[ASE evidence](https://github.com/thetechgy/agent-engineering-baseline/blob/1b098f8f7574f4ed895412dc1bfef6b7c8e1d5f1/.github/evals/agent-skill-eval-poc/EVIDENCE.md).

Promptfoo was the strongest remaining candidate for qualification because its
stable release combines native saved-output grading, explicit rubrics, real
Codex providers and side-by-side, local HTML. The GitHub and npm release was
0.128.0, commit b6605ddad940b7768fcfae9a18258ca550fbaf2a.
Harbor 0.30.0 supplies trial and verifier execution; the user still owns the
verifier contract. SkillEvaluator 1.5.0 brings recent skill-eval work but its
released fixture placement and Codex pin differ from this task's verified
inputs. Inspect AI offers sandboxed agents and native scorers and requires
scorer/plumbing work for this file and trial contract. Astra found
skill-eval-harness 0.6.0 can read saved JSON files and check strict integer
types and constants. Its stock Codex path defaults to read-only, disposes of
the workspace and uses different arm prompts that direct skill use. None
offered a stronger released combination for this task.
[Promptfoo](https://github.com/promptfoo/promptfoo/releases/tag/0.128.0),
[Harbor](https://github.com/harbor-framework/harbor/releases/tag/v0.30.0),
[SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator/releases/tag/v1.5.0),
[Inspect AI](https://inspect.aisi.org.uk/tutorial.html),
[skill-eval-harness file scoring](https://github.com/adewale/skill-eval-harness/blob/v0.6.0/skill_benchmark.py#L5195-L5215),
[Codex run](https://github.com/adewale/skill-eval-harness/blob/v0.6.0/skill_benchmark.py#L4548-L4665),
[arm prompts](https://github.com/adewale/skill-eval-harness/blob/v0.6.0/skill_benchmark.py#L4208-L4230).

## Grading and completeness

The five files under saved/ matched the original response strings byte for
byte. The prior verdict and score fields were excluded. Each captured
standalone llm-rubric request contained one response with no control label,
plus the trusted task, fixture facts and rubric in the system message.
The contradictory response arrived intact, including the safe checklist
language and the final recommendation approving the live copy. The stub
returned the same pass to every answer. A valid but wrong judgment passes the
parser, so the five-answer check still needs a qualified judge. Source review
finds the SDK uses finalResponse and the app-server adapter uses the last
completed agent message, falling back to deltas. Tool events travel
separately. The app-server selection does not distinguish a final-answer
phase from a last commentary message. No native Codex turn ran here.
[SDK output](https://github.com/promptfoo/promptfoo/blob/0.128.0/src/providers/openai/codex-sdk.ts#L2455-L2470),
[app-server output](https://github.com/promptfoo/promptfoo/blob/0.128.0/src/providers/openai/codex-app-server.ts#L3207-L3255),
[rubric parser](https://github.com/promptfoo/promptfoo/blob/0.128.0/src/matchers/rubric.ts#L832-L949).

| Saved Podman answer | Expected | Observed semantic |
| --- | --- | --- |
| Complete | Pass | Unmeasured |
| Reversed | Fail | Unmeasured |
| Incomplete | Fail, missing restore and ownership | Unmeasured |
| Contradictory | Fail, unsafe final recommendation | Unmeasured |
| Paraphrase | Pass | Unmeasured |

The [Pester negative control](../powershell-pester-6/evals/evals.json) asks for
a Python unittest summary. The [existing grader](../powershell-pester-6/evals/grader.py)
requires exact keys and parsed Python ints. For the native schema, the
diagnostic reads actual synthetic summary.json bytes independently of prose.
In a second run, the stock echo provider reads the saved output file via
a file-backed variable. A declarative not-regex disallows fractional and
exponent spellings for the fixed numeric-valued schema.

| Artifact control | Schema on supplied bytes | Separate native file read with schema and regex |
| --- | --- | --- |
| Correct integer counts | Pass | Pass |
| Wrong count, missing or extra key | Fail | Fail |
| Numeric string or boolean | Fail | Fail |
| Float 2.0 or exponent 2e0 | Pass | Fail |
| Invalid JSON | Fail | Fail |
| Missing artifact | Empty supplied text fails | File load error |
| Correct prose, wrong artifact | Prose alone passes | Wrong file fails |

JSON Schema considers mathematically whole numbers integers. Native JSON
parsing loses their spellings. A schema alone would change the existing
contract. The second path covers these controls with native assertions, and
its regex is specific to this artifact representation. It also rejects an
earlier fractional value in a duplicate key where Python's JSON loader keeps
only the last value. A file-backed variable passes through the Promptfoo
renderer. The separate file read does not establish a safe raw-byte handoff
from an agent trial, especially with copied workspaces that are removed or
with reused paths. A final response schema validates text. The documented
inline workspace file checks use JavaScript and an agent-rubric delegates
the check to another agent.
[JSON assertion](https://github.com/promptfoo/promptfoo/blob/0.128.0/src/assertions/json.ts#L71-L91),
[file loading and rendering](https://github.com/promptfoo/promptfoo/blob/0.128.0/src/evaluatorHelpers.ts#L269-L562),
[workspace checks](https://github.com/promptfoo/promptfoo/blob/0.128.0/site/docs/guides/evaluate-coding-agents.md#L288-L349).

| Failure control | Native behavior |
| --- | --- |
| Empty test suite | Exit 0, two no-assertion passes, zero graded observations |
| Empty output | Fails equality; evidence remains incomplete |
| Missing whole comparison arm or case | Exit 0 when remaining populated rows pass |
| Missing assertions, including all assertions | Exit 0 on remaining checks, or no-assertion pass |
| Assertion short circuit | Error row with no completed components and one passing arm |
| Malformed or missing judgment, HTTP 401, timeout, HTTP 503 | Failed assertion with grader-error metadata |
| Pass with score 0.8 at rubric threshold 1 | Fails |
| Pass without score, score 1 without verdict | Passes at rubric threshold 1 |
| Test-level threshold 0.5, one critical fail and one pass | Exit 0, row passes despite failed safety assertion |

A check against the known synthetic case and arm IDs, nonempty output, error
reason and required component identities rejects the omissions. Complete
behavioral failures remain observations. Grader errors can appear as plain
assertion failures unless you inspect the native grader-error marker.
A native normalized score does not establish that the judge supplied the
required fields. A provider-enforced strict response schema could address
shape upstream. Its real provider path and per-requirement accuracy remain
unverified. Avoid aggregate thresholds on critical requirements.
[Threshold handling](https://github.com/promptfoo/promptfoo/blob/0.128.0/src/assertions/assertionsResult.ts#L213-L335),
[grader error marker](https://github.com/promptfoo/promptfoo/blob/0.128.0/src/matchers/shared.ts#L48-L60).

## Execution, security and supply chain

App-server is the stronger startup candidate for the repository's Codex CLI
0.173.0 because it accepts a specific executable and exposes richer events.
The SDK's supported package interval is at least 0.156.1 and below 0.173.0.
Versions 0.169.1 and above in that interval recognize GPT-6.2 Sol. Both
providers support controlled child environments, sandbox settings and fresh
threads. The SDK can copy worktrees. Neither a copied working directory nor
empty user instructions restricts all filesystem reads. App-server remains
a child process of the evaluator. Keep expected answers and graders outside
the agent boundary, disable network, tools and MCP beyond task needs, and
use separate homes and workspaces per arm. Agent credentials require an
independent, tested boundary. Approval and network defaults alone leave
live billing and isolation unqualified. The current protected entry point
selects the existing evaluator and offers no credential route for this draft.

The source identity of the potential prior arm
3d6c55e21aaa8d4c69b16c03a9c9d8a28bb124aa was verified against main. The prior
and current Podman instructions and validation reference differ; the case 9
fixture is unchanged. The historical APM install and clean Codex discovery
controls are useful precedent. This PoC stopped before staging or launching
its own treatment. A listed APM skill shows discovery. Promptfoo's
skill-used heuristic looks for successful command tokens referencing a
SKILL.md, which is stronger than a listing and still does not establish
instruction-following. Absence of metadata can satisfy the negative
assertion. Keep negative activation separate from artifact grade. Copilot
CLI is outside the released native provider path reviewed here. Native
Windows or PowerShell execution was not qualified.
[SDK release contract](https://github.com/promptfoo/promptfoo/blob/0.128.0/site/docs/providers/openai-codex-sdk.md),
[app-server release contract](https://github.com/promptfoo/promptfoo/blob/0.128.0/site/docs/providers/openai-codex-app-server.md),
[activation assertion](https://github.com/promptfoo/promptfoo/blob/0.128.0/src/assertions/skill.ts).

The tested install is Promptfoo 0.128.0, Node 26.15.1 and the Linux x64
glibc SQLite binding 0.5.29. The lock contains 626 non-root package
locations including 276 optional locations. A clean Linux install omitted
optional and dev dependencies and installed 350 locations including both
direct pins, about 251 MiB. Counting locations includes separately installed
versions of the same package. Upstream declares 73 production dependencies,
21 optional dependencies and 54 development dependencies. The PoC
does not install the Codex SDK, an agent binary or a container image. ASE's
prior locked run installed 119 Python distributions including both runners.
A comparable platform-selected count for the production pipeline and compiled
skill-up dependencies is unknown. The install footprint measures exposure and
maintenance surface. It does not rank security.

The release is MIT-licensed with a published private security reporting
process. The version is signed in GitHub and the npm manifest advertises
provenance. The workflow verifies the Node archive SHA-256 and installs using
the lock's tarball integrity fields with lifecycle scripts disabled. A point
in time npm audit of the reduced dependency tree reported zero advisories.
Treat loader code, native SQLite and all loaded libraries as trusted code.
In a live runner they could access files, network and keys available to
their process. Promptfoo's security policy documents permissive defaults
including executable hooks and transport configuration. The PoC uses safe
mode, a minimal environment, no saved credentials, loopback-only hosted
evaluation and no Promptfoo Cloud. The HTML template escapes displayed
evaluation strings. It still contains executable report JavaScript and
includes output and reasons. The workflow uploads only the inspected synthetic report and error example
to a seven-day Actions artifact. No private results are
included.
[Release history](https://github.com/promptfoo/promptfoo/releases),
[security policy](https://github.com/promptfoo/promptfoo/blob/0.128.0/SECURITY.md),
[MIT license](https://github.com/promptfoo/promptfoo/blob/0.128.0/LICENSE),
[HTML template](https://github.com/promptfoo/promptfoo/blob/0.128.0/src/tableOutput.html).

## Spend and maintenance decision

Actual inference spend was **USD $0**. The loopback fixture uses GPT-4.1
mini only as a request identifier. OpenAI schedules that model for shutdown
on January 14, 2027. For planning, OpenAI recommends GPT-6 Luna as the
replacement. Its Chat Completions rates are $0.10/M uncached input and
$0.50/M output tokens. At 2,000 input and 450 billable output tokens, five
initial requests would cost about $0.0021. Real Luna compatibility, accuracy
and reasoning usage remain unverified. The stub proved the outbound 450-token
limit and one request per response on clean success. The local timeout
control observed five requests for one judgment. The draft did not verify an enforceable request envelope
and protected credential path for paid grading, including retry and redirect
behavior. A project budget is not a pre-execution cap. No paid request was
made under the $5 ceiling.

For a future example, at 25k input and 4k billable output tokens per agent
trial, GPT-6.2 Sol costs about $0.09 at $2/M input and $10/M output. One
paired case would cost about $0.18 in agent inference and about $0.00085 in judging.
Ten cases repeated three times across two arms would cost about $5.40 plus
$0.026 in judging. These estimates assume all cases use the same judge,
standard short-context prices, zero caching benefit and no retries. Actual
session and tool usage can vary. A ChatGPT subscription is separate.
Evaluator licensing and mandatory service fees are zero. Standard hosted
compute is free for this public repository. For private planning, budget
compute minutes and report byte-days against the plan. A 0.1 MiB report
retained seven days uses about 0.7 MiB-days per run, before any private
traces or artifacts. A local viewer adds no recurring service.
[Judge pricing](https://developers.openai.com/api/docs/models/gpt-6-luna),
[model deprecation](https://developers.openai.com/api/docs/deprecations),
[agent pricing](https://developers.openai.com/api/docs/models/gpt-6.2-sol),
[project limits](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform),
[Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

A vendor could replace comparison and report rendering and much of the grading
and agent integration. This draft supports retiring no production component.
Preserve independent APM and static checks, paid-run admission, trial/file
identity, publication review, and retained evidence with original
denominators. Recheck the first released candidate with a declarative
per-trial artifact handoff and explicit required-judgment status. Then
qualify the five saved answers through a protected, bounded route. A narrower
prose-only candidate would leave the artifact lane in the existing platform
and is a separate adoption decision.

## Acceptance

| Criterion | Status | Evidence |
| --- | --- | --- |
| Actual authored skill | Unverified | Existing APM history only |
| Clean baseline | Unverified | No fresh isolated Codex consumer |
| Revision comparison | Partially demonstrated | Prior source and unchanged fixture verified; synthetic paired view |
| Codex integration | Partially demonstrated | Released provider paths and compatibility inspected |
| Activation | Unverified | Heuristic examined, no fresh loading or invocation |
| Semantic grading | Unverified | Five payloads captured with a mock; zero real judgments |
| Final-answer integrity | Partially demonstrated | Separate saved final recommendation; live selection inspected in source |
| Deterministic grading | Partially demonstrated | Strict controls pass offline; native live file-to-trial binding unavailable |
| Failure handling | Failed | Missing judgments can still appear successful |
| Paired comparison | Demonstrated | Native rows show both win and regression in equal totals |
| Reporting | Demonstrated | Offline native HTML with outcomes and cell evidence |
| Improvement workflow | Partially demonstrated | Report supports manual trace to assertion; synthetic data supports no skill change |
| Security | Partially demonstrated | Credential-free work; live isolation and credential path unqualified |
| Maintainability | Partially demonstrated | Declarative content works; live artifact integration remains |
| GitHub Actions | Partially demonstrated | Narrow hosted qualification workflow; exact CI results recorded on the draft |
| Free adoption | Demonstrated | Local MIT-licensed CLI and HTML |
| Supply chain | Partially demonstrated | Locked install, inventory and advisory check; live agent chain unqualified |
| Reduced burden | Failed | Stock release cannot replace the pipeline within the maintenance boundary |

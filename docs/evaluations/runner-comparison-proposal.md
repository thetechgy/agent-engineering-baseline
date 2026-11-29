# Evaluation runner comparison proposal

**Decision requested.** Approve one credential-free comparison of the
current campaign runner and Harbor's job runner on Pester case 4 and Podman
case 2. Use the result to decide which runner to carry forward. A live
comparison requires a separate decision and approval.

[Approved preparation result](runner-comparison-result.md).

The approved follow-up uses a verified projection of the deployed APM
skill tree. It excludes `podman/evals` from both arms. The current arm
gets all 13 deployed skills, and the no-skill arm removes only its target
from that projection. Both Microsoft Graph indexes travel compressed
below the current capture limit and are restored and checked against the
original hashes inside the build. The credential-free CLI fixture checks
the resulting full inventory in the workspace and the Codex skill root.

## Can the other CLIs use GPT-6.2 Sol in Actions?

**Copilot CLI.** GitHub documents explicit selection with
`--model=gpt-6.2-sol` and noninteractive prompts in GitHub Actions with
`copilot-requests: write`. This is a documented route, subject to model
access and billing policy. Repository eligibility and the effective model
on a hosted request remain unverified.
[CLI model selection][copilot-model] · [Actions setup][copilot-actions] ·
[Authentication and billing][copilot-billing].

**Claude Code.** Anthropic documents headless invocation and a GitHub
Action. Its provider and model documentation does not establish a
supported GPT-6.2 Sol route. The documented gateway interface needs
compatible Claude Code endpoints. OpenAI exposes GPT-6.2 Sol through its
own API. A translating gateway would add another integration to qualify.
[Headless mode][claude-headless] · [GitHub Action][claude-actions] ·
[Gateway protocol][claude-gateway] · [OpenAI model][sol].

Copilot clears the documentation prerequisite. The current campaign
runtime registry on `main` accepts Codex only. The pinned Harbor release ships both Copilot CLI and
Claude Code integrations. Their presence in the agent catalog leaves model
access, safety, and evidence parity to be verified.
[Campaign runtime registry][runtime] · [Pinned Harbor agents][harbor-agents].

## What the comparison changes

At `8b0b17e`, the current scheduler launches each slot with
`harbor trials start --config`. SkillEvaluator stages the tasks and owns
the native collector. Compare that scheduler with `harbor run --config`
using the pinned Harbor job interface, initially one serial job per
task and arm with automatic retries disabled. Use Harbor's public interface
and the same trusted Codex agent and Docker environment. Share the reviewed preparation, policy
gates, grader and collector. Count the code and steps those still
require. If Harbor's output needs adaptation, document the mapping and
retain its original runner identity. [Current launch path][campaign] ·
[Harbor job configuration at the pinned release][harbor-config].

Use the current `main` scored profile for both paths. At the reviewed
revision it resolves Codex CLI 0.172.0, GPT-6.2 Sol at High,
SkillEvaluator 1.2.1, Harbor 0.25.0, Python 3.14.10 and APM 0.39.1.
The existing Pester case-4 selector still owns an earlier scored profile.
Bind the current profile in a comparison-only definition and qualify
that combination first. Preserve the case's checked-in grader runtime
and task inputs, including PowerShell 7.6.9 and Pester 6.2.0 in the
verifier. Re-resolve the active pins from `main` before freezing the
experiment. Keep each exact pin equal across both paths.
[Scored profile][scored-profile] · [Evaluator launcher][launcher] ·
[Pester verifier runtime][pester-fixtures].

| Case | Fixed grader and decision inputs | Prior evidence |
| --- | --- | --- |
| `pester-004`, Boolean return-contract development | Reuse the case, current skill, native grader, reference, five defects and retained outcome rules. Compare reference status and each defect, including `integer-result`. | The current and no-skill arms tied 3/3 each in the [Stage 1 recheck][pester]. |
| `podman-002`, PostgreSQL Quadlet storage | Reuse the case, current skill and deterministic coverage check. Compare the persistent mount verdict and the reason supplied by the verifier. | The [stopped comparison][podman] retained two passing mount checks. The no-skill submission failed the produced-byte receipt check, leaving the scored pair incomplete. |

The earlier [direct Harbor trial][harbor-trial] produced a usable
retrospective result on `pester-002` after both original submissions were
replayed under a corrected common policy. Its gh-014 probe stopped at
`Unsupported native evaluator` during report admission.
[PR #109][native-pr] found that complete native items did not prove every
submitted inner call or its arguments. The recorded `Inspect` alternative
faced the same gap. [Issue #86][broker-issue] shows why trusted setup has
to run before the agent. [Issue #92][report-issue] records the shared
reporting contract and the remaining limits on cross-run comparison
and custom history.

## Qualification after approval

1. **Prepare once.** Freeze the exact source, APM deployment, agent and
   verifier images, prompt, inputs, task and grading identities, limits,
   and public report contract. The current campaign deploy helper makes a
   single-skill APM project. First reproduce that ordinary entry
   point with the current pins, then give both paths the same full
   Codex-target APM deployment in an isolated comparison. Stage the full
   approved deployment for current skill and remove exactly the target
   subtree for no skill. Check that target copies are absent from all
   discoverable roots and caches, and that graders, references, seeded
   defects and control submissions remain outside the agent. If the
   current entry point cannot accept the matched prepared inputs while
   preserving its checks, record the incompatibility and stop before the
   runner comparison. [Current deployment helper][deploy].
2. **Observe the real CLI.** Use the pinned non-forwarding provider fixture
   through both launch paths and both skill arms. Capture a sanitized receipt
   of the files actually readable to the CLI, effective instruction and skill
   discovery, prompt and request-model identity, effort, sandbox and runtime.
   Bind it to the exact trial, arm, executable and task. Compare path-and-hash
   manifests and the first received request, plus a witnessed read in the
   present arm and a witnessed absence in the no-skill arm. Exercise the
   same timeout, cleanup, tool observation and egress policies. Check
   that a failed slot stops later slots before another launch.
3. **Compare exact submissions.** Send every known-good and known-weak
   control through both paths on fresh environments. Compare the producer,
   transported and verifier digests, per-check verdicts, and native and public
   failure classes. Exercise missing or invalid submission, unsupported
   grading, timeout or cancellation, verifier failure, and a broken output
   receipt. In particular, verify that a passing Podman mount check cannot
   enter measured evidence after the produced-byte receipt fails. Require
   the existing checks before admitting any result.
4. **Reproduce the decision output.** Give the existing redactor, reader
   and renderer the two authenticated bundles with the actual runner
   and the same decision inputs. Verify case and arm labels, verdicts,
   unmeasured states and citations on the reproduced report. Use the
   existing public schema and keep credentials and private diagnostics
   outside public artifacts. Record each case's result and any shared failure.
5. **Measure the operator work.** Run the same written prepare, execute,
   inspect and reproduce procedure three times per path, alternating which
   path goes first and matching cache state across each pair. Count required
   operator actions, including manual handoffs, and record hands-on time
   separately from runner wall time. Run one interruption and recovery
   drill on each path and count those actions separately. Port Pester first.
   Then onboard the existing Podman case and grader on the Harbor path.
   Compare shared files and inserted and deleted lines against the
   Pester-only prototype, using the same categories as item 8.
   Include any setup, launcher, collection, test or workflow work outside
   the task directory. Give both item 8's original counts and the current
   path's corresponding counts. [Item 8 edit log][edits].

Retain the current environment approval, first-attempt guard, exact source
and preparation authentication, key delivery limited to the approved live
step, and inherited containment and cleanup requirements. Keep trial results
outside successful history. One fresh credential-free repeat may resolve an inconclusive
infrastructure result. Record the original failure in either case.

## Decision rule

- Recommend Harbor for a separate adoption review only if both cases
  satisfy deployment and CLI input parity, each identical submission
  gives the same admitted grade and failure class, and the existing report
  reproduces the same decision fields. Podman onboarding should need
  only its task-owned files and a reviewed registration entry.
- Require at least one fewer routine operator action and a lower median
  hands-on time across the three paired measurements, with no additional
  recovery actions. Report the actual counts, times, and shared-file
  changes so the owner can judge the gain.
- Otherwise recommend retaining the current runner. Record the first
  unmet criterion or the evidence gap. A shared task failure remains
  a task finding. Incomplete or unsupported evidence stays unmeasured.

Fixed submissions and the non-forwarding provider fixture test runner
parity and operability on these two cases. If an unresolved decision depends
on a real provider request, return with the exact revision, preparation
identity, slot count and allocation for separate approval. One current
and one no-skill attempt per runner and case would be eight slots. Their
grades would be compatibility observations, since independently generated
submissions can differ. Keep the credential-free evidence, cost accounting
and written recommendation in this item's PR. Review any adoption separately.

[copilot-model]: https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#supported-models
[copilot-actions]: https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli-in-actions
[copilot-billing]: https://docs.github.com/en/copilot/concepts/agent-capabilities/agent-powered-workflows-and-operations/copilot-cli-in-github-actions
[claude-headless]: https://code.claude.com/docs/en/headless
[claude-actions]: https://code.claude.com/docs/en/github-actions
[claude-gateway]: https://code.claude.com/docs/en/llm-gateway-protocol
[sol]: https://developers.openai.com/api/docs/models/gpt-6.2-sol
[runtime]: ../../.github/scripts/evaluation_runtime.py
[harbor-agents]: https://github.com/harbor-framework/harbor/tree/fdba28fc411e47e8765420a1a063b4918fce3def/src/harbor/agents/installed
[campaign]: ../../.github/scripts/evaluation_campaign.py
[harbor-config]: https://github.com/harbor-framework/harbor/blob/fdba28fc411e47e8765420a1a063b4918fce3def/src/harbor/models/job/config.py
[scored-profile]: ../../.github/evals/codex-execution-1720-scored.json
[launcher]: ../../.github/evals/evaluator-1.2.1-benchmark-launcher-1720-v1.json
[pester-fixtures]: ../../.github/evals/powershell-pester-6/support/install-runtime.py
[pester]: pester-return-contract-development/stage-1-1710-sol62/EXECUTION.md
[podman]: podman-storage-comparison/EXECUTION.md
[harbor-trial]: https://github.com/thetechgy/agent-engineering-baseline/blob/389f7222da8d425b95dad12003e1e6895500a397/.github/trials/direct-harbor/README.md
[native-pr]: https://github.com/thetechgy/agent-engineering-baseline/pull/109
[broker-issue]: https://github.com/thetechgy/agent-engineering-baseline/issues/86
[report-issue]: https://github.com/thetechgy/agent-engineering-baseline/issues/92#issuecomment-6425140752
[deploy]: ../../.github/scripts/evaluation_codex.py
[edits]: ../../.github/evals/reuse-test/EDITS.md

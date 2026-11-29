# Evaluation runner comparison result

**Recommendation.** Retain the current campaign runner. The approved
comparison stopped at preparation. The full APM skill tree conflicts with
the current runner's capture and prelaunch checks. The comparison needs
an accepted, identical deployment on both paths before runner differences
can be measured. [Approved comparison design](runner-comparison-proposal.md).

## Preparation control

The source was `8b0b17e5c4c8cd5c489a7ef5af7773b84304197b`, the
reviewed `main` revision. The workstation used Python 3.14.10,
SkillEvaluator 1.2.1, Harbor 0.25.0 and APM 0.39.1. The ordinary case-2
control definition resolved Codex CLI 0.172.0. The shared campaign
staged and admitted all four Podman oracle tasks. Both selected positive
control trees passed the skill-root predicate. The baseline's ordinary
native execution and fresh-runner consumption have their own hosted
record. [Credential-free baseline](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46189530599).

The tracked Codex skill tree contains 13 skills and 55 files. A fresh
Codex-only render from the same APM manifest resolved the same seven
package commits and produced 13 skills and 61 files. Each tree contains
`podman/evals`. The six extra files in the fresh render are Microsoft
Graph documentation indexes. Two exceed the existing 8 MiB per-member
limit for task capture.

The first render used frozen mode on a source-only snapshot. APM refused
the snapshot because some outputs recorded in the lock were absent. A
second render in the isolated copy regenerated only that copy's metadata.
The recorded package resolutions matched the reviewed lock. Both the
fresh render and the tracked tree were tested.

## Refusals

For each condition, the present fixture received the complete skill tree.
The absent fixture removed exactly its target skill subtree. File hashes
verified the resulting inputs. The ordinary and modified Podman task
copies went through the same `capture_custom_tasks` boundary. The local
shell check used the repository's exact `evals` predicate with the
fixture's path substituted for `/workspace/skills`. Harbor checks that
command's exit code before Codex is spawned. No matched full-tree task
was launched.

| Input | Current skill | Target skill absent |
| --- | --- | --- |
| Ordinary Podman task | Staging and predicate passed | Staging and predicate passed |
| Tracked tree, Pester case 4 | Predicate rejected `podman/evals` | Predicate rejected `podman/evals` |
| Tracked tree, Podman case 2 | Capture refused with `Task skill deployment drift`. Predicate also rejected `podman/evals`. | Capture and predicate passed |
| Fresh render, Pester case 4 | Predicate rejected `podman/evals` | Predicate rejected `podman/evals` |
| Fresh render, Podman case 2 | Capture refused on the file-size limit. Predicate also rejected `podman/evals`. | Capture refused on the file-size limit. Predicate passed. |

The recorded `Special, hard-linked or oversized input` refusal uses a
combined error message. All fixture members were regular, singly linked
files. Two documentation indexes exceeded the size limit. The committed
receipt records the exact predicate, input manifests, and observations.
[Preparation receipt](runner-comparison-preflight.json) ·
[Campaign staging](../../.github/scripts/evaluation_campaign.py) ·
[Agent launch](../../.github/scripts/codex_pilot_agent.py) ·
[Capture](../../.github/scripts/evaluation_evidence.py).

## Decision against the agreed criteria

| Criterion | Result |
| --- | --- |
| Full APM tree minus exactly the target skill | Created and hash verified. The current path refused the matched input before execution. |
| Effective input received by Codex | Unmeasured for the matched input. The qualification stopped before launch. |
| Identical grades, failure classes and decision fields | Unmeasured across runners. The observed failures concern preparation and carry no quality score. |
| Lower operator work and recovery effort | Unmeasured. Timing an incomplete procedure would omit the comparison and report handoff. |
| Podman onboarding and shared edits | Unmeasured for Harbor. The original onboarding changed 17 shared files, including 10 runner-coupled lines. That is a baseline, not a Harbor measurement. [Item 8 edit log](../../.github/evals/reuse-test/EDITS.md). |

No paid inference ran. The recommendation applies to the approved
full-deployment conditions. A runner adoption decision would require
a separate comparison that first supplies an admissible matched input.

## Revised deployment

The owner approved keeping the required skill and reference files while
excluding evaluation-only material. The new projection omits
`podman/evals` from both arms and removes only the target skill from the
no-skill arm. The two oversized Graph indexes travel compressed and are
restored and verified against their original hashes during the image build.
The current capture limit and containment checks still apply.

The registered staging entry point admitted all 22 oracle and CLI probe
tasks across Pester case 4 and Podman case 2 on the current scored profile.
The first hosted run completed ten Pester oracle controls on the current
scheduler with their expected verdicts and cleanup. Publication then
refused two typed SHA-256 values masked by the redactor. The original
capture reproduced that refusal locally. The same capture passed after
applying the existing digest preservation check to the validated Pester
comparison profile. The archived source contracts passed, and the
949,111-byte retained decision report reproduced exactly.
[First native run](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46211757571) ·
[Fresh native comparison](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46212784876).

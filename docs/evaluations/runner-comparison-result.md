# Evaluation runner comparison result

**Recommendation.** Retain the current campaign runner. The revised
credential-free experiment produced matching native grades and public
decisions on 22 paired Pester and Podman controls. The expanded CLI
inventory still needs hosted verification, and the experiment leaves
operator effort and onboarding cost unmeasured.
[Approved comparison design](runner-comparison-proposal.md).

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

## Decision at the initial preparation gate

| Criterion | Result |
| --- | --- |
| Full APM tree minus exactly the target skill | Created and hash verified. The current path refused the matched input before execution. |
| Effective input received by Codex | Unmeasured for the matched input. The qualification stopped before launch. |
| Identical grades, failure classes and decision fields | Unmeasured across runners. The observed failures concern preparation and carry no quality score. |
| Lower operator work and recovery effort | Unmeasured. Timing an incomplete procedure would omit the comparison and report handoff. |
| Podman onboarding and shared edits | Unmeasured for Harbor. The original onboarding changed 17 shared files, including 10 runner-coupled lines. [Item 8 edit log](../../.github/evals/reuse-test/EDITS.md). |

No paid inference ran. These observations apply to the initial full-deployment conditions.
The revised projection supplied the matched input used in the follow-up.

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

## Hosted results under the revised deployment

The fresh repeat at `16334a4` completed 22 controls per dispatch path in
53m 01s. All 44 trials cleaned up. The matched ledgers have identical task
checksums, native grades, reasons, metrics and exception fields. The
eight public reports reproduced. Within each pair the arm coverage,
public verdicts, measurement values and availability reasons match.

| Case and mode | Trials per path | Grades per path | Campaign seconds | Harbor Job seconds |
| --- | ---: | --- | ---: | ---: |
| Pester case 4 oracle | 10 | 4 passed, 4 failed, 2 invalid | 858.6 | 680.0 |
| Pester case 4 CLI probe | 4 | 2 passed, 2 failed | 409.3 | 343.7 |
| Podman case 2 oracle | 4 | 2 passed, 2 failed | 160.3 | 152.8 |
| Podman case 2 CLI probe | 4 | 2 passed, 2 failed | 302.8 | 229.1 |

The eight diagnostic reports carry incomplete availability, with matching
reasons in all four pairs. The comparison artifact identifies the actual
dispatch path through its directory and ledger. Both standalone reports
within a pair use the same campaign run ID. The fixed execution order
put the campaign first in every pair and left cache state uncontrolled.
The elapsed seconds measure the end-to-end runner invocation for that
case and mode. Both paths still use the campaign scheduler, evidence
admission and reporting.

The artifact SHA-256 is
`68c3fb3f82aa5ab00ad8566b1a2744dc7f6804ab9d7bbbeae8dd7366d85803aa`.
[Hosted run](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46212784876) ·
[Retained comparison](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46212784876/artifacts/15292505270).

## Evidence required to change runners

The hosted repeat ran before the comparison's CLI inventory check was moved
into the probe admission path. The check had been in an experiment-only
branch that these probes cannot reach. The existing scored probe checks
still ran. A pinned local fixture exercised the campaign entry point
with substitutes for native launch and grading.
Both dispatch paths formerly admitted missing or altered inventory receipts.
The corrected path records the digest for a matching workspace and Codex
inventory. A missing or altered inventory stops the campaign before the
next trial. All 22 controls staged again on the corrected revision.
Hosted verification of the corrected gate remains open.

| Criterion | Result |
| --- | --- |
| Shared deployment | All 22 controls staged. The present arm has 13 skills and 57 files. The Pester and Podman absent arms have 54 and 47 files respectively. |
| Inputs received by the CLI | The expanded inventory remains unverified in hosted evidence. The admission regression and correction were exercised with pinned local fixtures. |
| Operational effort | The two paths share the same campaign scheduling, evidence and reporting steps. This run supplies no paired hands-on measurements or interruption drills. |
| Podman onboarding | The comparison reuses the registered Podman case and grader. There is no separately measured onboarding from a Pester-only prototype. Item 8 recorded 17 shared files and 10 runner-coupled changed lines. |

The initial comparison and its approved repeat used no paid inference.
[Original onboarding record](../../.github/evals/reuse-test/EDITS.md).

## Approved inventory follow-up

The separately approved hosted dispatch exercises the 16 existing CLI
probes across both cases, both skill arms and both dispatch paths. The
first-attempt job requires empty allocation and preparation inputs. Each
admitted trial retains the verified workspace and Codex path-and-hash
inventories, keyed by slot and bound to the trial ledger by SHA-256. The
inventory check runs after the existing runtime and verifier checks.
The first missing or mismatched inventory stops later trials.

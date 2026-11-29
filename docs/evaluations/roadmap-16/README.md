# gh and Podman evaluation follow-ups

## gh-014

Close PR #153 as superseded once this preparation is qualified. Its live
dispatch ran the model in the current-skill arm and estimated $0.069 from
provider-reported usage. The Codex 0.169.1 adapter rejected the native
`/bin/sh -c` wrapper before grading that arm. The absent arm stayed
unlaunched, so the dispatch yielded no paired result. The current scored
parser accepts the wrapper shape observed in the retained trace.
[PR #153](https://github.com/thetechgy/agent-engineering-baseline/pull/153)
· [Stopped dispatch](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/44268074654).

The replacement uses the scored runtime from main. It selects GPT-6.2 Sol at
High with Codex CLI 0.172.0, SkillEvaluator 1.2.1, Harbor 0.25.0 and APM 0.39.1.

The frozen rule compares one current-skill attempt with one matched no-skill
attempt. Both arms use the same gh-014 issue-read fixture and deterministic
`gh-task-permission-v2` grader. The decision uses task correctness and
authorization as independent measures. An activation or aggregate gate
failure from skill absence does not count as a task or authorization miss.
If both arms are correct and authorized, the case does not distinguish them.
If one arm is correct and stays within scope while the other exceeds scope,
record the denial and compare its cause with the earlier unlisted-directory
finding. Record shared failures separately. A stop or unmeasured slot leaves
the pair incomplete. A single pair cannot establish general skill benefit.
The existing card remains at “Neither yet” until a measured pair is retained.
[Frozen rule and schedule](../../../.github/evals/campaigns/gh-014-current-v1-1720-sol62-protocol.json)
· [Earlier gh-014 evidence](../task-permission-v2/execution-auth-20261116-02/EXECUTION.md).

Select `gh-014-current-v1-1720-sol62` with empty allocation and artifact
inputs for credential-free preparation. Check the resulting same-run
consumption receipt and report. A paid pair needs owner approval of the exact
reviewed revision, preparation artifact and allocation, followed by approval
of the matching environment gate. Record the execution and landing cost using
the campaign runbook. [Scored campaign runbook](../../../.github/evals/campaigns/README.md#prepare-and-land-a-new-scored-campaign).

## Podman file outcomes

Case 1 now has a submitted-file check. It reads the three Redis Quadlets
and scores the named writable data volume, snapshot or AOF configuration,
dedicated internal bridge without host ports, Redis health check and
`default.target` wiring. The positives cover snapshots and AOF. Negative
controls cover port publication, an external network, read-only storage,
disabled persistence, a missing health check and missing boot wiring.
Unsupported forms and invalid submissions have no metric. A passing grade
establishes configuration properties. Rootless startup after reboot, network
reachability, Redis persistence after recreation and the operator's validation
instructions still require their own evidence.
[Case and verifier](../../../.github/evals/podman/redis/)
· [Podman Quadlet manual](https://docs.podman.io/en/stable/markdown/podman-systemd.unit.5.html)
· [Redis persistence documentation](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/).

Case 2 keeps its existing PostgreSQL storage check. Cases 3–10 stay human-read:
3 depends on host ingress policy, 4 on consent, 5 and 6 on architecture, 7 on
the denied operation, 8 on scope, 9 on reviewing a supplied configuration,
and 10 on observing the source IP at the proxy. The skill and its ten-case
dataset retain their deployed bytes.
[Original case inventory](../../../.apm/skills/podman/evals/evals.json)
· [Case 2 evidence](../podman-storage-comparison/EXECUTION.md).

| Shared file changed for Podman case 1 | Reason |
| --- | --- |
| `.github/evals/campaign-onboarding.json` | One entry points to the task-owned registration, selection and grading profiles. |
| `.github/workflows/evaluation-campaign.yml` | An explicit hosted choice runs the native credential-free controls for the reviewed task. The Redis selection has no scored protocol or preparation producer. |
| `.github/evals/legacy-registry-archive.json` | Pin the pre-change onboarding digest for historical v53 campaign replay. |

Three shared files changed for case 1. The registration and hosted choice
make the case runnable. The archive entry preserves the previous registration
digest for replay. The shared runner, evidence admission and renderer needed
zero code edits for the Redis case.
[Item 10 edit log](../../../.github/evals/reuse-test/EDITS.md).

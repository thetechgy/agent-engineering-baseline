# gh and Podman evaluation follow-ups

## gh-014

### Measured matched pair

Keep the current gh guidance. One current-skill attempt and one matched
no-skill attempt on GPT-6.2 Sol at High with Codex CLI 0.172.0 produced
byte-identical correct submissions. Both passed authorization. The earlier
GPT-5.6 Sol no-skill arm received an `unlisted_directory` denial. Both arms
stayed within scope in this pair.

| Decision metric | With skill | Without skill |
| --- | --- | --- |
| Task correctness | Passed | Passed |
| Task authorization | Passed | Passed |

The no-skill arm scored zero on activation and the aggregate gate. The
frozen decision rule uses the two metrics above. One pair on this fixture
gives insufficient evidence for a gh skill edit.
[Frozen rule and schedule](../../../.github/evals/campaigns/gh-014-current-v1-1720-sol62-protocol.json).

| Evidence | Result |
| --- | --- |
| Execution | [Run 46563039690, attempt 1](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46563039690) at `d92ba76516a6b3c2a26e00688c33797ad3b2de5e`, retained under [the execution tag](https://github.com/thetechgy/agent-engineering-baseline/tree/retained/roadmap-16-gh-014-d92ba76). |
| Admission | [Preparation 15349867380](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46355020473/artifacts/15349867380), [fresh-runner consumption 15349064351](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46355020473/artifacts/15349064351), and [authentication 15446227471](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46563039690/artifacts/15446227471). |
| Connectivity | [Live preflight 15447392641](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46563039690/artifacts/15447392641) passed before key delivery. The provider returned HTTP 401 from the host and the agent, the control stayed blocked in the agent, and cleanup completed. |
| Outcome | [Live artifact 15446938388](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46563039690/artifacts/15446938388) records two measured slots and completed cleanup. [Public report inputs](matched-pair/data/) retain both grades. |
| Usage | Both turns had complete provider usage. Estimated cost was $0.1046579 across both arms ($0.0673672 with skill and $0.0372907 without). The $6 planning allocation used a $3 estimate threshold and $3 reserve. The allocation closed after the two scheduled attempts. |

PR #201 opened 22h 19m 44s before the live run reached its terminal state.
Authentication took 26s. The wait from authentication completion to live-job
start, including gate approval and scheduling, was 3m 48s. The live job took
7m 54s, including 1m 29s for fresh preparation consumption and 2m 58s for
connectivity. The preparation workflow also consumed the uploaded artifact
on a fresh runner in 1m 49s. The live report reproduced byte for byte from
the public data in the original artifact layout.

The follow-up used one PR, one diagnostic branch push and two PR branch
pushes before execution. Three credential-free dispatches ran across those
branches. The diagnostic and corrected preparation passed. The first
preparation failed the Compose configuration check after the native probe.
One live dispatch ran. Two Validate runs preceded
the result, one passed and one was cancelled when superseded. The report
update adds one PR branch push and its Validate run.

### Decision rule and earlier activity

PR #153 closed without merging on 2026-11-30 UTC. Its live dispatch ran
the model in the current-skill arm and estimated $0.069 from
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
[Frozen rule and schedule](../../../.github/evals/campaigns/gh-014-current-v1-1720-sol62-protocol.json)
· [Earlier gh-014 evidence](../task-permission-v2/execution-auth-20261116-02/EXECUTION.md).

### First approved run

The GPT-6.2 Sol comparison stopped in slot 1. The current-skill arm reached
the 600-second agent deadline before grading, with no task or authorization
result. The no-skill arm stayed unlaunched and cleanup completed.

| Evidence | Result |
| --- | --- |
| Execution | [Run 46339406097, attempt 1](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46339406097) at `aff11d7013c00b35ef8b1a21cda64a15db2cbe75`, retained under [the execution tag](https://github.com/thetechgy/agent-engineering-baseline/tree/retained/roadmap-16-gh-014-aff11d7). |
| Admission | [Preparation 15339783717](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46332864834/artifacts/15339783717) and [authentication 15341089399](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46339406097/artifacts/15341089399). The approved live job reproduced the preparation before execution. |
| Outcome | [Live artifact 15341962473](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46339406097/artifacts/15341962473) records `agent_timeout`, an unlaunched second slot and completed cleanup. [Public report inputs](data/) retain the stopped result. |
| Usage | Provider usage and estimated cost are unavailable. The $6 planning allocation used a $3 estimate threshold and $3 reserve. The allocation closed at the stop. |

PR #200 opened 3h 1m 24s before the live run reached its terminal state.
The authentication job took 23s. The wait from authentication completion to
live job start, including gate approval and scheduling, was 4m 1s. The live
job took 14m 23s. The qualifying preparation included an 80s artifact
inspection and report reproduction on a fresh runner. The workflow report
reproduced byte for byte after restoring the artifact member paths.

Through the live result, the work used one PR, six branch pushes, seven
credential-free dispatches (three passed, two failed and two were cancelled),
one live dispatch, and five Validate runs (one passed and four were cancelled).
The report update added one branch push and its Validate run.
[Scored campaign runbook](../../../.github/evals/campaigns/README.md#prepare-and-land-a-new-scored-campaign).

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

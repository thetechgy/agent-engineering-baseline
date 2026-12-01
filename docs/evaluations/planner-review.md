# Skill evaluation planner review

**Recommendation.** Remove the weekly and post-Validate triggers from
**Plan skill evaluations**. Keep trusted-main manual planning available and keep
both automatic benchmark suites disabled. The recurring runs produce health
records for operators. The tracked automation reads plan artifacts only when
checking or reconciling automatic benchmark requests. Preserve the benchmark
eligibility checks, the Pages retention reference, and historical artifacts.

## What ran

Main at `8a0a201` still has all three triggers from PR #102. Both paid suites
have stayed disabled since introduction. The visible main-branch Actions
inventory from October 27 through December 1, 2026 had 99 successful workflow
runs, 94 after Validate and five scheduled. It had zero manual planner runs.
The two visible main benchmark runs since PR #102 merged had no planner request
ID in their titles. These counts describe workflow runs, including any with
skipped jobs. [Introducing PR](https://github.com/thetechgy/agent-engineering-baseline/pull/102) ·
[Planner run history](https://github.com/thetechgy/agent-engineering-baseline/actions/workflows/orchestrate-skill-evaluations.yml) ·
[Benchmark run history](https://github.com/thetechgy/agent-engineering-baseline/actions/workflows/benchmark-skills.yml) ·
[Policy](../../.github/evals/orchestration.json).

The December 1 scheduled and post-Validate runs each uploaded a plan with zero
requests and skipped dispatch. Both plans reported the same case counts and health dispositions. Podman
had ten cases and a reference that requires qualification. gh had 24 cases and
no qualifying standard measurement. Pester had five cases and was diagnostic
only in this workflow. The other ten deployed skills were listed as coverage
gaps. The planner's scope is the standard benchmark path. Scored campaigns and
the published decision cards have their own evidence, including for gh and
Pester. [Scheduled plan](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46629763670) ·
[Post-Validate plan](https://github.com/thetechgy/agent-engineering-baseline/actions/runs/46748455243) ·
[Public decision inputs](../../.github/evals/public-report-decisions.json).

## Who reads the records

| Record or output | Reader and use |
| --- | --- |
| Actions job summary and plan health rows | Operators can read the health table in Actions and download `record.json` for revision, validation, coverage, and source changes. No tracked reader turns these rows into alerts, public or private reports, or campaign selections. Actual operator use and external artifact downloads are unknown. |
| `has_requests` and `skill-evaluation-plan-<run>-<attempt>` | The dispatcher job is conditional on `has_requests`. It authenticates and reloads the plan, then reassesses eligibility before dispatching. The benchmark's `context` and `guard` reload the plan to bind an automatic request before approval and recheck eligibility immediately before inference. `prior_requests()` reads past plans and matches request IDs to benchmark run titles to suppress duplicates and unresolved requests. |
| `skill-evaluation-dispatch-<run>-<attempt>` | Operators can use the direct request-to-run correlation for recovery. The tracked reconciliation code uses prior plans and authenticated benchmark metadata. There is no tracked reader of the dispatch-response artifact. |
| `skill-benchmark-context-*` and `skill-benchmark-authorization-*` | The benchmark emits its eligibility decisions for operators. The planner's `stale_skip()` reads the applicable receipt alongside GitHub job steps to prove that a stale automatic request skipped inference before allowing a replacement. The separate benchmark operation receipt is available for operator inspection and has no tracked reader. |

[Planner workflow](../../.github/workflows/orchestrate-skill-evaluations.yml) ·
[Planner and reconciliation](../../.github/scripts/skill_orchestration.py) ·
[Benchmark workflow](../../.github/workflows/benchmark-skills.yml) ·
[Operator runbook](../../.github/evals/ORCHESTRATION.md).

The planner reads canonical history from `gh-pages`. The Pages publisher
independently reads `orchestration.json` and protects registered reference
observations from compact history pruning, including the Podman reference
registered by PR #103. Publication is triggered by Validate and Benchmark
skills. Manual benchmarks call the same `context` and `guard` commands for
scope and exact-main validation. Benchmark and qualification code also imports
shared artifact, Git, policy, and fingerprint helpers from the planner module.
The module is itself included in benchmark runtime fingerprints. These source
and policy dependencies give a recurring-trigger change a smaller impact than
removing the module, policy, or benchmark inputs. [Pages publisher](../../.github/scripts/skill_pages.py) ·
[Pages workflow](../../.github/workflows/publish-skill-report.yml) ·
[Benchmark smoke](../../.github/scripts/benchmark_smoke.py) ·
[Podman benchmark](../../.github/scripts/benchmark_podman.py) ·
[Podman qualification](../../.github/scripts/qualify_benchmark_podman.py) ·
[Benchmark runtime](../../.github/scripts/benchmark_native.py) ·
[Registered reference](https://github.com/thetechgy/agent-engineering-baseline/pull/103).

## What it would take to plan for every skill

1. Use the existing APM source inventory for all 13 skills. Give each skill a
   supported evaluation route with task-owned cases, fixtures, grading and a
   runtime. Reuse the campaign registrations for coverage where they already
   describe the required inputs. The current planner has three hard-coded
   suite definitions and does not read those registrations. Keep graders and
   controls outside the staged skill. [Campaign registrations](../../.github/evals/campaign-onboarding.json) ·
   [Shared campaign contract](../../.github/evals/campaigns/README.md).
2. Bind each route to its dataset, grader, fixtures, dependencies, execution
   profile, and evidence policy. Admit matching evidence before calling it
   fresh. Keep diagnostic-only work, human review, and missing or incompatible
   evidence visible in the plan. The existing per-skill source hashes detect
   changes, but they cannot establish what was measured. [Snapshot and qualification logic](../../.github/scripts/skill_orchestration.py).
3. Revisit automatic requests only if there is a named operator and a recurring
   decision they need to make. Each dispatchable suite needs a qualified
   current-policy reference, reviewed case and concurrency ceilings, a supported
   benchmark scope, and tested approval and reconciliation paths. Today the
   policy, intent validation and dispatch limits explicitly cover two suites.
   Keep any future activation separate from coverage onboarding. [Activation and recovery requirements](../../.github/evals/ORCHESTRATION.md).

Item 19 records the recommendation for review. Removing the triggers requires
owner approval and would stop capturing health after each main validation.
Manual planning can still select requests if a suite is enabled in the future.
The sampled artifacts establish the health output. Workflow status and tracked
source leave actual operator usage unknown.

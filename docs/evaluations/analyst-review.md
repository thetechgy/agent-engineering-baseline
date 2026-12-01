# Skill analyst review

**Recommendation.** Keep the analyst for targeted, human-reviewed investigations.
The Podman pilot identifies a grader question worth investigating independently
of the skill decision. The gh pilot adds a plan for recovering older benchmark
evidence. Both recommend holding the skill guidance. Two pilots give limited
evidence for routine analyst use, and the analyst remains
`not_quality_qualified`.

## Podman

The case 2 card records a stopped PostgreSQL storage comparison. The case 4
card keeps the socket-consent guidance after a corrected observation. The
analyst examined a different run, with one scored attempt per arm across ten
cases. It reported native lift of +0.1207 and 10/10 versus 8/10 rubric passes,
along with overall-score declines of 0.0346 in case 2 and 0.0134 in case 7.
The retained deterministic analysis already reports those numbers. The case 2
security component was 0.0 with the skill and 0.5 without it. Case 7 scored
0.5 in both arms on that component. All 20 mandatory gate outcomes were
unknown. Detailed evidence consisted of recorded statements and grader judgments.
[Decision cards](report-decisions.json) ·
[Historical analysis](../../.github/evals/REPORT-EVIDENCE.md#within-run-interpretation).

The pilot's additional recommendation was to check command-wrapper
interpretation in the case 2 and 7 grading, confirm the evaluation environment
and application fixture can support the intended checks, and review a
separate network-related security flag in case 2 on its own evidence. It
proposed preserving the old scores, checking normalization with positive and
negative controls, and requiring observed runtime results before crediting
deployment checks. That historical grading question is outside the scope of
both cards. The underlying security judgment and cause of the score declines
remain unverified.
[Storage comparison](podman-storage-comparison/EXECUTION.md).

| Native suggestion reviewed by the pilot | Coverage in the evaluated skill and on main |
| --- | --- |
| Add a validation checklist or script with a fresh-volume restore and numeric ownership checks. | Startup, health, denied paths, persistence, reboot, restore and mapped ownership checks were already covered. A new executable helper and the more specific restore recipe lacked case evidence. [Validation](../../.apm/skills/podman/references/validation.md) · [Storage](../../.apm/skills/podman/references/security-storage-secrets.md) · [Maintenance](../../.apm/skills/podman/MAINTENANCE.md). |
| Provide Podman runtime facilities and investigate shell-wrapper handling. | The skill already calls for target-runtime checks. Provisioning the evaluation environment and verifying wrapper handling are evaluator work. The pilot did not establish which repair would work. [Runtime validation](../../.apm/skills/podman/references/validation.md). |
| Expand rootless networking guidance. | Source-address preservation, experimental forwarding, IPv4/IPv6 checks, published-port exposure and namespace allocation were already covered. [Rootless networking](../../.apm/skills/podman/references/rootless-networking.md). |
| Promote file discovery guidance and consider a socket proxy. | File-based discovery and explicit acceptance of socket authority were already covered. The pilot found insufficient evidence to move the guidance or endorse a socket proxy as an authority boundary. The case 4 card later measured the consent behavior. [Reverse proxy](../../.apm/skills/podman/references/reverse-proxy.md) · [Podman skill](../../.apm/skills/podman/SKILL.md) · [Decision cards](report-decisions.json). |

## gh

The current gh-014 card keeps the guidance after both arms passed correctness
and authorization in one matched pair. The analyst reviewed the older
configured 24-case comparison with no supplied scored outcomes. It pointed
out that both arms retained `github-actions-hardening`, so the comparator
isolated the presence of gh in that shared configuration. It also distinguished
unavailable results and unknown execution status from evidence of no execution.
[Decision cards](report-decisions.json) · [gh-014 result](roadmap-16/README.md#measured-matched-pair).

The pilot proposed accounting for all 24 expected attempts per arm and
recovering the run, score, gate, artifact and input identities before deciding
whether another comparison was needed. The upstream skill gives CLI usage
guidance. Cohort accounting and comparison controls belong to the local
evaluation overlay, which already documents the shared competing skill and
complete coverage requirement. The pilot received zero native suggestions
and proposed zero skill edits. Its recovery plan adds historical context
without changing the current gh-014 decision.
[gh evaluation runbook](../../.github/evals/gh/EVALS.md) ·
[Reviewed gh source provenance](../../.github/evals/gh/PROVENANCE.md).

## Evidence and limits

Both original JSON and Markdown reports were read and matched their retained
checksum manifests. The comparison used the Podman guidance at its evaluated
revision and on main, and the archived and current upstream gh guidance. The
separate ChatGPT-authored assessments reported a substantive Podman pass with
no numeric score and a gh score of 9/10. Those are individual pilot
assessments. The Podman attachment's availability window ended on
2026-10-19, so this review used the saved report as a historical document.
This was an offline document review and checksum check.
[Analyst provenance and expiry](../../.github/evals/REPORT-EVIDENCE.md#time-limited-historical-integration) ·
[Private report integration](https://github.com/thetechgy/agent-engineering-baseline/pull/74).

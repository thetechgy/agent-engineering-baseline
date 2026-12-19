# Agent engineering baseline

[![Validate CI](https://github.com/thetechgy/agent-engineering-baseline/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/thetechgy/agent-engineering-baseline/actions/workflows/validate.yml)
[![Dependabot](https://img.shields.io/badge/Dependabot-enabled-025e8c?logo=dependabot)](.github/dependabot.yml)
[![Bootstrap shells: PowerShell 7 and Bash](https://img.shields.io/badge/Bootstrap_shells-PowerShell_7_%7C_Bash-5391FE?logo=powershell&logoColor=white)](#get-started)
[![License: MIT](https://img.shields.io/badge/License-MIT-2E7D32)](LICENSE)

## Purpose

I use this repo to maintain the instructions and skills I use with Codex CLI and GitHub
Copilot CLI, both at work and for personal projects like my homelab. I'm a systems
engineer working mostly in infrastructure and security, with a lot of PowerShell
scripting and module development.

I wanted one place to manage that setup instead of maintaining it separately for each
CLI. Projects can still have their own instructions. If you do similar work, feel free
to use this as a starting point and adapt it.

A **skill** is a set of instructions and references for a particular kind of work. Mine
cover:

- **PowerShell:** module development, Pester 6 testing, and simplifying code.
- **Infrastructure:** Ansible and Podman.
- **Security and Git:** agent safety, GitHub Actions hardening, dependency updates,
  accessibility, commits, and GitHub CLI usage.
- **Microsoft documentation:** API references and offline Graph lookups.

Most skills are imported or adapted from other projects; the Pester 6 skill is one I
wrote. Browse the [installed skills](.agents/skills/) or
[locally maintained sources](.apm/skills/) to see what's included.

The [shared instructions](.apm/instructions/personal.instructions.md) tell agents to
inspect the repo, keep changes focused, preserve unrelated work, and report what they
actually verified. Commits, pushes, and other remote changes require approval. Project
instructions can add more specific requirements.

## How it works

[Microsoft Agent Package Manager (APM)](https://microsoft.github.io/apm/) handles
installation and generates the configuration for both CLIs. The [manifest](apm.yml)
lists the skills, shared instructions, and Microsoft Learn connection. See the
[APM command reference](https://microsoft.github.io/apm/reference/) for its native
commands.

Microsoft Learn uses **Model Context Protocol (MCP)** to let agents search official
Microsoft documentation. There's also an offline Microsoft Graph reference skill.

The bootstrap scripts verify and install a pinned APM CLI. Each reviewed baseline
commit declares the exact revisions of its imported skills. See
[Security and safety](#security-and-safety) before running the scripts.

GitHub Actions checks PRs and pushes to `main`, including scripts, generated files,
skill quality, and installation tests on Windows and Ubuntu.
[Validation results](https://github.com/thetechgy/agent-engineering-baseline/actions/workflows/validate.yml)
are public. Paid behavioral evaluations require separate approval. A
[weekly update workflow](.github/workflows/update-baseline.yml) proposes changes through
PRs; nothing auto-merges.

## Get started

The supported targets are Windows 11 x86_64 with the latest stable PowerShell, and
Ubuntu 26.04 LTS x86_64 or arm64 with Bash. Install PowerShell 7 separately from the
Windows-provided Windows PowerShell, and install your agent CLI separately. You'll
need network access to releases/dependencies or a mirror. Bash needs `curl`, `tar`,
and `sha256sum`.

**Before installing:** Default bootstrap trusts bundled executables and transitive MCP
servers. Select a reviewed baseline commit to get its pinned skill revisions.
Ordinary reinstall retains matching destination locks. Review the
[security details](#security-and-safety). User scope changes your shared agent
configuration; project scope changes the current project.

From the baseline checkout, on Windows:

```powershell
./scripts/Bootstrap-Baseline.ps1 -WhatIf # preview: local metadata only
./scripts/Bootstrap-Baseline.ps1         # user scope, the default
./scripts/Bootstrap-Baseline.ps1 -Scope Repo
```

On Ubuntu:

```sh
./scripts/bootstrap.sh --dry-run  # preview: local metadata only
./scripts/bootstrap.sh            # user scope, the default
./scripts/bootstrap.sh --repo
```

Project scope uses your **current directory**, not the script's directory. To install
into another project, run the wrapper from there:

```powershell
Set-Location C:\work\target-project
& C:\work\agent-engineering-baseline\scripts\Bootstrap-Baseline.ps1 -Scope Repo
```

```sh
cd /path/to/target-project
/path/to/agent-engineering-baseline/scripts/bootstrap.sh --repo
```

The wrapper uses the APM pins from its own checkout and installs the immutable
root-package revision in [`.baseline-package-ref`](.baseline-package-ref) by
default. Set `BASELINE_PACKAGE_REF` to install a different reviewed baseline
revision. Reinstalling an unchanged reference keeps the destination's locked
baseline commit. See [deliberate updates](#install-and-update-deliberately).

Both bootstraps select the reviewed version in [`.apm-version`](.apm-version).
For existing 0.37.0 destinations, rerun bootstrap at the same scope. Destinations
that still use 0.36.1 follow the one-time
[scoped reset and rollback backup](docs/apm-0370-qualification.md#reset-an-existing-destination).

Both scopes deploy instructions and skills to Codex and Copilot. Microsoft Learn is available to Codex in trusted
projects. For the canonical baseline URL, user bootstrap also installs the Copilot Learn package from the local
bootstrap checkout. Keep that checkout at the reviewed revision and path for reinstalls. Its server ID is
`microsoft-learn-copilot`. Custom package URLs install the package specified by the caller.
APM maintains the following state and CLI instruction sources:

| Scope | APM state | Instructions | MCP configuration | Skills |
| --- | --- | --- | --- | --- |
| User | `~/.apm/apm.yml`, `~/.apm/apm.lock.yaml`, `~/.apm/config.json` | Codex: `~/.codex/AGENTS.md`; Copilot: `~/.copilot/instructions/personal.instructions.md` | `~/.codex/config.toml`, `~/.copilot/mcp-config.json` | `~/.agents/skills/*` |
| Project | `./apm.yml`, `./apm.lock.yaml`, `./apm_modules/` | Both: `./AGENTS.md`; Copilot also: `./.github/instructions/personal.instructions.md` | `./.codex/config.toml` | `./.agents/skills/*` |

With APM 0.35.0, user-scope compilation also generates `~/.copilot/AGENTS.md`.
Local discovery with Copilot CLI 1.0.103 selected the modular user instruction above,
not that generated root file. At project scope it discovered both `AGENTS.md` and
the modular instruction. For these baseline inputs, native compilation removes
the redundant `.github/copilot-instructions.md`; it does not generate a user
`~/.copilot/copilot-instructions.md`. Generated-file checks establish delivery;
they do not by themselves establish what a CLI loads.

### Install and update deliberately

Ordinary bootstrap uses native `apm install` followed by compilation. Matching
locked revisions stay fixed even when upstream branches move. New or changed
dependency declarations resolve natively. Missing locks require new resolution;
a selected install does not reconstruct unrelated packages' lock entries, even
when their declarations and deployed files remain. Restore the reviewed lock in
an existing multi-package destination rather than treating bootstrap as lock
repair. Malformed YAML, an invalid dependency section, and unresolved Git
conflict markers fail validation.

The reviewed APM CLI can reconcile a valid lock entry whose resolved commit disagrees
with an exact pin. Keep the destination manifest and lock, rerun bootstrap at
the same scope with the reviewed baseline commit, and verify the destination
commit and deployed file hashes against the reviewed values. If bootstrap
reports incompatible immutable requirements for the same skill path, select
reviewed package versions that agree on the commit or use separate destinations.
Keep the existing lock so unrelated package records are available on retry.

**Adopt a specific reviewed baseline commit:** set the existing override to a
full commit SHA, then run bootstrap for the intended scope. For example:

```sh
export BASELINE_PACKAGE_REF='https://github.com/thetechgy/agent-engineering-baseline.git#<reviewed-commit>'
./scripts/bootstrap.sh --global  # or --repo from the destination project
```

```powershell
$env:BASELINE_PACKAGE_REF = 'https://github.com/thetechgy/agent-engineering-baseline.git#<reviewed-commit>'
./scripts/Bootstrap-Baseline.ps1 -Scope Global # or Repo from the destination project
```

Replace `<reviewed-commit>` with the reviewed commit SHA. **Reuse this override on
every bootstrap invocation**, or persist it in your own shell configuration for
future sessions. These assignments persist only in the current shell. Without an
override, bootstrap selects the reviewed full-SHA reference in
`.baseline-package-ref`; fetching newer wrapper code alone does not update an
unchanged locked baseline. Changing the baseline ref adopts its instructions/local
skills and any changed dependency declarations; unchanged transitive declarations
retain their destination locks. It does not import the new baseline's source
lockfile.

`.baseline-package-ref` is the reviewed release pointer for the root package. A
Git commit cannot contain its own hash, so package-input changes are reviewed and
committed first; a later reviewed commit advances this file to that exact earlier
commit. The pointer update must not also change the package inputs it approves.
An explicit branch or tag override is an operator-chosen mutable resolution mode,
not byte approval. `--trust-bin` permits APM to deploy executable assets selected
by that graph; it does not independently verify an override's bytes. Prefer a full
commit SHA.

**Deliberately refresh a branch-based installation:** use the reviewed executable
reported by bootstrap. A scoped refresh can advance a baseline selected by
`#main` and refresh mutable dependencies in older baseline revisions. The paths
below are the defaults. Adjust them for `APM_INSTALL_DIR` and select the
baseline reference you intend to retain.

On Ubuntu:

```sh
apm_path="$HOME/.local/bin/apm"
baseline_ref="${BASELINE_PACKAGE_REF:-https://github.com/thetechgy/agent-engineering-baseline.git#main}"
# User scope, for the canonical baseline URL:
copilot_ref="$(pwd -P)/packages/copilot-learn"  # Run from the bootstrap checkout.
"$apm_path" install --global --update --target codex,copilot --trust-bin --trust-transitive-mcp "$baseline_ref" "$copilot_ref"
"$apm_path" compile --global
# Repository scope, from the destination project:
"$apm_path" install --update --target codex,copilot --trust-bin --trust-transitive-mcp "$baseline_ref"
"$apm_path" compile --target codex,copilot
```

On Windows, with the latest stable PowerShell:

```powershell
$apm = Join-Path $env:LOCALAPPDATA 'Programs/apm/bin/apm.cmd'
$baselineRef = if ($env:BASELINE_PACKAGE_REF) { $env:BASELINE_PACKAGE_REF } else {
    'https://github.com/thetechgy/agent-engineering-baseline.git#main'
}
# User scope, for the canonical baseline URL:
$copilotRef = (Resolve-Path './packages/copilot-learn').Path  # Run from the bootstrap checkout.
& $apm install --global --update --target codex,copilot --trust-bin --trust-transitive-mcp $baselineRef $copilotRef
& $apm compile --global
# Repository scope, from the destination project:
& $apm install --update --target codex,copilot --trust-bin --trust-transitive-mcp $baselineRef
& $apm compile --target codex,copilot
```

Run only the pair for your intended scope and stop if installation fails. The
positional package scopes refresh to the baseline and its dependency subtree;
with a valid destination lock, independent unrelated packages retain their locked
commits. Shared dependency identities can affect other consumers, subject to
APM's native conflict rules. Both trust flags are enabled in these commands.
Inspect the resulting commits and deployed configuration before use. A refresh
resolves upstream dependencies and writes the destination lock. To limit a
refresh to the baseline subtree, use the positional package command above.

The daily freshness report detects skill changes. Maintainers propose pin updates
in review PRs. The weekly updater proposes CLI and generated-output changes within
its existing allowlists. To adopt a reviewed skill update, select the new reviewed
baseline commit.

### Reinstall when adopting APM 0.35

An in-place upgrade from APM 0.34 to 0.35 is unsupported here. Existing skills
lack the installation-local deployment receipts required by 0.35; bootstrap can
report success while removing dependency skills. This personal baseline uses a
manual clean reinstall instead of maintaining a version migration path. Bootstrap
does not detect or repair the old installation automatically.

For my user-scope installation, all skills come from this baseline. Close agent
sessions, then move the deployed skills aside as a backup. On Windows:

```powershell
$skills = Join-Path $HOME '.agents/skills'
$backup = "$skills.pre-apm-0.35-$([Guid]::NewGuid().ToString('N'))"
Move-Item -LiteralPath $skills -Destination $backup -ErrorAction Stop
```

On Ubuntu:

```sh
skills="$HOME/.agents/skills"
backup="$skills.pre-apm-0.35-$(date -u +%Y%m%dT%H%M%SZ)"
mv -T --no-clobber -- "$skills" "$backup"
```

After the move succeeds, rerun the appropriate bootstrap command above. Keep APM
metadata and the Codex/Copilot configuration in place so their settings survive.
The missing skills are deployed afresh and APM establishes its own receipts.
This recipe assumes the entire skills directory belongs to this baseline; it is
not a reset procedure for an installation containing other sources or local edits.
For project scope, use the target project's `.agents/skills` directory and the
repository-scope bootstrap command.

Before removing the backup, confirm every expected skill is present, exercise the
Microsoft Graph launcher, rerun bootstrap, and run `apm audit --ci` interactively
from the APM metadata directory (`~/.apm` for user scope, the project root for
project scope). Keep the backup if any check fails. Native Windows reinstall
behavior has not been verified; see the PR's platform validation results.

### Example: maintain a PowerShell module

For a routine change, I might ask:

> This module accepts an empty server name and fails later with an unclear error.
> Review the code, project instructions, and supported PowerShell versions.
> Fix the validation on a new branch without changing valid calls or unrelated
> code. Use the PowerShell module and Pester 6 skills, test empty and valid input,
> and run the relevant checks. Tell me what changed, what passed, and what you
> couldn't verify. Don't commit or push.

For Microsoft APIs, match examples to the project's SDK version and hosting model.
Verify deployment behavior and recovery separately; an agent's answer isn't evidence
that infrastructure works.

### Options and troubleshooting

| Variable | Effect |
| --- | --- |
| `APM_INSTALL_DIR` | CLI command directory; defaults to `~/.local/bin` on Ubuntu and `%LOCALAPPDATA%\Programs\apm\bin` on Windows. Windows uses its parent as the installation root. |
| `APM_RELEASE_BASE_URL` | Authoritative HTTPS mirror on all platforms; `file://` mirrors work on Ubuntu only. Downloads use no credentials and never retry against the public source. |
| `APM_NO_DIRECT_FALLBACK=1` | Requires a configured mirror. |
| `BASELINE_PACKAGE_REF` | Overrides the reviewed full-SHA root-package reference. Branch/tag overrides are mutable operator choices. |

`--cli-only` or `-CliOnly` installs just the reviewed APM CLI. Preview (`--dry-run` or
`-WhatIf`) checks local metadata without downloading, executing, or changing anything.

On Ubuntu, rerun bootstrap after moving the installation tree because its
command link uses an absolute path. After a forced kill, confirm bootstrap has
stopped before removing the diagnostic's `lib/apm/.lock`. Windows uses relative
`bin\apm.cmd`, a named mutex, PowerShell 7 HTTPS downloads, and process/User PATH updates.
User PATH failure is a warning; both wrappers warn about other commands masking APM.

Bootstrap sets `VERSION=<pin>` to avoid release lookup. Don't use `apm self-update`; it
replaces the reviewed CLI. An unscoped-instructions warning and this MCP warning are
expected:

```text
[!] MCP dependency 'microsoft-learn': unknown key(s) preserved in extra: enabled_tools
```

See the [PowerShell](scripts/Bootstrap-Baseline.ps1) and
[Bash](scripts/bootstrap.sh) wrappers for diagnostics.

## Security and safety

I treat agent tooling like other dependencies: review updates, check what gets
installed, and limit what it can access. The checks here help, but don't replace
approvals or reviewing code from other projects.

### Prompt injection and operating boundaries

Files, tool results, documentation, and test inputs can contain instructions that try to
redirect an agent, expose secrets, or trigger actions you didn't approve. The
[shared rules](.apm/instructions/personal.instructions.md) tell agents to treat these
sources as untrusted. They can't override your instructions or authorization.

Rules in a prompt aren't enforcement. Keep sandboxing and approval controls enabled,
limit access to credentials, and review actions that affect code, infrastructure, or
remote systems.

### Reviewed upstream changes and installation trust

**The repo and your installation have different update boundaries.**

- **This repo:** [`.baseline-package-ref`](.baseline-package-ref) selects the
  reviewed root-package commit. [`apm.lock.yaml`](apm.lock.yaml) records the
  reviewed dependency revisions, files, launchers, and hashes. Updates to `main`
  need a PR and review; they don't auto-merge. Ignored Graph indexes and binaries
  still have lockfile and audit checks.
- **Your installation:** its own manifest and lock govern the result. Ordinary
  bootstrap retains matching locks, including an unchanged baseline branch ref.
  In a fresh destination, a reviewed baseline commit selects the exact commits
  declared for all seven imported skills, including the six msgraph platform
  executables. Upstream branch movement leaves those selections fixed. The current
  skill graph has no further mutable Git dependencies. APM resolves the graph
  from the declarations and creates the destination lock. The source lock's hashes
  are review and validation evidence. Bootstrap uses native APM installation and
  does not enforce those hashes against the destination on each run.

Review the destination's manifest, resolved skills, executable assets and source
overrides. `--trust-bin` remains necessary for `msgraph`: APM 0.35.0 can exit zero
without it while omitting the skill's platform binaries. Package approvals alone
do not replace noninteractive bin consent; adding destination approval policy is
outside this change.

`--trust-transitive-mcp` temporarily remains and trusts self-defined MCP servers
across the **whole dependency graph**, not just Microsoft Learn. This is broader
trust than desired and **not a completed security remediation**. The reviewed
Learn declaration still specifies HTTP transport, `https://learn.microsoft.com/api/mcp`,
and exactly `microsoft_docs_search`, `microsoft_docs_fetch` and
`microsoft_code_sample_search` through both clients' intended allowlists.

APM 0.35.0 automatically trusts the baseline's direct-package Learn declaration
without the blanket flag. Nevertheless, Copilot lifecycle probes demonstrated
success with a preserved but incorrect local endpoint, and deletion of edited
connections during stale cleanup. Codex rejected the corresponding edited
connection. Retaining today's flags does not fix those native risks, and an exit
code of zero alone does not establish complete installation or correct native
settings. Preserve user changes and inspect deployed functionality; do not use
`--force` to take over foreign configuration.

[Issue #88](https://github.com/thetechgy/agent-engineering-baseline/issues/88)
tracks safe native MCP trust narrowing **and** reviewed transitive reproducibility
for fresh installations. It includes the tagged source evidence, reproduced
limitations and Windows/Ubuntu acceptance criteria.

To migrate from a branch-based installation, set `BASELINE_PACKAGE_REF` to
a reviewed baseline commit containing the pins and run bootstrap in the original
scope with its existing destination lock. Reusing the same locked baseline
revision retains its declarations.

The freshness report compares each pinned skill directory with upstream. For a
pin bump, review the directory diff, plus all six executable hashes for msgraph.
Update the full SHA in `apm.yml` in a maintainer PR and regenerate with the reviewed
APM CLI using `scripts/apm_regeneration.py --mode refresh`. Check that unrelated
revisions stay fixed. The existing Ubuntu and Windows PR jobs compare installed
files and destination locks against the reviewed lock across fresh install,
ordinary reinstall and migration in both scopes.

### Verified tooling and reviewed refreshes

The wrappers never rely on an existing `apm` from PATH. They use the release in
[`.apm-version`](.apm-version), the root package selected by
[`.baseline-package-ref`](.baseline-package-ref), and six reviewed SHA-256 hashes
in [`.apm-checksums`](.apm-checksums), covering three archives and their
executables.
Downloads use no credentials. Bootstrap rejects unsafe or incomplete bundles, checks the
executable and version, and runs it by absolute path. Matching hashes prove integrity
against the reviewed values, **not** that the code is safe.

The previous installation stays available until the new one is activated. Cleanup checks
ownership and paths, avoids unmarked directories, links, and Windows reparse points, and
rejects concurrent runs. Another process with write access to the installation root is
outside these protections.

The update workflow uses the previously reviewed CLI. It checks new archives against
upstream hashes and inspects their layouts **without running the candidate**. Generated
changes are restricted to approved paths; a separate job opens the PR without executing
changed content. Normal PR validation runs the candidate CLI. Before merging, review the
release and date, all hashes, dependency changes, generated files, and CI.

### Daily dependency review

[Dependency freshness](https://github.com/thetechgy/agent-engineering-baseline/actions/workflows/dependency-freshness.yml)
runs daily at 13:43 UTC and supports manual dispatch. Its first default-branch run
creates one bot-owned **Dependency freshness and upgrade review** issue. The issue
holds the current inventory and review evidence; its workflow-health link exposes
failed or interrupted collection. Reports are also retained as seven-day artifacts.
Find the issue through [its title](https://github.com/thetechgy/agent-engineering-baseline/issues?q=is%3Aissue+%22Dependency+freshness+and+upgrade+review%22+in%3Atitle)
and subscribe to receive material-change comments through your GitHub notification
settings. The publisher also links the issue from its job summary.

Freshness and management policy are separate. An outdated component can remain on
an intentional hold or belong to another updater. Pinned APM skills use directory
comparisons so unrelated upstream commits do not signal a skill change.
Dependabot proposes Actions and Python updates. Those
dependencies are omitted from this issue and its upstream polling and alerts;
local pin and hash checks remain enforced. Python coverage applies only to
`.github/requirements`, including its transitive dependencies, and does not
include the evaluator or SkillSpector frozen locks. The existing reviewed weekly
APM update workflow remains responsible for CLI/hash refreshes and generated
outputs. Authored skill pins are reviewed in maintainer PRs.

The report monitors direct tooling and the explicitly constrained Harbor, OpenAI
and Pydantic compatibility group. It extracts pins from existing installation,
requirements, policy and manifest files; it does not copy version literals into
the [monitoring metadata](.github/dependency-freshness.json). Evaluator/scanner
transitives remain governed by their owning frozen locks. Container digests, Debian
snapshots, Python/model selectors and CLI fixture contracts retain their distinct
reproducibility boundaries; no OS package or container vulnerability scan is added.

Release metadata and public GitHub advisories provide evidence, not upgrade
approval. The report preserves advisory source, package/ecosystem, severity,
affected/fixed versions and GitHub's affected-version query result. A version match
does not establish platform applicability or exploitability; modified evaluators
retain build uncertainty. Publisher and GitHub-reviewed severities can differ.
Missing mappings, failed queries and incomplete pagination stay unknown. Security
mentions in release notes are signals rather than confirmed vulnerabilities. No
matching advisory is not a comprehensive safety assessment.

The issue body changes only with findings. Notification comments identify new
security or compatibility risks and newly outdated direct pins; routine drift
within held groups stays visible without a comment. Stable evidence markers on
bot comments prevent repeated notifications. Maintainer comments are preserved.
Multiple marker issues or a closed tracking issue stop publication for manual
correction. Do not delete notification markers if their alerts should remain
deduplicated. No dependency pins or upgrade PRs are generated by this report.

Discovery has read-only permissions and never executes upstream assets. A separate
default-branch job has only the issue-write permission needed for publication,
validates the data against its trusted inventory, and renders it independently.
Validated partial results can update the issue while discovery remains failed;
catastrophic failures retain the prior snapshot with a failing workflow status.
The publisher rejects superseded revisions. Neither job receives an API key or
extra advisory credential; public publisher-advisory queries are unauthenticated.
HTTP failures emit bounded, credential-safe diagnostics that distinguish primary
and secondary rate limits, authentication, authorization, and unclassified errors.
Only allowlisted numeric rate/retry fields and validated request IDs are logged;
raw response bodies and arbitrary headers are omitted. A confirmed exhausted
GitHub request budget defers remaining lookups using that authentication mode for
the run. Deferred sources remain unknown, successful findings are retained, and
discovery still fails. Authentication and workflow permissions are unchanged.

To inspect pins offline or run read-only discovery locally with Python 3.11+:

```bash
python3 -I -B .github/scripts/dependency_freshness.py inventory
report_root="$(mktemp -d)"
python3 -I -B .github/scripts/dependency_freshness.py check --output "$report_root/report"
```

An optional `GH_TOKEN` can avoid public API rate limits; never put it in commands,
reports or committed files. Exit 0 means configured lookups completed, 1 means a
validated partial report, and 2 means the report could not be safely produced.
Neither success nor a newer stable release establishes upgrade safety.

Maintenance: add an explicit metadata entry and targeted extraction assertions for
a new direct tool, including its official release source, package identity where
available, ownership/hold and validation requirements. Run the offline freshness
tests and a read-only smoke test. New arbitrary installer forms are not discovered
automatically. The bounded monitor is not a general dependency parser. Release
excerpts are selective; review the full pin-to-candidate comparison for intervening
changes. Evaluation upgrades require coordinated qualification and preservation of
historical tools, scoring and policy identities.

### Documentation access and privacy

The [Microsoft Learn MCP server](https://learn.microsoft.com/en-us/training/support/mcp)
at `https://learn.microsoft.com/api/mcp` is free and unauthenticated; model usage still
follows your agent plan. Both CLIs can use only `microsoft_docs_search`,
`microsoft_docs_fetch`, and `microsoft_code_sample_search`. Endpoint and tool changes
need manifest review.

Queries and fetch URLs leave your machine. Use only public API names and minimal
nonsensitive context, **never** secrets or private source. The lockfile pins the
connection and tool list, not the remote service or its results. Treat results as
untrusted reference material, and match examples to the installed SDK and hosting model.

If Learn isn't available, use an already authorized source or report the limitation.
Running fallback tools such as `npx @microsoft/learn-cli` or a global npm install
requires approval. The upstream MIT notice is retained in shared instructions and
generated outputs.

### CI permissions, credentials, and dependency checks

Validation uses read-only repository access without retained checkout credentials.
The Linux and Windows jobs acquire the exact Pester and PSScriptAnalyzer pins from
the official PSGallery through PowerShellGet. If PSGallery is absent, CI registers
the standard default and verifies its HTTPS source before trusting it; existing
repositories are preserved. Download failures receive at most
four attempts with 5, 15, and 30 second backoff; integrity, configuration, and
version/provenance failures terminate immediately. Both modules are imported from
their verified installation paths. Acquisition diagnostics omit raw provider text;
a final official-endpoint probe describes a later observation, not the original
HTTP response. Main producers and diagnostic reruns are retained; only initial
validation runs for the same PR supersede one another.

GitHub Actions are pinned to commit SHAs; Python dependencies use hashed or frozen
locks. Both evaluation workflows install Compose 5.8.1 through the shared
[checksum-first helper](.github/scripts/setup-compose.sh), verifying reviewed
release bytes before execution in an isolated temporary Docker CLI configuration.
Its always-run cleanup removes only that installation. Historical evidence keeps
its recorded Compose version; changed versions use separate benchmark policy
identities and are not directly comparable.
PowerShell Gallery modules have version pins but no native hash pins.

Paid evaluation requires approval through `skill-benchmark`, and only the live step
receives the API key. History and Pages jobs don't get it or execute skills; history
accepts only approved numeric metrics. Reports and temporary tools stay outside the
checkout. Don't put reports or `BENCHMARK.md` in either APM-managed skill collection.

Codex can access its key inside the evaluation container. Review the branch, workflow,
skill, cases, and inputs before approval. Upload filtering and redaction are best
effort; they cannot guarantee secrets won't leak, including in encoded output. Treat all
evaluation inputs and outputs as untrusted.

<!-- rumdl-disable MD033 -->
<details>
<summary>Repository CI settings and Python lock maintenance</summary>

In **Settings > Actions > General**, keep default permissions read-only and retain
selected-action and full-SHA requirements. Allow GitHub-owned actions and these
exact external references:

<!-- external-action-requirements:start -->

```text
astral-sh/setup-uv@68559e99cc807c1eb7e9238fd43a15bba460eec2
astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951
benchmark-action/github-action-benchmark@4322e5726e6334590d251fc4f92bec0efafc45dc
```

<!-- external-action-requirements:end -->

Missing entries prevent jobs from starting. CI checks that this list matches the
workflows; keep live repository settings synchronized.

When updating an external action, update its workflow references and this list
together. Add the new exact SHA to the live allowlist before validating the PR.
Remove a superseded SHA after the last workflow using it has been updated on
`main`. Branches using a removed SHA must refresh from `main` before rerunning
their workflows. Workflows bound to existing evaluation evidence still use the
setup-uv v10.3.3 pin for reproducibility.

Enable **Allow GitHub Actions to create and approve pull requests** for update PRs.
The workflow never submits an approving review. For token-created PRs, a maintainer
with write access must select **Approve workflows to run** after reviewing the
candidate, then require all validation checks before merging. See
[GitHub's token-triggered workflow behavior](https://docs.github.com/en/actions/concepts/security/github_token).

SkillSpector uses its scanner-owned compatible frozen lock; Semgrep and rumdl
use reviewed hashed locks in [.github/requirements](.github/requirements). See the
[issue #95 assessment](.github/evals/DEPENDENCY-REFRESH-95.md) and
[follow-up qualification](.github/evals/FEASIBLE-REFRESH-95.md) and
[scanner modernization evidence](.github/evals/SCANNER-MODERNIZATION-95.md) for adopted updates,
holds and validation limits. CI rejects unverified Python
installers and records tool versions and dependency inventories. Use uv 0.13.12
for requirements lock maintenance. Semgrep installation requires wheels; regenerate its lock for Python
3.13 and the Linux x86_64 / glibc 2.34 wheel floor:

```bash
uv pip compile --python-version 3.13 --python-platform x86_64-manylinux_2_34 \
  .github/requirements/semgrep.in --output-file .github/requirements/semgrep.txt \
  --no-header --no-annotate --generate-hashes --only-binary :all:
```

For rumdl, substitute `rumdl` in both paths and retain its existing
`x86_64-unknown-linux-gnu` target. Review dependency changes and rerun validation.
Dependabot uses pip-compile when proposing Python updates. Before merging,
regenerate both affected `.in`/`.txt` pairs with the pinned uv compiler and
platform targets above, review the dependency diff, and run scanner and lint
contracts. Keep wheel-only, hash-verified installation enabled. Major updates
remain separate PRs; minor and patch proposals are grouped weekly.
These locks cover Python artifacts, not every underlying OS or build tool.

The Semgrep 1.190.0 lock uses the patched OpenTelemetry 1.45.x stack.
Dependabot alerts for MCP and wcmatch remain open while Semgrep requires
MCP 1.29.0 and wcmatch 8.x. The scanner runs local scans with bounded execution.
Recheck [the MCP release constraint](https://github.com/semgrep/semgrep/issues/11992)
and [the wcmatch release constraint](https://github.com/semgrep/semgrep/issues/12098)
before refreshing the lock.

Semgrep version freshness uses official PyPI metadata, matching the package
installation source. Its GitHub release notes/tags and advisory checks remain
separate evidence; a PyPI patch can precede a public GitHub tag. See the
[Semgrep 1.182.1 assessment](.github/evals/SEMGREP-1.182.1.md) for artifact
verification, scanner comparisons, and residual MCP dependency risk.

Maintained evaluation setup pins uv 0.13.12. Evidence-bound workflows retain
uv 0.13.7, 0.13.8, 0.13.9, or 0.13.10 and their reviewed interpreter download identities.
Native benchmarks, private reviews and scanner environments use
managed Python 3.13. Static quality and public data use Python 3.14.10. Native
receipts record the resolved patch version for replay.

</details>
<!-- rumdl-enable MD033 -->

## Maintaining the baseline

If you're only installing this setup, you can skip this section. To maintain the
collection, change `.apm/` sources or `apm.yml` and regenerate with APM. Don't edit
installed `.agents/skills/`, generated instructions, MCP config, or lock metadata
directly.

Repository review guidance lives in
[`baseline-review.instructions.md`](baseline-review.instructions.md). Pinned APM
0.35.0 discovers this root source during local compilation and generates it into
the shared `AGENTS.md`. Copilot CLI discovers that file and the deployed
`.github/instructions/personal.instructions.md`; native compilation removes the
redundant `.github/copilot-instructions.md`.
Keep this source outside `.apm/` and leave the manifest's explicit `includes`
unchanged so downstream instructions and packages exclude these review rules.

For skill-specific conventions, see
[PowerShell module engineering](.apm/skills/powershell-module-engineering/SKILL.md),
[Pester 6](.apm/skills/powershell-pester-6/SKILL.md), and
[Podman maintenance](.apm/skills/podman/MAINTENANCE.md).

### Regenerate and validate

Use the full validation suite below to reproduce the reviewed checkout. Its
[regeneration helper](scripts/apm_regeneration.py) copies current tracked inputs
(including staged additions and unstaged edits) into an independent temporary
checkout with the same Git origin. It regenerates skills from their sources,
checks frozen pins, compiles instructions, runs both native audit passes and
packaging, and compares generated outputs with the supplied checkout. It leaves
the caller's files, index, installation identity, and APM settings unchanged.
Stage new source files before running it; untracked files are not inputs.

APM 0.35 records rendered deployment receipts locally. A fresh checkout has no
such receipts, so installing over committed generated skills can skip or remove
them. Isolated regeneration starts with no deployed skills and establishes its
own temporary receipts. Output drift is a failure, not an instruction to repair
the caller's checkout or use `--force`.

The update workflow uses the same helper in refresh mode with the currently
reviewed CLI. It preserves the existing lock when only its generation timestamp
changes, verifies source files remain unchanged, and returns only allowlisted outputs before the
existing patch capture and independent publisher checks. When the CLI pin
changes, regenerate the proposed outputs with the candidate CLI after reviewing
its digests. Commit the resulting lock and outputs to the candidate PR for platform
validation.

**Audit caveat:** Native audit replay does not retain launcher trust without a
terminal. The helper runs `apm audit --ci` in a pseudo-terminal with full drift
checking enabled. Do not bypass it with `--no-drift`.

For comparison, bootstrap's user-scope sequence is:

```text
apm install --global --target codex,copilot --trust-bin --trust-transitive-mcp <ref>
apm compile --global
```

Project scope omits `--global` and compiles with `--target codex,copilot`.

On Ubuntu, run the [full validation suite](scripts/Invoke-Validation.ps1) with
PowerShell 7 and the required Unix tools. The script requires the declared
Pester and PSScriptAnalyzer versions and verifies the Markdown linter version
against the hash lock. Install rumdl into an environment outside the checkout
with the reviewed uv:

```bash
lint_env=$(mktemp -d "${TMPDIR:-/tmp}/baseline-lint.XXXXXXXX")
uv venv --python 3.13 --managed-python "$lint_env"
uv pip sync --python "$lint_env/bin/python" --require-hashes --only-binary :all: \
  .github/requirements/rumdl.txt
export PATH="$lint_env/bin:$PATH"
```

Run the validation suite with:

```powershell
./scripts/Invoke-Validation.ps1
```

From Bash, use `pwsh -NoLogo -NoProfile -File ./scripts/Invoke-Validation.ps1`.
Full validation includes linting, regeneration, audit, packing, MCP contracts,
Graph smoke checks, and diff hygiene.

On Windows, run the Pester and PSScriptAnalyzer suite in the latest stable PowerShell:

```powershell
./scripts/Invoke-Validation.ps1 -Suite Pester
```

For Bash fixtures alone on Ubuntu, run `./tests/bootstrap.sh`. CI uses
`ubuntu-latest` for the full suite and `windows-latest` for Pester/analyzer and
Windows installation checks. Each platform job acquires the reviewed stable
PowerShell version selected during the last update, verifies its archive against
the independently tracked SHA256 for that platform, and invokes its absolute path.
The daily freshness report flags newer stable releases for review; previews, betas,
and release candidates are excluded. The actual host and runtime versions appear in
the job log. CI runs on PRs and pushes to `main`, without a separate schedule.
Rolling hosted images provide compatibility evidence; they do not establish exact
Windows 11 or Ubuntu 26.04 acceptance.

### Evaluate authored skills

A skill can look useful without improving results. I use NVIDIA's
[SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator/releases/tag/v1.4.0)
to evaluate locally maintained skills in `.apm/skills/`. Static quality and public
reporting use the released 1.4.0 runtime. Native benchmarks use Harbor 0.27.0.
Private reviews use their own Harbor-free 1.4.0 environment. Released native benchmarks have
their own score series. Retained results preserve their original producers,
scores, and validator identities. To reproduce the retired 0.3.0 environment,
check out the reviewed pre-retirement revision documented in the evaluation plan.

Automated **Skill quality** checks cover security scanners and test-case data; LLM
checks and Tier 2 are disabled. Findings and incomplete scanner evidence are advisory.
Broken setup, invalid cases, missing reports, and checkout changes fail the job. See the
job summary and 14-day `skill-quality` artifact; a setup failure isn't behavioral
evidence.

For paid behavioral tests, I've started with
[Podman cases](.apm/skills/podman/evals/evals.json) that describe realistic work and
measurable expectations. I run each request in clean contexts **with and without the
skill** and compare outputs against assertions. **Skill Lift** is the score difference:
positive means the skill helped on those cases; negative means it hurt. Reports also
cover task completion (Effectiveness), accuracy (Correctness), activation
(Discoverability), safety (Security), and tool use (Efficiency).

I look at the actual outputs, not just the score. Assertions that pass equally without
the skill aren't useful measures of its value. See
[Podman evaluation guidance](.apm/skills/podman/EVALS.md) and keep local results in a
sibling workspace outside the skill collection.

The repository-owned [GitHub CLI evaluation suite](.github/evals/gh/EVALS.md)
adds 24 fixture cases and deterministic grading around the unchanged upstream
`gh` skill. Its credential-free replay runs in ordinary CI; native paid runs use
`skill=gh` in the same protected manual workflow. Replay, model-backed results,
and optional live read-only checks are reported separately.

The [canonical skill report](https://thetechgy.github.io/agent-engineering-baseline/)
combines current main configuration, retained static quality, standard behavioral
evidence, diagnostic oracle/confirmation evidence, and the existing numeric ledger.
The trusted **Publish skill report** workflow runs after successful eligible main
producers. It uses no inference credentials and does not start evaluations.
A ledger-only measurement keeps its original values and identities when supporting
public detail is unavailable; diagnostic qualification never becomes performance
history. Legacy skill/policy history URLs link to stable canonical history sections.

See [canonical Pages operation and recovery](.github/evals/REPORT-EVIDENCE.md#canonical-pages-report)
for provenance checks, independent evidence slots, offline reproduction, exact-commit
deployment, recovery commands, and troubleshooting. This workflow takes effect on the
default branch; publishing an implementation PR does not deploy a site.

[Benchmark reports](https://github.com/thetechgy/agent-engineering-baseline/actions/workflows/benchmark-skills.yml)
include the underlying evidence. The
[historical Podman charts](https://thetechgy.github.io/agent-engineering-baseline/podman/bcf6348b71caddcb/)
used a different policy, so account for policy and runtime changes when comparing them.

The cases cover **Podman** and **gh**, and automated runs use **Codex**. Harness
checks alone do not establish model performance or portability to Copilot. An agent's result also doesn't prove
infrastructure is working; verify deployment, readiness, exposure, backups, and recovery
in the target environment.

For one private offline view of all skills in validated public evidence, generate
a saved analysis and the [consolidated HTML report](.github/evals/REPORT-EVIDENCE.md#private-offline-html-report).
The report shows native metrics, separate with/without-skill coverage, case
regressions, mandatory gates, static findings and evidence gaps. It includes
unmeasured skills; its deterministic priorities describe investigations without
causal claims or corrective skill edits. It runs locally without inference,
external assets or publication; keep the generated file outside the checkout.
Optional [private analyst attachments](.github/evals/REPORT-EVIDENCE.md#optional-private-analyst-attachments)
add independently revalidated model interpretation and separately attributed
assessments. Historical tooling, record identities, citations and current support
availability must match exactly. Supplied ChatGPT assessments are not authenticated
human approval; the analyst remains `not_quality_qualified` and publication ineligible.

<!-- rumdl-disable MD033 -->
<details>
<summary>Manual behavioral-run setup and operation</summary>

The [benchmark workflow](.github/workflows/benchmark-skills.yml) uses paid OpenAI
API calls, one run at a time. Setup:

1. Create environment `skill-benchmark` with a trusted maintainer reviewer and
   reviewed feature branches allowed alongside main. For one maintainer, leave
   **Prevent self-review** off. The job uses `deployment: false`; avoid incompatible
   deployment protection apps.
2. Add environment secret `OPENAI_API_KEY` with `gpt-6.2-sol` access. Remove any
   repository-level copy to preserve approval gating; re-enter it securely or replace
   it.
3. Initialize an empty `gh-pages` branch from a disposable clone with an orphan
   branch and empty initial commit; push only that branch, never raw results.
4. Set **Pages > Build and deployment > Source** to **GitHub Actions**, keep default
   permissions read-only, and restrict `github-pages` to `main`.

Dispatch **Actions > Benchmark skills > Run workflow** with a reviewed branch and
dataset such as `podman`. `standard` makes one attempt per case per comparison
(20 Podman trials); diagnostic-only `confirmation` makes three (60 trials).
Codex runs in Docker; agent and judge use GPT-6.2 Sol. Smoke tests/judging add calls.
Follow the
[security review requirements](#ci-permissions-credentials-and-dependency-checks)
before approval.

Review summaries and 30-day `skill-benchmark-<run>-<attempt>` artifacts. Costs and
usage are subtotals; missing usage is unknown. Time limits reserve recovery/upload
time. Recovered runs are incomplete and cannot publish; runner loss or cancellation
can prevent recovery. Raw execution directories stay on the runner.

The [evaluation planner](.github/evals/ORCHESTRATION.md) assesses validated main
changes and runs inference-free health checks weekly. Unchanged suites are due
after 30 days. Automatic requests ship disabled and require separate current-policy
qualification and reviewed enablement for Podman and gh. Every paid run retains
environment approval, with scope and cost limitations published before the request.
Pester remains diagnostic-only. Operational Actions records do not establish
qualified evaluation evidence or history admission.

Only successful standard runs on main publish Skill Lift, Effectiveness,
Correctness, and Discoverability to separate skill/policy histories on `gh-pages`;
Security and Efficiency remain in complete reports. Source revisions and dataset
hashes identify points. The reporting publisher reads the admitted ledger and
deploys an exact consolidated publication commit; the history writer does not deploy.

CI pins the evaluator/runtime and its Codex compatibility patch; policy changes
start a new history series. Recorded versions help track runtime drift: some
container, Node, and verifier dependencies remain upstream-managed.

</details>
<!-- rumdl-enable MD033 -->

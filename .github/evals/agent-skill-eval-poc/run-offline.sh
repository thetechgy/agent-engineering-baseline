#!/usr/bin/env bash
# Qualification only. Nothing in this entry point accepts provider credentials.
set -euo pipefail
umask 077
poc=$(cd -- "$(dirname -- "$0")" && pwd -P)
work=${1:?Pass the staged work directory}
venv=${2:?Pass the absolute path to the locked venv}
cd "$work"
export PATH="$venv/bin:/usr/bin:/bin"
export HOME="$work/home" TMPDIR="$work/tmp" PYTHON_DOTENV_DISABLED=1
ase=(env -i "PATH=$PATH" "HOME=$HOME" "TMPDIR=$TMPDIR" PYTHON_DOTENV_DISABLED=1 agent-skill-eval)
"${ase[@]}" --version
harbor --version
for arm in current prior pester; do
  suite=podman
  skill=podman
  if [[ "$arm" == pester ]]; then
    suite=pester
    skill=powershell-pester-6
  fi
  "${ase[@]}" validate "$work/$suite-suite/evals.json"
  "${ase[@]}" export-harbor --evals "$work/$suite-suite/evals.json" \
    --skill "$work/$arm/runtime/$skill" --out "$work/$arm/export"
  for task in "$work/$arm/export/tasks/"*; do harbor lint "$task"; done
done

# The native fake harness deliberately emits different text when a skill is
# installed. This checks paired accounting and the report, never skill lift.
for iteration in 1 2; do
  arm=prior
  if [[ "$iteration" == 2 ]]; then arm=current; fi
  "${ase[@]}" run --backend native --agent fake --grader-model '' --baseline \
    --skill "$work/$arm/runtime/podman" --evals "$poc/synthetic/fake-pairs.json" \
    --runs 2 --iteration "$iteration" --workspace "$work/synthetic"
done
mkdir "$work/reports"
"${ase[@]}" report --workspace "$work/synthetic/podman-workspace" --format html \
  --show-evidence > "$work/reports/synthetic-paired-report.html"
"${ase[@]}" compare --workspace "$work/synthetic/podman-workspace" 1 2 --format markdown \
  > "$work/reports/synthetic-comparison.md"
env -i "PATH=$PATH" "HOME=$HOME" "TMPDIR=$TMPDIR" PYTHON_DOTENV_DISABLED=1 \
  python -B "$poc/check-offline.py" "$work"

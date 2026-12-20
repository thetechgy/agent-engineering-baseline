#!/usr/bin/env bash
# APM deploys the skill; only reviewed runtime files are handed to Harbor.
set -euo pipefail
umask 077
poc=$(cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(git -C "$poc" rev-parse --show-toplevel)
work=${1:?Pass a new absolute output directory}
apm=${2:?Pass the absolute path to the pinned APM CLI}
[[ "$work" == /* && "$apm" == /* ]]
mkdir "$work"
mkdir "$work/home" "$work/tmp" "$work/prior-source"
prior=3d6c55e21aaa8d4c69b16c03a9c9d8a28bb124aa
git -C "$repo" archive "$prior" .apm/skills/podman | tar -x -C "$work/prior-source"
isolated=(env -i "HOME=$work/home" "TMPDIR=$work/tmp" "PATH=/usr/bin:/bin")
"${isolated[@]}" "$apm" --version | grep -F "CLI version $(cat "$repo/.apm-version") "

stage() {
  local arm=$1 name=$2 source=$3 consumer runtime deployed
  consumer="$work/$arm/consumer"
  runtime="$work/$arm/runtime/$name"
  mkdir -p "$consumer" "$runtime"
  test -z "$(find "$source" -type l -print -quit)"
  (cd "$consumer" && "${isolated[@]}" "$apm" install "$source" --target codex --only apm --no-trust-bin)
  deployed="$consumer/.agents/skills/$name"
  diff -r "$source" "$deployed"
  cp -R "$deployed/SKILL.md" "$deployed/references" "$runtime/"
  cmp "$source/SKILL.md" "$runtime/SKILL.md"
  diff -r "$source/references" "$runtime/references"
}
stage current podman "$repo/.apm/skills/podman"
stage prior podman "$work/prior-source/.apm/skills/podman"
stage pester powershell-pester-6 "$repo/.apm/skills/powershell-pester-6"
if cmp -s "$work/"{current,prior}/runtime/podman/SKILL.md; then exit 1; fi

mkdir -p "$work/podman-suite/evals/files" "$work/pester-suite/input"
fixture=evals/files/postgres.container
cp "$repo/.apm/skills/podman/$fixture" "$work/podman-suite/$fixture"
cmp "$work/podman-suite/$fixture" "$work/prior-source/.apm/skills/podman/$fixture"
cp "$poc/podman/evals.json" "$work/podman-suite/"
cp "$poc/pester/evals.json" "$work/pester-suite/"
cp "$repo/.github/evals/powershell-pester-6/support/cases/pester-005/input/"{README.md,unittest.txt} "$work/pester-suite/input/"

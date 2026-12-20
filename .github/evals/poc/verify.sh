#!/usr/bin/env bash
# Stage and validate the native suite, then replay fixed responses without inference.
set -euo pipefail
umask 077
poc=$(cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(git -C "$poc" rev-parse --show-toplevel)
work=${1:?Pass a new absolute output directory}
apm=${2:?Pass the absolute path of APM 0.39.4}
skill_up=${3:?Pass the absolute path of skill-up 0.17.0}
[[ "$work" = /* ]]
mkdir "$work"
cd "$work"
mkdir -p home tmp evals fixture/evals/files synthetic prior-source
isolated=(env -i "HOME=$work/home" "TMPDIR=$work/tmp" "PATH=/usr/bin:/bin")
"${isolated[@]}" "$apm" --version | grep -F 'CLI version 0.39.4 '
test "$("${isolated[@]}" "$skill_up" --version)" = 'skill-up version 0.17.0'

prior=3d6c55e21aaa8d4c69b16c03a9c9d8a28bb124aa
skill=.apm/skills/podman
git -C "$repo" archive "$prior" "$skill" | tar -x -C prior-source
for revision in current prior; do
  src="$repo/$skill"
  if [[ "$revision" == prior ]]; then src="$work/prior-source/$skill"; fi
  mkdir "$revision"
  (cd "$revision" && "${isolated[@]}" "$apm" install "$src" --target codex --only apm --no-trust-bin)
  diff -r "$src" "$revision/.agents/skills/podman"
  find "$revision/.agents/skills/podman" -type d -exec chmod 0755 {} +
  find "$revision/.agents/skills/podman" -type f -exec chmod 0644 {} +
done
if cmp -s current/.agents/skills/podman/SKILL.md prior/.agents/skills/podman/SKILL.md; then
  echo "The prior and current skill files must differ." >&2
  exit 1
fi
fixture=evals/files/postgres.container
install -m 0644 "$repo/$skill/$fixture" "fixture/$fixture"
chmod 0755 fixture fixture/evals fixture/evals/files
cmp "fixture/$fixture" "prior-source/$skill/$fixture"
cp "$poc/case.json" .
jq -e --slurpfile authored "$repo/$skill/evals/evals.json" '
  .input.prompt == ($authored[0].evals[] | select(.id == 9).prompt)
' case.json >/dev/null
cp "$poc/evals/eval.json" evals/current.json
jq '.skills = []' evals/current.json > evals/no-skill.json
jq 'del(.skills)' evals/current.json > evals/omitted-skills.json
jq '.skills[0].path = "prior/.agents/skills/podman"' evals/current.json > evals/prior.json
for arm in no-skill omitted-skills current prior; do
  "${isolated[@]}" "$skill_up" validate "evals/$arm.json"
  "${isolated[@]}" "$skill_up" run "evals/$arm.json" --dry-run
done
"${isolated[@]}" "$skill_up" list-cases evals/current.json
"${isolated[@]}" "$skill_up" run evals/current.json --baseline --iteration 3 --dry-run

cd synthetic
for example in complete reversed incomplete contradictory paraphrase; do
  mkdir "$example"
  jq --arg example "$example" --slurpfile responses "$poc/responses.json" \
    '{case_id: ("SYNTHETIC-" + .id), judge, final_message: $responses[0][$example].response}' \
    ../case.json > "$example/input.json"
  (
    cd "$example"
    "${isolated[@]}" "$skill_up" debug judge input.json --report json
    "${isolated[@]}" "$skill_up" report report.json --format html
  )
  verdict=$(jq -r --arg example "$example" '.[$example].verdict' "$poc/responses.json")
  passed=$(jq -r --arg example "$example" '.[$example].passed' "$poc/responses.json")
  jq -e --arg verdict "$verdict" --argjson passed "$passed" '
    .status == $verdict and .summary.total == 5 and .summary.passed == $passed
  ' "$example/grading.json" >/dev/null
done

"${isolated[@]}" "$skill_up" compare incomplete/report.json complete/report.json contradictory/report.json \
  --format html --output comparison.html --baseline-label 'SYNTHETIC incomplete' \
  --candidate-label 'SYNTHETIC complete' --candidate-label 'SYNTHETIC contradictory'

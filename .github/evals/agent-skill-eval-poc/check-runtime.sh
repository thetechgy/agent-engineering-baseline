#!/usr/bin/env bash
# Offline startup and container boundaries. Never pass an agent or judge key.
set -euo pipefail
umask 077
poc=$(cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(git -C "$poc" rev-parse --show-toplevel)
work=${1:?Pass the staged directory}
venv=${2:?Pass the locked venv}
cd "$work"
profile="$repo/.github/evals/codex-execution-1730.json"
version=$(jq -er .cli "$profile")
test "$version" = 0.173.0
model=$(jq -er .model "$profile")
effort=$(jq -er .reasoning_effort "$profile")
archive="$work/codex.tar.gz"
mkdir -p "$work/image/codex"
curl -fsSL --proto '=https' --proto-redir '=https' -o "$archive" \
  "https://github.com/openai/codex/releases/download/rust-v$version/codex-package-x86_64-unknown-linux-musl.tar.gz"
printf '%s  %s\n' "$(jq -er .cli_archive_sha256 "$profile")" "$archive" | sha256sum --check --strict
tar -xzf "$archive" -C "$work/image/codex" bin codex-path codex-resources/bwrap codex-package.json
image="aeb-ase-codex:$version"
docker build --network none --file "$poc/Dockerfile" -t "$image" "$work/image"

isolated=(env -i "PATH=$venv/bin:/usr/bin:/bin" "HOME=$work/home" "TMPDIR=$work/tmp" PYTHON_DOTENV_DISABLED=1)
prompt=$(jq -er '.evals[0].prompt' "$work/podman-suite/evals.json")
for arm in current prior without; do
  mount=()
  if [[ "$arm" != without ]]; then
    mount=(--mount "type=bind,src=$work/$arm/runtime/podman,dst=/root/.agents/skills/podman,readonly")
  fi
  docker run --rm --network none "${mount[@]}" --workdir /app "$image" \
    codex debug -c "model=\"$model\"" prompt-input "$prompt" > "$work/discovery-$arm.json"
  expected=true
  if [[ "$arm" == without ]]; then expected=false; fi
  jq -e --argjson expected "$expected" \
    'any(.. | strings; test("(?m)^- podman:")) == $expected' "$work/discovery-$arm.json" >/dev/null
  echo "Codex discovery check: $arm as expected"
done

# Stock paired launch. The unreachable loopback endpoint and empty home
# make this an expected failure, even if the CLI happens to return zero.
status=0
"${isolated[@]}" agent-skill-eval run --backend harbor --agent codex \
  --agent-model "codex=openai/$model" --reasoning-effort "$effort" \
  --baseline --runs 1 --retries 0 --timeout 25 --grader-model '' \
  --harness-base-url http://127.0.0.1:9/v1 --harbor-base-image "$image" \
  --skill "$work/current/runtime/podman" --evals "$work/podman-suite/evals.json" \
  --workspace "$work/harbor-probe" > "$work/harbor-probe.log" 2>&1 || status=$?
iteration="$work/harbor-probe/podman-workspace/iteration-1"
jq -e '.runs_completed == 0 and (.errors | map(.run) | sort) == ["9-codex-with-r1","9-codex-without-r1"]' \
  "$iteration/summary.json" >/dev/null
# Assert real Codex startup separately from the evaluator's failure tally.
for arm in with_skill without_skill; do
  mapfile -t sessions < <(find "$iteration/harbor/jobs" -path "*/podman__codex__$arm/*/agent/sessions/*.jsonl")
  test "${#sessions[@]}" -eq 1
  jq -es --arg version "$version" --arg model "$model" --arg effort "$effort" '
      any(.[]; .type == "session_meta" and .payload.cli_version == $version) and
      any(.[]; .type == "turn_context" and .payload.model == $model and .payload.effort == $effort) and
      all(.[]; .type != "response_item" or .payload.role != "assistant")
    ' "${sessions[0]}" >/dev/null
  echo "Harbor $arm: Codex $version started, $model at $effort, no assistant answer"
done
echo "Offline paired probe exit: $status, zero usable observations, two errors"

# A no-op agent lets the stock separate verifier finish without inference.
task=$(find "$work/pester/export/tasks" -mindepth 1 -maxdepth 1 -type d)
"${isolated[@]}" harbor run -p "$task" -a nop --env docker --job-name pester-nop \
  --jobs-dir "$work/verifier-probe" --max-retries 0 --yes > "$work/verifier-probe.log" 2>&1
mapfile -t details < <(find "$work/verifier-probe" -path '*/verifier/reward-details.json')
test "${#details[@]}" -eq 1
jq -e '.summary.total == 5 and .summary.passed == 0 and .summary.skipped == 0' "${details[0]}" >/dev/null
echo "Separate Pester verifier ran and rejected the missing output (0/5)"

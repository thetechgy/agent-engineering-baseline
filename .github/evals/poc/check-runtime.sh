#!/usr/bin/env bash
# Inspect disposable, offline Docker workspaces after stock skill-up invokes Codex.
set -euo pipefail
umask 077
work=${1:?Pass the validated output directory}
skill_up=${2:?Pass the absolute path of skill-up 0.17.0}
image=${3:?Pass the locally built PoC image ID}
cd "$work"
[[ "$image" =~ ^sha256:[a-f0-9]{64}$ ]]
test -z "$(docker ps -aq --filter "ancestor=$image")"
isolated=(env -i "HOME=$work/home" "TMPDIR=$work/tmp" "PATH=/usr/bin:/bin")
cleanup() {
  local -a containers
  mapfile -t containers < <(docker ps -aq --filter "ancestor=$image")
  if (("${#containers[@]}")); then docker rm -f "${containers[@]}" >/dev/null; fi
}
trap cleanup EXIT
prompt=$(jq -er '.input.prompt' case.json)

for arm in no-skill omitted-skills current prior; do
  # As a networkless exclusion control, explicitly request evals/** in both
  # treatments. The built-in installer must still exclude the answer keys.
  jq --arg image "$image" '
    .environment.image = $image |
    if (.skills // [] | length) > 0 then .skills[0].include += ["evals/**"] else . end
  ' "evals/$arm.json" > evals/inspection.json
  expected_exit=0
  "${isolated[@]}" "$skill_up" run evals/inspection.json --iteration 1 --no-delete \
    --output-dir "runtime/$arm" > "$arm.log" 2>&1 || expected_exit=$?
  if ((expected_exit > 1)); then
    echo "$arm: skill-up startup command exited $expected_exit" >&2
    exit 1
  fi
  mapfile -t containers < <(docker ps -aq --filter "ancestor=$image")
  test "${#containers[@]}" -eq 1
  container=${containers[0]}
  docker inspect "$container" | jq -e '
    .[0] | .HostConfig.NetworkMode == "none" and (.Mounts | length) == 0 and
    (.HostConfig.Privileged | not) and .Config.User == "65532:65532" and
    (all(.Config.Env[]; test("^(OPENAI_|GITHUB_|GH_TOKEN|OTEL_)") | not))
  ' >/dev/null
  mkdir "runtime/$arm/workspace"
  docker cp "$container:/workspace/." "runtime/$arm/workspace"
  workspace="runtime/$arm/workspace"
  cmp fixture/evals/files/postgres.container "$workspace/evals/files/postgres.container"
  test "$(find "$workspace/evals" -type f | wc -l)" -eq 1
  test ! -e "$workspace/AGENTS.md"
  test ! -e "$workspace/.github"
  test ! -e "$workspace/.git"
  test ! -e "$workspace/.codex"
  test ! -e "$workspace/case.json"
  test ! -e "$workspace/responses.json"

  # This session belongs to skill-up's actual invocation, before the separate
  # prompt-input diagnostic. Report preflight version alone cannot prove startup.
  docker cp "$container:/home/eval/.codex/sessions" "runtime/$arm/sessions"
  mapfile -d '' -t sessions < <(find "runtime/$arm/sessions" -name '*.jsonl' -print0)
  test "${#sessions[@]}" -eq 1
  jq -es '
    any(.[]; .type == "session_meta" and .payload.cli_version == "0.173.0" and .payload.model_provider == "openai") and
    any(.[]; .type == "turn_context" and .payload.model == "gpt-6.2-sol" and .payload.effort == "high")
    and all(.[]; .type != "response_item" or .payload.role != "assistant")
  ' "${sessions[0]}" >/dev/null

  docker start "$container" >/dev/null
  docker exec "$container" cat /workspace/evals/files/postgres.container | cmp "fixture/evals/files/postgres.container" -
  docker exec "$container" codex debug -c 'model="gpt-6.2-sol"' prompt-input "$prompt" > "runtime/$arm/discovery.json"
  jq -e --arg prompt "$prompt" 'any(.. | strings; . == $prompt)' "runtime/$arm/discovery.json" >/dev/null
  result="runtime/$arm/iteration-1/result.json"
  jq -e --arg prompt "$prompt" '
    .case_results | length == 1 and
    all(.[]; .case_id == "podman-009" and .prompt == $prompt and .observed_version == "0.173.0"
      and (.status == "ERROR" or .status == "FAIL"))
  ' "$result" >/dev/null
  if [[ "$arm" == current || "$arm" == prior ]]; then
    deployed="$workspace/.agents/skills/podman"
    cmp "$arm/.agents/skills/podman/SKILL.md" "$deployed/SKILL.md"
    docker exec "$container" cat /workspace/.agents/skills/podman/SKILL.md | cmp "$deployed/SKILL.md" -
    diff -r "$arm/.agents/skills/podman/references" "$deployed/references"
    test "$(find "$deployed" -mindepth 1 -maxdepth 1 -printf '%f\n' | sort)" = $'SKILL.md\nreferences'
    jq -e 'any(.. | strings; test("(?m)^- podman:"))' "runtime/$arm/discovery.json" >/dev/null
  else
    test ! -e "$workspace/.agents"
    jq -e 'all(.. | strings; test("(?m)^- podman:") | not)' "runtime/$arm/discovery.json" >/dev/null
  fi
  echo "$arm: Codex 0.173.0, isolated workspace, expected discovery and no task result"
  docker rm -f "$container" >/dev/null
done

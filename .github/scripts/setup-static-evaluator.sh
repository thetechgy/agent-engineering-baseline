#!/usr/bin/env bash
# Install the released evaluator for static quality, public data, or startup qualification.
set -euo pipefail
umask 077

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)
kind=${1:-quality-static}
case "$kind" in
  native-benchmark-121-retained) ;;
  quality-next) exec bash "$root/.github/scripts/setup-skillevaluator.sh" quality-next ;;
  quality-static|quality-retained-101|scanner-contracts|data-host|native-startup|native-benchmark-candidate|native-benchmark-candidate-101|native-benchmark-101|native-benchmark-121|native-benchmark-1730|native-benchmark-140|native-benchmark-140-podman|review-candidate|review-contracts|review-retained-101|review-retained-121|review-retained-121-sdk3|review-retained-121-sdk362|review-retained-140|review-retained-140-sdk363) ;;
  *) exit 2 ;;
esac
: "${RUNNER_TEMP:?}" "${GITHUB_WORKSPACE:?}" "${GITHUB_ENV:?}"
tools="$RUNNER_TEMP/skill-evaluation-tools"
if [ "$kind" = quality-retained-101 ]; then tools="$RUNNER_TEMP/skill-quality-retained-101"; fi
if [ "$kind" = data-host ]; then tools="$RUNNER_TEMP/skill-data-host"; fi
if [ "$kind" = scanner-contracts ]; then tools="$RUNNER_TEMP/skill-scanner-contracts"; fi
if [ "$kind" = native-startup ]; then tools="$RUNNER_TEMP/skill-native-startup"; fi
if [[ "$kind" == native-benchmark-* ]]; then tools="$RUNNER_TEMP/skill-$kind"; fi
if [[ "$kind" == review-* ]]; then tools="$RUNNER_TEMP/skill-$kind"; fi
case "$(realpath -m "$tools")/" in
  "$(realpath "$GITHUB_WORKSPACE")/"*|"$root/"*) echo 'Tools must be outside the checkout.' >&2; exit 1 ;;
esac
mkdir -m 700 "$tools"
uv_version="$(uv --version | awk '{print $2}')"
case "$kind:$uv_version" in
  # Frozen campaign authentication selects its original compiler.
  native-benchmark-121:0.13.10) ;;
  *) test "$uv_version" = '0.13.12' ;;
esac
export UV_CACHE_DIR="$tools/uv-cache"
export UV_PYTHON_INSTALL_DIR="$tools/python"
export XDG_CACHE_HOME="$tools/cache"
export XDG_STATE_HOME="$tools/state"

# Static collection also requires the native CLI's strict dataset and scanner extras.
pins=$(PYTHONPATH="$root/.github/scripts" python3 -B -c '
import sys
import static_evaluator as owner
kind = sys.argv[1]
if kind.endswith("-101"):
    pins = owner.RETAINED
elif kind in ("native-startup", "native-benchmark-candidate", "native-benchmark-121",
              "native-benchmark-121-retained", "native-benchmark-1730", "review-retained-121",
              "review-retained-121-sdk3", "review-retained-121-sdk362"):
    pins = owner.RETAINED_121
else:
    pins = owner.VERSIONS
print(pins["evaluator_revision"], pins["lock_sha256"], pins["python"], pins["skillevaluator"])
' "$kind")
read -r revision lock python_version release_version <<< "$pins"
if [[ "$kind" == review-* ]]; then
  pins=$(PYTHONPATH="$root/.github/scripts" python3 -B -c '
import sys
import private_review_runtime as owner
locks = {
    "review-retained-101": owner.RETAINED_LOCK,
    "review-retained-121": owner.RETAINED_LOCK,
    "review-retained-121-sdk3": owner.RETAINED_SDK3_LOCK,
    "review-retained-121-sdk362": owner.RETAINED_SDK362_LOCK,
    "review-retained-140": owner.RETAINED_SDK362_LOCK,
    "review-retained-140-sdk363": owner.RETAINED_SDK363_LOCK,
}
print(owner.PYTHON, locks.get(sys.argv[1], owner.LOCK))
' "$kind")
  read -r python_version overlay_digest <<< "$pins"
fi
evaluator="$tools/evaluator"
git init --quiet "$evaluator"
git -C "$evaluator" fetch --quiet --depth=1 https://github.com/NVIDIA/SkillEvaluator.git "$revision"
git -C "$evaluator" checkout --quiet --detach FETCH_HEAD
test "$(git -C "$evaluator" rev-parse HEAD)" = "$revision"
printf '%s  %s\n' "$lock" "$evaluator/uv.lock" | sha256sum --check --strict
extras=()
if [[ "$kind" == quality-* || "$kind" == scanner-contracts ]]; then extras=(--extra security --extra tier3); fi
if [[ "$kind" == native-startup || "$kind" == native-benchmark-* ]]; then extras=(--extra tier3); fi
uv sync --project "$evaluator" --python "$python_version" --managed-python --frozen --no-dev "${extras[@]}"
python="$evaluator/.venv/bin/python"
uv pip check --python "$python"
if [[ "$kind" == review-* ]]; then
  overlay="$root/.github/requirements/review-140-v3.txt"
  profile=active
  case "$kind" in
    review-retained-101|review-retained-121) overlay="$root/.github/requirements/review-101.txt" ;;
    review-retained-121-sdk3) overlay="$root/.github/requirements/review-121-v2.txt" ;;
    review-retained-121-sdk362|review-retained-140) overlay="$root/.github/requirements/review-121-v4.txt" ;;
    review-retained-140-sdk363) overlay="$root/.github/requirements/review-140-v2.txt" ;;
  esac
  if [ "$kind" = review-retained-101 ]; then profile=review-101; fi
  if [ "$kind" = review-retained-121 ]; then profile=review-121-v1; fi
  if [ "$kind" = review-retained-121-sdk3 ]; then profile=review-121-v3; fi
  if [ "$kind" = review-retained-121-sdk362 ]; then profile=review-121-v4; fi
  if [ "$kind" = review-retained-140 ]; then profile=review-140-v1; fi
  if [ "$kind" = review-retained-140-sdk363 ]; then profile=review-140-v2; fi
  printf '%s  %s\n' "$overlay_digest" "$overlay" | sha256sum --check --strict
  uv pip install --python "$python" --no-deps --only-binary :all: --require-hashes --requirement "$overlay"
  if [ "$kind" = review-contracts ]; then
    tests="$root/.github/requirements/review-tests-121.txt"
    printf '%s  %s\n' e611069f24ec74312ae7c61b1ec2aeec0eb5e82475b515a275964ba715990475 "$tests" | sha256sum --check --strict
    uv pip install --python "$python" --no-deps --only-binary :all: --require-hashes --requirement "$tests"
  fi
  uv pip check --python "$python"
  review_export=SKILL_REVIEW_CANDIDATE_PYTHON
  case "$kind" in
    review-retained-101) review_export=SKILL_REVIEW_RETAINED_PYTHON ;;
    review-retained-121) review_export=SKILL_REVIEW_RETAINED_121_PYTHON ;;
    review-retained-121-sdk3) review_export=SKILL_REVIEW_RETAINED_121_SDK3_PYTHON ;;
    review-retained-121-sdk362) review_export=SKILL_REVIEW_RETAINED_121_SDK362_PYTHON ;;
    review-retained-140) review_export=SKILL_REVIEW_RETAINED_140_PYTHON ;;
    review-retained-140-sdk363) review_export=SKILL_REVIEW_RETAINED_140_SDK363_PYTHON ;;
  esac
  PYTHONPATH="$root/.github/scripts" "$python" -B -c '
import sys
import private_review_runtime
private_review_runtime.validate_install(sys.argv[1])
' "$profile"
  printf '%s=%s\n' "$review_export" "$python" >> "$GITHUB_ENV"
  exit 0
fi
apply_evaluator_patch() {
  local name=$1 digest=$2 patch
  patch="$root/.github/patches/skillevaluator-v${3:-$release_version}-$name.patch"
  printf '%s  %s\n' "$digest" "$patch" | sha256sum --check --strict
  git -C "$evaluator" apply --check "$patch"
  git -C "$evaluator" apply "$patch"
}

if [[ "$kind" == native-startup || "$kind" == native-benchmark-* ]]; then
  PYTHONPATH="$root/.github/scripts" "$python" -B -c '
import sys
import static_evaluator as owner
pins = {item["skillevaluator"]: item for item in owner.STATIC_OWNERS.values()}
owner.validate_install(owner=pins[sys.argv[1]])
' "$release_version"
  python_export=SKILL_NATIVE_BENCHMARK_CANDIDATE_PYTHON
  if [ "$kind" = native-startup ]; then python_export=SKILL_NATIVE_STARTUP_PYTHON; fi
  if [ "$release_version" = 1.0.1 ]; then
    wheel_version=1.3.2
    wheel_kind=--benchmark-candidate
    wheel_digest=0899cdc4c270d5fe817b256c099457551f6b273b65aaf5418da99ae5ff60052b
    apply_evaluator_patch benchmark-request 029ac12e32476d83b5a8555291b7c094be7df3262cd862396ddff1b453ec1821
  elif [[ "$kind" == native-benchmark-140 || "$kind" == native-benchmark-140-podman ]]; then
    wheel_version=1.7.0
    wheel_kind=--benchmark-140
    wheel_digest=20418548ed46198adc6e094b0535ff754e2d7472ec8af54b907a06734576ecb2
    apply_evaluator_patch benchmark-contracts 40cbcb798a24b408fc551a769bada1df95264cb181f3dbad7106ce2e46c41e2a
    apply_evaluator_patch benchmark-staging e763a97c0ed3b48f014aa30f0e39181f89b0151324a739a738eecc4fec435c3e 1.2.1
    apply_evaluator_patch benchmark-recovery 3360099d6c936ba5e67fdb485fc53210db7c8477152099daf41e3c86fee78bb6 1.2.1
    if [ "$kind" = native-benchmark-140-podman ]; then
      apply_evaluator_patch podman-dependency-attribution 49411fb714c6b6a4ea54ffb0a2aa20f884a36851dcb181b42be21d837fb00d19
      apply_evaluator_patch podman-socket-metadata 12b6c32084d73f2bec2a5e55094b1e9ffbd09d4042ead8703e66ea639aa9b3af
    fi
    python_export=SKILL_NATIVE_BENCHMARK_PYTHON
  elif [ "$kind" = native-benchmark-1730 ]; then
    wheel_version=1.6.0
    wheel_kind=--benchmark-1730
    wheel_digest=54f1195d296b7668eb1b591f3d462d3ec659a04dd15d49b266e42c470e9a4e1c
    apply_evaluator_patch benchmark-request-1730 6e289ad881b2cd4a12a86d9cd85109109ed877877bec58edc7ae1df65bb9a6d9
  elif [ "$kind" = native-benchmark-121 ]; then
    wheel_version=1.5.0
    wheel_kind=--benchmark-1720
    wheel_digest=c882d524f3cdfd9257de0a94921f7044282f574f192655069a3a9c558712c2c0
    apply_evaluator_patch benchmark-request-1720 c52cc0c36e4383435cb0f8a6456675d3095081f65a73b4f19fc0a016b73e2136
  else
    wheel_version=1.4.0
    wheel_kind=--benchmark-current
    wheel_digest=b1a6b0f86a5c7f7873146327a215687969d46bbadc54ee46c84c615518262ea7
    apply_evaluator_patch benchmark-request 18b217f7e88289911617f27a6ff5ba5638a73336f12509fdcf3caef4f9ce135f
  fi
  case "$kind" in
    native-benchmark-101)
      apply_evaluator_patch benchmark-staging a997da90485a79696b83481e403359d4ad33cd40300986b499efc8c3cc70cbd6
      apply_evaluator_patch benchmark-recovery 44a766ab7cb7bcf38bc0769fc8f87fc6edf20997363ec0341d252edc93dca0b5
      apply_evaluator_patch benchmark-evidence 45923e37bf4dd71b0c1b3c38390dd6c32c8f2ea234f9634cb04fbb0f48232c75
      python_export=SKILL_NATIVE_BENCHMARK_RETAINED_PYTHON ;;
    native-benchmark-1730|native-benchmark-121|native-benchmark-121-retained)
      apply_evaluator_patch benchmark-staging e763a97c0ed3b48f014aa30f0e39181f89b0151324a739a738eecc4fec435c3e
      apply_evaluator_patch benchmark-recovery 3360099d6c936ba5e67fdb485fc53210db7c8477152099daf41e3c86fee78bb6
      apply_evaluator_patch benchmark-evidence c3003dc7f50d93b8a786c0c1e11b325e6e518b06d6a6e4a823472a198be788fa
      if [ "$kind" != native-benchmark-121-retained ]; then
        python_export=SKILL_NATIVE_BENCHMARK_PYTHON
      else
        python_export=SKILL_NATIVE_BENCHMARK_RETAINED_121_PYTHON
      fi ;;
  esac
  "$python" -IB "$root/.github/evaluator-backends/build_wheel.py" "$tools/backend-wheel" "$wheel_kind"
  printf '%s  %s\n' "$wheel_digest" "$tools/backend-wheel/aeb_gh_fixture-$wheel_version-py3-none-any.whl" | sha256sum --check --strict
  uv pip install --python "$python" --no-deps --no-index --link-mode copy --require-hashes --only-binary :all: \
    --requirement "$tools/backend-wheel/requirements.txt"
  uv pip check --python "$python"
  PYTHONPATH="$root/.github/scripts" "$python" -B -c '
import sys
from aeb_gh_fixture.backend import require_runtime
import benchmark_native as native
import evaluator_profiles as profiles
require_runtime()
kind, version = sys.argv[1:]
if kind == "native-benchmark-140":
    native.validate_runtime()
elif kind == "native-benchmark-140-podman":
    native.validate_runtime("podman")
elif kind == "native-benchmark-1730":
    profiles.validate_install(native.native_profile(owner=native.CODEX_1730_PRODUCER))
elif kind == "native-benchmark-121":
    profiles.validate_install(native.native_profile(owner=native.CODEX_1720_PRODUCER))
elif kind == "native-benchmark-121-retained":
    profiles.validate_install(native.native_profile(owner=native.PREVIOUS_NATIVE_PRODUCER))
elif kind == "native-benchmark-101":
    profiles.validate_install(native.native_profile(owner=native.RETAINED_NATIVE_PRODUCER))
else:
    profiles.validate_install(profiles.by_version(version))
' "$kind" "$release_version"
  printf '%s=%s\n' "$python_export" "$python" >> "$GITHUB_ENV"
  exit 0
fi
if [ "$kind" = data-host ]; then
  PYTHONPATH="$root/.github/scripts" "$python" -B -c 'import static_evaluator; static_evaluator.validate_install()'
  "$evaluator/.venv/bin/skillevaluator" --version
  printf 'SKILL_DATA_PYTHON=%s\n' "$python" >> "$GITHUB_ENV"
  exit 0
fi

mkdir "$tools/bin" "$tools/dependencies"
# shellcheck source-path=SCRIPTDIR
# shellcheck source=setup-skill-scanners.sh
source "$root/.github/scripts/setup-skill-scanners.sh"
install_skill_scanners "$tools" "$evaluator/.venv/bin" "$root"
if [ "$release_version" = 1.4.0 ]; then
  apply_evaluator_patch scanner-contracts 417ce8bebda6dd5544f279cf27fe6421afeb66358533c135fb2e2f82fd81400e
elif [ "$release_version" = 1.2.1 ]; then
  apply_evaluator_patch scanner-contracts 6873c37c0ca482b2222e2774700b6982302e74fccfb805192bd54b0447e860a9
fi
if [ "$kind" = scanner-contracts ]; then
  PYTHONPATH="$root/.github/scripts" "$python" -B -c 'import static_evaluator; static_evaluator.validate_install(scanner_contracts=True)'
  printf 'SKILL_SCANNER_CONTRACT_PYTHON=%s\nSKILL_SCANNER_CONTRACT_TOOLS=%s\n' "$python" "$tools" >> "$GITHUB_ENV"
  exit 0
fi
uv pip list --python "$python" --format json > "$tools/dependencies/evaluator.json"
"$python" -B "$root/.github/scripts/static_quality_ci.py" versions --tools "$tools"

printf 'SKILL_QUALITY_PYTHON=%s\nSKILL_QUALITY_TOOLS=%s\nXDG_CACHE_HOME=%s\nXDG_STATE_HOME=%s\n' \
  "$python" "$tools" "$XDG_CACHE_HOME" "$XDG_STATE_HOME" >> "$GITHUB_ENV"

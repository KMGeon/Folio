#!/usr/bin/env bash
# Called by server/host/apply-jobs.sh on a Mac: installs the generated launchd agents.
# Runs with the bash 3.2 that macOS ships.
#   apply-launchd.sh <folder with the generated files>
# Installing never starts a job, and never cuts off one that is running.
set -Eeuo pipefail
DIR=${1:?folder with the generated agents}
AGENTS=${FOLIO_LAUNCHD_DIR:-$HOME/Library/LaunchAgents}
WAIT_RUNNING=${FOLIO_APPLY_WAIT:-300} # seconds to wait for a running job before giving up on it
DOMAIN="gui/$(id -u)"
PREFIX=kr.ai.folio.job.
field() { python3 -c 'import json, sys; v = json.load(open(sys.argv[1]))[sys.argv[2]]; print("\n".join(v) if isinstance(v, list) else v)' "$DIR/manifest.json" "$1"; }
WRAPPER=$(field wrapper)
WANTED=$(field units)
COMMANDS=$(field commands)
loaded() { launchctl print "$DOMAIN/$1" > /dev/null 2>&1; }
# running <label>: its job is running right now. The output is read whole before it is searched:
# a search that stops at the first match can make the pipe, and so the answer, fail.
running() {
  local state
  state=$(launchctl print "$DOMAIN/$1" 2> /dev/null) || return 1
  grep -q $'^\tstate = running' <<< "$state"
}
# idle <label>: waits for its job to end. 1 when it is still running after $WAIT_RUNNING seconds.
# Unloading an agent kills its job: one that is running is left to finish first.
idle() {
  local waited=0
  while running "$1"; do
    [[ "$waited" -lt "$WAIT_RUNNING" ]] || return 1
    sleep 5
    waited=$((waited + 5))
  done
}

# launchd reads times in the machine's own zone: in another zone the jobs would run at the wrong hour.
ZONE=$(readlink "${FOLIO_LOCALTIME:-/etc/localtime}" | sed 's|.*/zoneinfo/||')
[[ "$ZONE" == "$(field tz)" ]] || {
  echo "apply: 이 컴퓨터의 시간대는 $ZONE 인데 작업표는 $(field tz) 로 적혀 있습니다. 설치하지 않습니다" >&2
  exit 1
}

mkdir -p "$(dirname "$WRAPPER")" "$AGENTS" "$HOME/Library/Logs"
install -m 755 "$DIR/folio-job" "$WRAPPER.new"
mv "$WRAPPER.new" "$WRAPPER"
[[ -s "$HOME/.config/folio/jobs-token" ]] ||
  echo "apply: 토큰이 없습니다 ($HOME/.config/folio/jobs-token). 작업은 돌지만 folio에 알리지 못합니다" >&2

for name in $WANTED; do
  plutil -lint -s "$DIR/$name"
done

# A hand-written agent that starts the same command would run the job a second time.
for cmd in $COMMANDS; do
  for other in "$AGENTS"/*.plist; do
    [[ -e "$other" ]] || continue
    [[ "${other##*/}" == "$PREFIX"* ]] && continue
    if grep -qF -- "$cmd" "$other"; then
      echo "apply: 다른 예약(${other##*/})이 같은 명령을 돌립니다 ($cmd). 내리지 않으면 작업이 두 번 돕니다" >&2
    fi
  done
done

# What left the job table is unloaded and removed.
FAILED=0
for path in "$AGENTS/$PREFIX"*.plist; do
  [[ -e "$path" ]] || continue
  name=${path##*/}
  if ! grep -qxF "$name" <<< "$WANTED"; then
    label=${name%.plist}
    if ! idle "$label"; then
      echo "apply: 작업표에서 빠진 $label 이 아직 도는 중이라 그대로 두었습니다. 끝난 뒤 다시 실행하세요" >&2
      FAILED=1
      continue
    fi
    echo "apply: 작업표에서 빠진 $name 제거"
    launchctl bootout "$DOMAIN/$label" 2> /dev/null || true
    rm -f "$path"
  fi
done

# Only what changed is loaded again; loading an agent never starts its job.
for name in $WANTED; do
  label=${name%.plist}
  if cmp -s "$DIR/$name" "$AGENTS/$name" && loaded "$label"; then
    echo "apply: $label 그대로"
    continue
  fi
  if ! idle "$label"; then
    echo "apply: $label 이 아직 도는 중이라 건드리지 않았습니다. 끝난 뒤 다시 실행하세요" >&2
    FAILED=1
    continue
  fi
  previous=""
  if [[ -e "$AGENTS/$name" ]]; then
    previous="$DIR/$name.previous"
    cp -p "$AGENTS/$name" "$previous"
  fi
  launchctl bootout "$DOMAIN/$label" 2> /dev/null || true
  # bootout can return before launchd has let go of the agent, and loading it again would fail.
  waited=0
  while loaded "$label" && [[ "$waited" -lt 10 ]]; do
    sleep 1
    waited=$((waited + 1))
  done
  install -m 644 "$DIR/$name" "$AGENTS/$name"
  if launchctl bootstrap "$DOMAIN" "$AGENTS/$name"; then
    echo "apply: $label 올림"
    continue
  fi
  # The new agent would not load: the job must not be left with no schedule at all.
  FAILED=1
  if [[ -n "$previous" ]]; then
    install -m 644 "$previous" "$AGENTS/$name"
    if launchctl bootstrap "$DOMAIN" "$AGENTS/$name"; then
      echo "apply: $label 을 올리지 못해 이전 설정으로 되돌렸습니다" >&2
    else
      echo "apply: $label 을 올리지 못했고 이전 설정도 다시 올라가지 않습니다. 이 작업은 지금 예약이 없습니다" >&2
    fi
  else
    rm -f "$AGENTS/$name"
    echo "apply: $label 을 올리지 못했습니다" >&2
  fi
done
echo "== 설치됨"
for name in $WANTED; do
  label=${name%.plist}
  state=$(launchctl print "$DOMAIN/$label" 2> /dev/null | grep -E $'^\t(state|last exit code) = ' | tr -s '[:space:]' ' ' || true)
  echo "$label:${state:- 올라가 있지 않습니다}"
done
exit "$FAILED"

#!/usr/bin/env bash
# Called by server/host/apply-jobs.sh on a Linux machine: installs the generated systemd units.
#   apply-systemd.sh <folder with the generated files>
# Installing never starts a job: not on the first install, not when a job's times change.
set -Eeuo pipefail
DIR=${1:?folder with the generated units}
UNITS=${FOLIO_SYSTEMD_DIR:-/etc/systemd/system}
STAMPS=${FOLIO_SYSTEMD_STAMPS:-/var/lib/systemd/timers} # where systemd notes when a timer last ran
field() { python3 -c 'import json, sys; v = json.load(open(sys.argv[1]))[sys.argv[2]]; print("\n".join(v) if isinstance(v, list) else v)' "$DIR/manifest.json" "$1"; }
WRAPPER=$(field wrapper)
WANTED=$(field units)
COMMANDS=$(field commands)

# 1. The wrapper. Renamed into place, so a job that is running never reads a half-written script.
mkdir -p "$(dirname "$WRAPPER")"
install -m 755 "$DIR/folio-job" "$WRAPPER.new"
mv "$WRAPPER.new" "$WRAPPER"
[[ -s "$HOME/.config/folio/jobs-token" ]] ||
  echo "apply: 토큰이 없습니다 ($HOME/.config/folio/jobs-token). 작업은 돌지만 folio에 알리지 못합니다" >&2

# 2. Nothing is installed unless systemd accepts every unit.
systemd-analyze verify "$DIR"/folio-job-*.service "$DIR"/folio-job-*.timer

# 3. A hand-written cron line for the same command would run the job a second time.
CRON=$(crontab -l 2> /dev/null | grep -v '^[[:space:]]*#' || true)
for cmd in $COMMANDS; do
  if grep -qF -- "$cmd" <<< "$CRON"; then
    echo "apply: crontab에 같은 명령이 남아 있습니다 ($cmd). 그 줄을 지우지 않으면 작업이 두 번 돕니다" >&2
  fi
done

# 4. What left the job table is stopped and removed, with systemd's note of its last run.
for path in "$UNITS"/folio-job-*.timer "$UNITS"/folio-job-*.service; do
  [[ -e "$path" ]] || continue
  unit=${path##*/}
  if ! grep -qxF "$unit" <<< "$WANTED"; then
    echo "apply: 작업표에서 빠진 $unit 제거"
    if [[ "$unit" == *.timer ]]; then
      sudo -n systemctl disable --now "$unit" || true
      sudo -n rm -f "$STAMPS/stamp-$unit"
    fi
    sudo -n rm -f "$path"
  fi
done

# 5. A timer that is new, has new times, or is not running is first unloaded completely:
#    stopped, its file and systemd's note of its last run deleted, and systemd told to forget
#    it. systemd otherwise counts the slots of the new times since the timer was last started
#    (or last ran) as missed, and starts the job the moment the timer is loaded. Checked on
#    systemd 255: writing new times over the old file starts the job at once; unloading the
#    timer first does not, and neither does a first install.
for unit in $WANTED; do
  [[ "$unit" == *.timer ]] || continue
  if ! cmp -s "$DIR/$unit" "$UNITS/$unit" || ! systemctl is-active --quiet "$unit"; then
    sudo -n systemctl disable --now --quiet "$unit" 2> /dev/null || true
    sudo -n rm -f "$UNITS/$unit" "$STAMPS/stamp-$unit"
  fi
done
sudo -n systemctl daemon-reload # forgets every timer whose file is gone

# 6. Only what changed or is missing is written. A timer that did not change keeps running untouched.
for unit in $WANTED; do
  cmp -s "$DIR/$unit" "$UNITS/$unit" || sudo -n install -m 644 "$DIR/$unit" "$UNITS/$unit"
done
sudo -n systemctl daemon-reload
for unit in $WANTED; do
  [[ "$unit" == *.timer ]] || continue
  sudo -n systemctl enable --quiet "$unit"
  sudo -n systemctl start "$unit"
done
echo "== 설치됨 (서버 시간 기준)"
systemctl list-timers 'folio-job-*' --all --no-pager

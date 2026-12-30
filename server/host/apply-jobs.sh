#!/usr/bin/env bash
# Installs the jobs file (FOLIO_JOBS_FILE, see server/jobs.example.toml) on one machine's own scheduler.
# Run from a checkout on the development machine.
#
#   FOLIO_JOBS_FILE=<jobs.toml> server/host/apply-jobs.sh <machine> [--check]
#
#   <machine>  the machine's key in the job table (server1, mac1)
#   --check    only show what would be installed and when each job runs next
#
# Times are shown in FOLIO_TIMEZONE; set it to the server's value.
#
# It generates the timer files from the job table, shows the next run times, copies the files
# and server/host/folio-job to the machine, installs them, and removes what left the job table.
# Timers are never edited by hand: change the job table and run this again.
set -Eeuo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
HOST=${1:-}
MODE=${2:-apply}
[[ -n "$HOST" && ( "$MODE" == apply || "$MODE" == --check ) ]] || {
  echo "usage: FOLIO_JOBS_FILE=<jobs.toml> server/host/apply-jobs.sh <machine> [--check]" >&2
  exit 2
}
OUT=$(mktemp -d "${TMPDIR:-/tmp}/folio-jobs.XXXXXX")
trap 'rm -rf "$OUT"' EXIT
: "${FOLIO_JOBS_FILE:?set FOLIO_JOBS_FILE to the jobs file (kept outside this public repo)}"
(cd "$HERE/.." && uv run --quiet python -m folio_server.jobs.units --jobs-file "$FOLIO_JOBS_FILE" --host "$HOST" --out "$OUT/units") > /dev/null
field() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$OUT/units/manifest.json" "$1"; }
KIND=$(field kind)
SSH=$(field ssh)

python3 - "$OUT/units/manifest.json" << 'PY'
import json, sys
info = json.load(open(sys.argv[1]))
print(f"== {info['name']} ({info['host']}, {info['kind']}) 설치본 표식 {info['manifest']}")
for job in info["jobs"]:
    print(f"  {job['name']:<14} {job['schedule']:<34} 다음 실행({info['shown_in']}): {', '.join(job['next'])}")
print(f"  파일 {len(info['units'])}개: " + ", ".join(info["units"]))
PY
[[ "$MODE" == apply ]] || exit 0

cp "$HERE/folio-job" "$HERE/apply-$KIND.sh" "$OUT/units/"
REMOTE=$(ssh "$SSH" 'mktemp -d "${TMPDIR:-/tmp}/folio-jobs.XXXXXX"')
[[ "$REMOTE" == /* ]] || { echo "apply-jobs: could not make a folder on $SSH" >&2; exit 1; }
scp -q "$OUT/units/"* "$SSH:$REMOTE/"
ssh "$SSH" "bash '$REMOTE/apply-$KIND.sh' '$REMOTE'; code=\$?; rm -rf '$REMOTE'; exit \$code"

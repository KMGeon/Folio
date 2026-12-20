#!/usr/bin/env bash
# 서버 첫 준비 또는 컨트롤러 갱신 (사람이 검토한 뒤 실행). 앱 배포와 따로 한다.
#   scp -r deploy <서버>:/tmp/folio2-deploy && ssh <서버> bash /tmp/folio2-deploy/install.sh
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ROOT=${FOLIO_ROOT:-/home/ubuntu/folio2}
install -d -m 755 "$ROOT" "$ROOT/bin" "$ROOT/bin/compose" "$ROOT/bin/db" "$ROOT/router" "$ROOT/router-run" "$ROOT/state" "$ROOT/work" "$ROOT/backups"
install -d -m 700 "$ROOT/env"
sudo install -d -o "$(id -u)" -g "$(id -g)" -m 755 /var/lib/folio2/static
install -m 755 "$HERE/folio-deploy" "$ROOT/bin/folio-deploy"
install -m 644 "$HERE"/compose/*.yaml "$ROOT/bin/compose/"
install -m 755 "$HERE/db/init.sh" "$ROOT/bin/db/init.sh"
install -m 755 "$HERE/backup/db-backup.sh" "$ROOT/bin/db-backup.sh"
install -d -m 755 "$ROOT/config"
[[ -f "$ROOT/router/active.map" ]] || printf 'server blue\nweb blue\n' > "$ROOT/router/active.map"
chmod 644 "$ROOT/router/active.map"
docker network inspect folio2 >/dev/null 2>&1 || docker network create folio2 >/dev/null
docker run --rm --network host --user "$(id -u):$(id -g)" -v "$HERE/haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro" \
  -v "$ROOT/router:/usr/local/etc/haproxy/router:ro" haproxy:3.2-alpine haproxy -c -f /usr/local/etc/haproxy/haproxy.cfg
if ! cmp -s "$HERE/haproxy.cfg" "$ROOT/haproxy.cfg" 2>/dev/null || ! docker inspect folio2-router >/dev/null 2>&1; then
  install -m 644 "$HERE/haproxy.cfg" "$ROOT/haproxy.cfg"
  docker rm -f folio2-router >/dev/null 2>&1 || true
  docker run -d --name folio2-router --network host --user "$(id -u):$(id -g)" --restart unless-stopped \
    -v "$ROOT/haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro" -v "$ROOT/router:/usr/local/etc/haproxy/router:ro" \
    -v "$ROOT/router-run:/run/haproxy" haproxy:3.2-alpine >/dev/null
fi
echo "folio2 controller installed in $ROOT"

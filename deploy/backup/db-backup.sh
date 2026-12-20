#!/usr/bin/env bash
# Folio DB 백업 (오라클, 예약 작업 folio-db-backup 이 부른다).
# pg_dump 사용자 지정 형식 → 목록을 읽어 깨지지 않았는지 확인 → 오래된 것 지움.
set -Eeuo pipefail
ROOT=${FOLIO_ROOT:-/home/ubuntu/folio2}
KEEP_DAYS=${FOLIO_BACKUP_KEEP_DAYS:-14}
DIR="$ROOT/backups"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
OUT="$DIR/folio-$STAMP.dump"
umask 077
# 덤프는 표준 출력으로 받아 이 사용자 소유·권한 600 으로 쓴다 (컨테이너가 파일을 만들면 root 소유가 된다).
docker exec folio2-base-db-1 pg_dump -U postgres -d folio -Fc -Z 6 > "$DIR/.folio-$STAMP.dump.part"
docker exec -i folio2-base-db-1 pg_restore --list < "$DIR/.folio-$STAMP.dump.part" > /dev/null
mv "$DIR/.folio-$STAMP.dump.part" "$OUT"
ln -sfn "$(basename "$OUT")" "$DIR/latest.dump"
find "$DIR" -maxdepth 1 -name 'folio-*.dump' -mtime +"$KEEP_DAYS" -delete
echo "backup ok: $(basename "$OUT") $(du -h "$OUT" | cut -f1)"

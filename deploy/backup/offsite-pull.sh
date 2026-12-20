#!/usr/bin/env bash
# Folio 원격 백업 (맥미니, 예약 작업 folio-offsite-backup 이 부른다).
# 오라클의 가장 최근 덤프를 받아 와 크기·목록을 확인하고 오래된 것을 지운다.
# FOLIO_BACKUP_SSH: 오라클에 닿는 ssh 별칭, FOLIO_BACKUP_REMOTE: 오라클 쪽 백업 폴더
set -Eeuo pipefail
SSH_HOST=${FOLIO_BACKUP_SSH:?FOLIO_BACKUP_SSH}
REMOTE=${FOLIO_BACKUP_REMOTE:-/home/ubuntu/folio2/backups}
DEST=${FOLIO_BACKUP_DEST:-$HOME/folio-backup}
KEEP_DAYS=${FOLIO_BACKUP_KEEP_DAYS:-30}
umask 077
mkdir -p "$DEST"
name=$(ssh "$SSH_HOST" "readlink '$REMOTE/latest.dump'")
[[ "$name" =~ ^folio-[0-9TZ]+\.dump$ ]] || { echo "unexpected latest: $name" >&2; exit 1; }
if [[ ! -f "$DEST/$name" ]]; then
  scp -q "$SSH_HOST:$REMOTE/$name" "$DEST/.$name.part"
  remote_size=$(ssh "$SSH_HOST" "stat -c %s '$REMOTE/$name'")
  local_size=$(stat -f %z "$DEST/.$name.part" 2>/dev/null || stat -c %s "$DEST/.$name.part")
  [[ "$remote_size" == "$local_size" ]] || { echo "size mismatch" >&2; rm -f "$DEST/.$name.part"; exit 1; }
  mv "$DEST/.$name.part" "$DEST/$name"
fi
find "$DEST" -maxdepth 1 -name 'folio-*.dump' -mtime +"$KEEP_DAYS" -delete
echo "offsite ok: $name"

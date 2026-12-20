#!/usr/bin/env bash
# 한 번 쓰는 이전 도구: 예전 folio-memory DB(public.memory_*) → 새 DB 의 스키마 memory.
#   bash deploy/db/import-memory.sh <예전 DB 컨테이너> <예전 DB 이름> <예전 DB 사용자> <move_to_schema.sql>
# 1) 예전 DB 를 pg_dump → 2) 새 DB 서버 안의 임시 DB 에 복원 → 3) move_to_schema.sql 로 memory 스키마로 옮김
# → 4) 스키마 memory 만 다시 덤프해 folio DB 에 folio_memory 소유로 복원 → 5) 개수 비교.
# 스키마 memory 가 이미 비어 있지 않으면 멈춘다 (덮어쓰지 않는다).
set -Eeuo pipefail
SRC_CONTAINER=${1:?old db container}; SRC_DB=${2:?old db name}; SRC_USER=${3:?old db user}; MOVE_SQL=${4:?move_to_schema.sql}
DST=${FOLIO_DB_CONTAINER:-folio2-base-db-1}
TMPDB=folio_memory_import
psql_dst() { docker exec -i "$DST" psql -v ON_ERROR_STOP=1 -U postgres -Atq "$@"; }

existing=$(psql_dst -d folio -c "select count(*) from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='memory' and c.relkind='r'")
if [[ "$existing" != 0 ]]; then
  echo "schema memory already has $existing tables; drop it first if you really mean to re-import" >&2
  exit 1
fi
echo "1/5 dump old"
docker exec "$SRC_CONTAINER" pg_dump -U "$SRC_USER" -d "$SRC_DB" -Fc -Z 1 > /tmp/folio-memory-old.dump.$$
trap 'rm -f /tmp/folio-memory-old.dump.$$ /tmp/folio-memory-moved.dump.$$ /tmp/folio-memory-moved.list.$$; docker exec "$DST" dropdb -U postgres --if-exists "$TMPDB" >/dev/null 2>&1 || true' EXIT
echo "2/5 restore into temporary database"
docker exec "$DST" dropdb -U postgres --if-exists "$TMPDB"
docker exec "$DST" createdb -U postgres "$TMPDB"
docker exec -i "$DST" pg_restore -U postgres -d "$TMPDB" --no-owner --no-privileges < /tmp/folio-memory-old.dump.$$
echo "3/5 move to schema memory"
psql_dst -d "$TMPDB" < "$MOVE_SQL"
echo "4/5 copy schema memory into folio as folio_memory"
docker exec "$DST" pg_dump -U postgres -d "$TMPDB" -n memory -Fc -Z 1 > /tmp/folio-memory-moved.dump.$$
psql_dst -d folio -c "drop schema memory cascade; create schema memory authorization folio_memory"
# 스키마 자체는 위에서 folio_memory 소유로 만들었으므로 목록에서 뺀다 (folio_memory 는 DB 에 스키마를 만들 권한이 없다)
docker exec -i "$DST" pg_restore -l < /tmp/folio-memory-moved.dump.$$ | grep -v -E '^[0-9]+; [0-9]+ [0-9]+ SCHEMA - memory ' > /tmp/folio-memory-moved.list.$$
docker cp /tmp/folio-memory-moved.list.$$ "$DST:/tmp/moved.list"
docker exec -i "$DST" pg_restore -U postgres -d folio --no-owner --no-privileges --role=folio_memory -L /tmp/moved.list < /tmp/folio-memory-moved.dump.$$
docker exec "$DST" rm -f /tmp/moved.list
psql_dst -d folio -c "alter schema memory owner to folio_memory"
echo "5/5 compare row counts"
for t in $(psql_dst -d "$TMPDB" -c "select relname from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='memory' and c.relkind='r' order by 1"); do
  a=$(psql_dst -d "$TMPDB" -c "select count(*) from memory.$t"); b=$(psql_dst -d folio -c "select count(*) from memory.$t")
  printf '%-28s %8s %8s %s\n' "$t" "$a" "$b" "$([[ "$a" == "$b" ]] && echo ok || echo MISMATCH)"
  [[ "$a" == "$b" ]] || exit 1
done
echo "import ok"

# vector 0.8.7(pg17)에 고정하고 한국어 키워드 검색용 pg_bigm을 태그로 고정해 올린다. linux/amd64·arm64 둘 다 빌드된다.
# 배포 이름: folio-db:<tag> (deploy). 시험 이름: folio-memory-postgres:0.8.7-bigm.
FROM pgvector/pgvector:0.8.7-pg17
ARG PG_BIGM_REF=v1.2-20250903
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential postgresql-server-dev-17 git ca-certificates libicu-dev \
 && git clone --depth 1 --branch "$PG_BIGM_REF" https://github.com/pgbigm/pg_bigm.git /tmp/pg_bigm \
 && cd /tmp/pg_bigm && make USE_PGXS=1 with_llvm=no && make USE_PGXS=1 with_llvm=no install \
 && apt-get purge -y build-essential postgresql-server-dev-17 git \
 && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* /tmp/pg_bigm

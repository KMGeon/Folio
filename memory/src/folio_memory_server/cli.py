"""folio-memory-server 명령: migrate · worker · create-key · reindex · import-mem0 · dream · profile-seed · doctor · openapi."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from folio_memory_server import config, container
from folio_memory_server.admin.auth import create_key
from folio_memory_server.ai.runtime import Runtime
from folio_memory_server.db import migrate


def main(argv=None):
    ap = argparse.ArgumentParser(prog="folio-memory-server")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate", help="DB 구조 적용")
    sub.add_parser("move-to-schema", help="예전 public.memory_* 표를 MEMORY_DB_SCHEMA로 옮기기 (한 번)")
    w = sub.add_parser("worker", help="추출·드림 작업자")
    w.add_argument("--once", action="store_true")
    k = sub.add_parser("create-key", help="API 키 만들기 (원문은 --out 파일에만)")
    k.add_argument("--name", required=True)
    k.add_argument("--profile")
    k.add_argument("--agent")
    k.add_argument("--reads-shared", action="store_true")
    k.add_argument("--inject-briefs", action="store_true")
    k.add_argument("--account")
    k.add_argument("--out", help="키 원문을 이 파일에만 쓴다")
    sub.add_parser("reindex", help="색인 전체 다시 만들기")
    im = sub.add_parser("import-mem0", help="mem0 JSONL → legacy 에피소드")
    im.add_argument("path")
    im.add_argument("--profile-from", choices=["domain", "user_id"], default="domain")
    im.add_argument("--limit", type=int)
    d = sub.add_parser("dream", help="한 profile 드림을 지금 실행")
    d.add_argument("profile")
    d.add_argument("--include-legacy", action="store_true")
    d.add_argument("--held", action="store_true", help="보류한 노트를 닫힌 것까지 지금 모두 다시 읽는다")
    ps = sub.add_parser("profile-seed", help="사람이 쓴 공용 브리프를 드림이 고치는 나 프로필로 옮기기 (기본은 미리보기, 쓰기 없음)")
    ps.add_argument("--account", help="로그인 아이디 (기본: MEMORY_DEFAULT_ACCOUNT)")
    ps.add_argument("--plan", type=Path, help="미리보기를 이 파일에 남긴다. --apply면 이 파일에 남긴 그대로 반영한다")
    ps.add_argument("--apply", action="store_true", help="--plan 파일을 반영한다 (모델을 다시 부르지 않는다)")
    sub.add_parser("doctor", help="저장 상태 점검 (읽기만)")
    sub.add_parser("openapi", help="OpenAPI 문서(JSON)를 표준 출력에 쓴다. 설정·DB 없이 돈다 (web 타입 생성용)")
    a = ap.parse_args(argv)
    if a.cmd == "profile-seed" and a.apply and not a.plan:
        ps.error("--apply에는 미리보기에서 남긴 --plan 파일이 필요합니다")
    if a.cmd == "openapi":
        from folio_memory_server.main import create_app

        print(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    s = config.load()
    if a.cmd == "migrate":
        print(json.dumps({"applied": migrate(s.database_url, s.db_schema)}))
        return 0
    if a.cmd == "move-to-schema":
        from folio_memory_server.db.migrate import move_to_schema

        print(json.dumps(move_to_schema(s.database_url, s.db_schema)))
        return 0
    app = container.build(s)
    try:
        if a.cmd == "worker":
            from folio_memory_server.worker import runner

            if a.once:
                runner.schedule(app)
                print(json.dumps(runner.drain(app), default=str, ensure_ascii=False))
            else:
                import threading

                stop = threading.Event()
                runner.install_signal_handlers(stop)
                runner.loop(app, stop=stop, current_app=Runtime(app).current)
        elif a.cmd == "create-key":
            with app.db.tx() as conn:
                kid, raw = create_key(conn, a.account or s.default_account, a.name, a.profile, a.reads_shared, a.inject_briefs, a.agent)
            if a.out:
                with open(a.out, "w") as f:
                    f.write(raw)
                print(json.dumps({"id": kid, "prefix": raw[:8], "written_to": a.out}))
            else:
                print(raw)
        elif a.cmd == "reindex":
            from folio_memory_server.search.reindex import reindex

            print(json.dumps(reindex(app, s.default_account)))
        elif a.cmd == "import-mem0":
            from folio_memory_server.ingest.importer import import_mem0

            print(json.dumps(import_mem0(app, a.path, s.default_account, a.profile_from, limit=a.limit)))
        elif a.cmd == "dream":
            from folio_memory_server.pages import dream

            print(
                json.dumps(
                    dream.run(app, s.default_account, a.profile, include_legacy=a.include_legacy, reread_held=a.held),
                    default=str,
                    ensure_ascii=False,
                )
            )
        elif a.cmd == "profile-seed":
            from folio_memory_server.pages import profile_seed

            account = a.account or s.default_account
            try:
                if a.apply:
                    plan = profile_seed.read_plan(a.plan)
                    profile_seed.apply(app, account, plan)
                    head = "반영했습니다. 이전 판은 그대로 남아 있습니다. 계획 파일은 이제 지워도 됩니다"
                else:
                    plan = profile_seed.preview(app, account)
                    head = "미리보기입니다. 아무것도 반영하지 않았습니다"
                    if a.plan:
                        profile_seed.write_plan(a.plan, plan)
                        head += f" (이대로 반영: --apply --plan {a.plan})"
                print(profile_seed.describe(plan, head))
            except (profile_seed.SeedError, OSError) as e:  # OSError: 계획 파일을 쓸 수 없는 자리
                print(e, file=sys.stderr)
                return 1
        elif a.cmd == "doctor":
            from folio_memory_server.admin import doctor

            r = doctor.run(app.db)
            print(json.dumps(r, ensure_ascii=False, indent=1))
            return 0 if r["ok"] else 1
    finally:
        app.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

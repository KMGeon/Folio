"""folio-memory-server 명령: migrate · worker · create-key · reindex · dream · profile-seed · doctor · openapi."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from folio_memory_server import config, container
from folio_memory_server.ai.runtime import Runtime
from folio_memory_server.db import migrate
from folio_memory_server.db.migrate import TablesInPublicError
from folio_memory_server.shared.auth import create_key


def main(argv: Sequence[str] | None = None):
    ap = argparse.ArgumentParser(prog="folio-memory-server")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate", help="DB 구조 적용")
    w = sub.add_parser("worker", help="추출·드림 작업자")
    w.add_argument("--once", action="store_true")
    k = sub.add_parser("create-key", help="memory를 따로 띄울 때 쓰는 키 만들기 (--out을 주면 원문을 그 파일에만 쓴다)")
    k.add_argument("--name", required=True)
    k.add_argument("--profile")
    k.add_argument("--agent")
    k.add_argument("--reads-shared", action="store_true")
    k.add_argument("--inject-briefs", action="store_true")
    k.add_argument("--account")
    k.add_argument("--out", help="키 원문을 이 파일에만 쓴다")
    sub.add_parser("reindex", help="색인 전체 다시 만들기")
    d = sub.add_parser("dream", help="한 profile 드림을 지금 실행")
    d.add_argument("profile")
    d.add_argument("--held", action="store_true", help="보류한 노트를 닫힌 것까지 지금 모두 다시 읽는다")
    rv = sub.add_parser("review", help="한 profile의 페이지를 지금 한 번 돌아본다 (겹친 페이지 합치기, 어긋난 사실 고치기)")
    rv.add_argument("profile")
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
        try:
            print(json.dumps({"applied": migrate(s.database_url.get_secret_value(), s.db_schema)}))
        except TablesInPublicError as e:
            print(e, file=sys.stderr)
            return 1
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
        elif a.cmd == "dream":
            from folio_memory_server.pages import dream

            print(
                json.dumps(
                    dream.run(app, s.default_account, a.profile, reread_held=a.held),
                    default=str,
                    ensure_ascii=False,
                )
            )
        elif a.cmd == "review":
            from folio_memory_server.pages import review

            print(json.dumps(review.run(app, s.default_account, a.profile), default=str, ensure_ascii=False))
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

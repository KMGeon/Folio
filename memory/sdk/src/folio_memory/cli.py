"""folio-memory 명령.

  folio-memory login --server https://<도메인> [--agent 이름]
                                          server 주소·키 저장: server_url = 그 주소, url = 그 주소/memory
  folio-memory --url http://127.0.0.1:8890 login  memory에 바로 붙기 (개발용, 우편함 없음)
                                          (키는 표준 입력으로, 화면에 안 찍힘)
  folio-memory set-server https://<도메인>  옛 설정에 우편함 주소(server_url)만 더함 (키는 그대로)
  folio-memory set-agent 이름 | --clear   이 기기의 에이전트 이름(우편함 주소·브리프 칸)만 정하거나 지움
  folio-memory status [--agent 이름]      연결과 에이전트 이름 확인 (--agent: 저장하지 않고 그 이름으로 확인)
  folio-memory remember "사실" [--repo R] [--inferred]
                                          기억 하나 저장. 사용자가 직접 한 말로 남긴다 (AI가 정리한 것이면 --inferred)
  folio-memory search "질문" [-k 5]        검색
  folio-memory brief [--agent A]          1계층 브리프 (공용 + 이 에이전트 칸)
  folio-memory brief all                  모든 칸
  folio-memory brief set [SCOPE] < 파일   칸 하나 고치기 (SCOPE 없으면 이 에이전트 칸.
                                          에이전트 토큰은 자기 칸만. 공용 칸은 드림이 자동으로 고친다)
  folio-memory brief install [--agent claude-code] [--file 경로]
                                          (예전 방식) 유저 CLAUDE.md에 `@브리프 파일` 한 줄을 넣는다. 넣지 않아도
                                          Claude Code는 rules/folio-profile.md로 읽는다
  folio-memory profile sync [--agent claude-code|antigravity|kimi]
                                          지금 프로필을 그 AI가 읽는 파일에 쓴다 (세션 시작 훅이 하는 일)
  folio-memory pages / page TYPE SLUG / history TYPE SLUG
  folio-memory upload FILE [--format auto] [--session ID]   대화 기록 파일 올리기
  folio-memory cards / approve ID / reject ID / usage
  folio-memory inbox list / agents / send TO BODY / read UP_TO / me [--role R] [--receives pull|search]
  folio-memory mcp                        stdio MCP 다리
  folio-memory hook EVENT --agent A       플러그인 훅 (stdin JSON)
모든 명령은 --json 으로 기계용 출력을 낸다.
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

from . import brief_file, hooks, mcp_stdio, release, transcripts
from ._version import __version__
from .client import FolioMemoryError, MemoryClient
from .config import Config, check_agent_name, load_config, memory_url_of, save_config, saved_fields, update_config
from .inbox import RECEIVES, InboxClient


def _print(obj, as_json: bool, human=None) -> None:
    if as_json or human is None:
        print(json.dumps(obj, ensure_ascii=False, indent=1, default=str))
    else:
        human(obj)


def _hits(hits) -> None:
    if not hits:
        print("(결과 없음)")
    for i, h in enumerate(hits, 1):
        meta = " · ".join(x for x in (h.source, f"{h.age_days}일 전" if h.age_days is not None else "", h.repo or "") if x)
        print(f"{i}. [{h.score:.2f}] {meta}\n   {h.text.strip()[:400]}")
        for line in h.evidence_lines("   "):
            print(line)


DEFAULT_PLUGIN_AGENT = "claude-code"
TOOL = "cli"  # 명령줄이 보내는 요청의 도구 이름
AGENT_SOURCES = {"argument": "인자", "env": "환경 변수 FOLIO_MEMORY_AGENT", "file": "설정 파일"}


def _brief(c: MemoryClient, a) -> None:
    plugin = a.agent or DEFAULT_PLUGIN_AGENT
    if a.action == "show":
        data = c.brief(agent=a.agent) if a.agent else hooks.brief_for(c, plugin)
        _print(data, a.json, lambda o: print(brief_file.render(o, plugin).split("\n", 1)[1].strip() or "(비어 있음)"))
    elif a.action == "all":
        _print(
            c.briefs(),
            a.json,
            lambda o: [print(f"## {s['scope']} (v{s['version']})\n{s['body'] or '(비어 있음)'}\n") for s in o["scopes"]],
        )
    elif a.action == "set":
        scope = a.scope or c.brief().get("agent")
        if not scope:
            raise SystemExit("에이전트 이름이 없습니다: folio-memory set-agent <이름> 으로 정하거나 folio-memory brief set SCOPE < 파일")
        saved = c.set_brief(scope, sys.stdin.read(), a.base_version)
        if saved["status"] == "stale":
            raise FolioMemoryError(409, "읽은 뒤에 이 칸이 바뀌어 저장하지 않았습니다. 다시 읽고 고쳐 주세요")
        _print(saved, a.json, lambda o: print(f"{scope}: {o['status']} v{o.get('brief_version', '-')}"))
    else:
        try:
            target, added = brief_file.install(plugin, a.file)
            data = hooks.brief_for(c, plugin)
            written = brief_file.path(plugin)
            for error in brief_file.write(plugin, data).values():
                raise error
            if brief_file.imported(plugin):
                brief_file.deliver(plugin, data)  # 이제 CLAUDE.md로 읽으니 rules 파일을 치운다
        except (OSError, ValueError) as e:
            raise SystemExit(f"오류: {e}") from None
        out = {"file": str(target), "added": added, "brief": str(written)}
        _print(out, a.json, lambda o: print(f"{'넣음' if added else '이미 있음'}: {target}\n브리프 파일: {written}"))


def _profile_sync(c: MemoryClient, agent: str, as_json: bool) -> None:
    try:
        file, changed = brief_file.deliver(agent, hooks.brief_for(c, agent), c.config.agent)
    except (OSError, ValueError) as e:
        raise SystemExit(f"오류: {e}") from None
    out = {"agent": agent, "file": str(file), "changed": changed}
    _print(out, as_json, lambda o: print(f"{'고침' if changed else '그대로'}: {file}"))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="folio-memory", description="folio-memory CLI")
    ap.add_argument("--version", action="version", version=__version__)
    ap.add_argument("--json", action="store_true", help="JSON 출력")
    ap.add_argument("--url")
    ap.add_argument("--profile")
    sub = ap.add_subparsers(dest="cmd", required=True)
    lg = sub.add_parser("login", help="서버 주소·키 저장")
    lg.add_argument("--server", default=None, help="server 뿌리 주소 https://<도메인> (memory 주소는 여기에 /memory)")
    lg.add_argument("--agent", help="이 기기의 에이전트 이름 (예: laptop). 안 주면 저장된 이름을 그대로 둔다")
    ss = sub.add_parser("set-server", help="우편함 주소(server_url)만 저장")
    ss.add_argument("server_url")
    sa = sub.add_parser("set-agent", help="에이전트 이름만 저장").add_mutually_exclusive_group(required=True)
    sa.add_argument("name", nargs="?")
    sa.add_argument("--clear", action="store_true", help="저장된 이름을 지운다")
    st = sub.add_parser("status")
    st.add_argument("--agent", help="저장하지 않고 이 이름으로 확인한다")
    r = sub.add_parser("remember", aliases=["add"])
    r.add_argument("text")
    r.add_argument("--repo")
    r.add_argument("--kind", default="event")
    r.add_argument("--inferred", action="store_true", help="사용자가 한 말이 아니라 AI가 정리하거나 짐작한 것")
    s = sub.add_parser("search", aliases=["recall"])
    s.add_argument("query")
    s.add_argument("-k", "--top-k", type=int, default=5)
    s.add_argument("--repo")
    s.add_argument("--type")
    s.add_argument("--evidence", action="store_true")
    br = sub.add_parser("brief", help="1계층 브리프")
    br.add_argument("action", nargs="?", default="show", choices=["show", "all", "set", "install"])
    br.add_argument("scope", nargs="?", help="set: shared 또는 에이전트 이름")
    br.add_argument("--agent", help=f"이 칸을 받는다 (기본: 내 에이전트). install: 플러그인 이름 (기본 {DEFAULT_PLUGIN_AGENT})")
    br.add_argument("--base-version", type=int, help="set: 읽은 판 번호 (brief all의 v 뒤 숫자). 그사이 바뀌었으면 저장하지 않는다")
    br.add_argument(
        "--file", type=Path, help="install: 가져오기 줄을 넣을 지침 파일 (기본: $CLAUDE_CONFIG_DIR/CLAUDE.md 또는 ~/.claude/CLAUDE.md)"
    )
    pf = sub.add_parser("profile", help="나 프로필을 AI가 읽는 파일에 쓰기")
    pf.add_argument("action", choices=["sync"])
    pf.add_argument("--agent", default=DEFAULT_PLUGIN_AGENT, choices=brief_file.FILE_AGENTS, help="프로필을 읽을 도구 이름")
    pg = sub.add_parser("pages")
    pg.add_argument("--type")
    pg.add_argument("--repo")
    p1 = sub.add_parser("page")
    p1.add_argument("type")
    p1.add_argument("slug")
    hi = sub.add_parser("history")
    hi.add_argument("type")
    hi.add_argument("slug")
    hi.add_argument("--version", type=int)
    up = sub.add_parser("upload", help="대화 기록 파일 올리기")
    up.add_argument("file")
    up.add_argument("--format", default="auto", choices=["auto", *transcripts.PARSERS])
    up.add_argument("--session")
    up.add_argument("--repo")
    sub.add_parser("cards")
    for name in ("approve", "reject"):
        c = sub.add_parser(name)
        c.add_argument("card_id")
    u = sub.add_parser("usage")
    u.add_argument("--days", type=int, default=30)
    ib = sub.add_parser("inbox", help="folio 우편함").add_subparsers(dest="inbox_cmd", required=True)
    il = ib.add_parser("list", help="안 읽은 편지 (읽음 표시 안 함)")
    il.add_argument("--limit", type=int, default=20)
    ib.add_parser("agents", help="주소록")
    isd = ib.add_parser("send", help="편지 보내기")
    isd.add_argument("to")
    isd.add_argument("body")
    ird = ib.add_parser("read", help="UP_TO 번까지 읽음 표시")
    ird.add_argument("up_to", type=int)
    ime = ib.add_parser("me", help="주소록의 내 줄 쓰기")
    ime.add_argument("--role")
    ime.add_argument("--receives", choices=RECEIVES)
    ra = sub.add_parser("release-apply", help="고정된 명령으로 플러그인을 업데이트 (세션 시작 훅이 뒤에서 띄운다)")
    ra.add_argument("target", help="원하는 판 (예: 0.4.0)")
    sub.add_parser("mcp", help="stdio MCP 다리")
    hk = sub.add_parser("hook", help="플러그인 훅")
    hk.add_argument("event")
    hk.add_argument("--agent", default="claude-code", choices=hooks.AGENTS, help="훅을 부르는 도구 이름")
    return ap


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    if a.cmd == "hook":
        return hooks.main([a.event, "--agent", a.agent])
    if a.cmd == "mcp":
        return mcp_stdio.main()
    if a.cmd == "release-apply":
        return release.apply(a.target)
    if a.cmd == "login":
        return _login(a)
    if a.cmd == "set-server":
        return _set_server(a.server_url)
    if a.cmd == "set-agent":
        return _set_agent(None if a.clear else a.name)
    if a.cmd == "status":
        return _status(load_config(url=a.url, profile=a.profile, agent=a.agent, tool=TOOL), a.json)
    c = MemoryClient(url=a.url, profile=a.profile, tool=TOOL)
    try:
        if a.cmd == "inbox":
            _inbox(InboxClient(c.config), a)
        elif a.cmd in ("remember", "add"):
            _print(
                c.remember(a.text, repo=a.repo, kind=a.kind, agent="cli", origin="inferred" if a.inferred else "user"),
                a.json,
                lambda o: print(f"{'저장함' if o['created'] else '이미 있음'} · id {o['id']} · profile {o['profile']}"),
            )
        elif a.cmd in ("search", "recall"):
            hits = c.recall(a.query, a.top_k, repo=a.repo, type=a.type, include_evidence=a.evidence, agent="cli")
            _print([h.__dict__ for h in hits], a.json, lambda _: _hits(hits))
        elif a.cmd == "brief":
            _brief(c, a)
        elif a.cmd == "profile":
            _profile_sync(c, a.agent, a.json)
        elif a.cmd == "pages":
            _print(
                c.pages(type=a.type, repo=a.repo),
                a.json,
                lambda ps: (
                    [print(f"{p['type']}/{p['slug']} v{p['version']} · {p['title']} — {p['summary']}") for p in ps]
                    or print("(페이지 없음)")
                ),
            )
        elif a.cmd == "page":
            _print(
                c.page(a.type, a.slug),
                a.json,
                lambda o: print(f"# {o['page']['title']} (v{o['page']['version']})\n\n{o['page']['current']}"),
            )
        elif a.cmd == "history":
            pid = c.page(a.type, a.slug)["page"]["id"]
            _print(
                c.history(pid, a.version),
                a.json,
                lambda o: [print(f"v{h['version']} {h['created_at'][:10]} · {h['change']}") for h in o["history"]],
            )
        elif a.cmd == "upload":
            fmt = transcripts.detect(a.file) if a.format == "auto" else a.format
            lines, _ = transcripts.PARSERS[fmt](a.file, 0)
            sid = a.session or Path(a.file).stem
            r = c.upload_lines(sid, lines, repo=a.repo, agent=fmt) if lines else {"inserted": 0, "duplicates": 0}
            _print(
                {"format": fmt, "session": sid, "lines": len(lines), **r},
                a.json,
                lambda o: print(f"{o['format']} · {o['lines']}줄 중 새로 {o['inserted']} · 중복 {o['duplicates']}"),
            )
        elif a.cmd == "cards":
            _print(c.cards(), a.json, lambda cs: [print(f"{x['id']} {x['kind']} · {x['title']}") for x in cs] or print("(대기 카드 없음)"))
        elif a.cmd in ("approve", "reject"):
            _print(c.decide_card(a.card_id, a.cmd == "approve"), a.json, lambda o: print(o["status"]))
        elif a.cmd == "usage":
            _print(
                c.usage(a.days),
                a.json,
                lambda o: [
                    print(
                        f"{r['day']} {r['provider']}/{r['model']} {r['purpose']}: {r['calls']}회 in {r['input_tokens']} out {r['output_tokens']}"
                    )
                    for r in o["usage"]
                ],
            )
    except FolioMemoryError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2
    return 0


def _ask_key() -> str:
    return sys.stdin.readline().strip() if not sys.stdin.isatty() else getpass.getpass("API 키 (화면에 안 보임): ").strip()


def _login(a: argparse.Namespace) -> int:
    """--server 가 있으면 server_url = 그 주소, url = 그 주소 + /memory. --url 만 있으면 memory에 바로 붙는다."""
    try:
        saved_fields()  # 저장할 수 없는 파일이면 키를 묻기 전에 알린다
        agent = check_agent_name(a.agent) if a.agent is not None else None
    except ValueError as e:
        print(f"저장하지 않음: {e}", file=sys.stderr)
        return 1
    current = load_config()
    server = a.server
    if server is None and a.url is None:
        server = (
            input(f"server 주소 https://<도메인> [{current.server_url or '없음: memory ' + current.url}]: ").strip() or current.server_url
        )
    url = a.url or (memory_url_of(server) if server else current.url)
    key = _ask_key()
    client = MemoryClient(url=url, api_key=key, agent=agent, tool=TOOL)
    try:
        client.recall("연결 확인", top_k=1)
    except FolioMemoryError as e:
        print(f"연결 실패: {e}", file=sys.stderr)
        return 1
    path = save_config(url, key, a.profile, server_url=server, agent=agent)
    now = load_config(tool=TOOL)
    print(f"저장함: {path} (권한 600, 키 길이 {len(key)}) · memory {client.config.url} · {_agent_label(now)} · 우편함 {_inbox_status(now)}")
    return 0


def _set_agent(name: str | None) -> int:
    """설정 파일의 에이전트 이름만 고친다. None이면 그 칸을 지운다."""
    try:
        path = update_config(agent=name)
    except ValueError as e:
        print(f"저장하지 않음: {e}", file=sys.stderr)
        return 1
    now = load_config()
    print(f"저장함: {path} · {_agent_label(now)}")
    if now.agent_source == "env":
        print("참고: 환경 변수 FOLIO_MEMORY_AGENT가 설정 파일보다 먼저 쓰입니다.")
    print("확인: folio-memory status")
    return 0


def _agent_label(cfg: Config) -> str:
    if not cfg.agent:
        return "에이전트 없음 (토큰에 고정된 이름이 있으면 그 이름이 쓰임)"
    return f"에이전트 {cfg.agent} ({AGENT_SOURCES[cfg.agent_source or 'argument']})"


def _status(cfg: Config, as_json: bool) -> int:
    """훅은 실패해도 조용하다. 잘못된 에이전트 이름은 여기서 보이므로, 서버가 거절해도 끝까지 보여 준다."""
    health, errors = {"ok": False}, []
    try:
        saved_fields()
    except ValueError as e:
        errors.append(str(e))
    try:
        health = MemoryClient(config=cfg).health()
    except FolioMemoryError as e:
        errors.append(str(e))
    out = {
        "url": cfg.url,
        "configured": cfg.configured,
        **health,
        "server_url": cfg.server_url,
        "agent": cfg.agent,
        "agent_source": cfg.agent_source,
        "inbox": _inbox_status(cfg),
    }

    def human(o: dict) -> None:
        chunks = f" · 조각 {o['chunks']}개" if "chunks" in o else ""
        print(f"서버 {o['url']} · 정상={o['ok']}{chunks} · 키 {'있음' if o['configured'] else '없음'}")
        print(f"{_agent_label(cfg)}\n우편함 {o['inbox']}")

    _print(out, as_json, human)
    for error in errors:
        print(f"오류: {error}", file=sys.stderr)
    return 2 if errors else 0


def _set_server(server_url: str) -> int:
    """옛 설정(url·api_key만 있음)에 server_url을 더한다. 우편함이 답하지 않으면 저장하지 않는다."""
    try:
        cfg = load_config(server_url=server_url, tool=TOOL, saved=saved_fields())
    except ValueError as e:
        print(f"저장하지 않음: {e}", file=sys.stderr)
        return 1
    if not cfg.api_key:
        print("키가 없습니다: 먼저 folio-memory login --server " + server_url, file=sys.stderr)
        return 1
    status = _inbox_status(cfg)
    if status.startswith("닿지 않음"):
        print(f"우편함 확인 실패: {status}", file=sys.stderr)
        return 1
    path = update_config(server_url=cfg.server_url)
    print(f"저장함: {path} · server_url {cfg.server_url} · 우편함 {status}")
    if cfg.server_url and cfg.url != memory_url_of(cfg.server_url):
        print(f"참고: memory 주소는 {cfg.url} 그대로입니다. server를 거치게 하려면 folio-memory login --server {cfg.server_url}")
    return 0


def _inbox_status(cfg: Config) -> str:
    if not cfg.inbox_configured:
        return "설정 안 됨 (folio-memory set-server https://<도메인>)"
    try:
        book = InboxClient(cfg).agents()
    except FolioMemoryError as e:
        return f"닿지 않음: {e}" if e.status in (0, 404, 405) else f"쓸 수 없음: {e}"
    return f"정상 · 내 이름 {book.get('you')}"


def _inbox(box: InboxClient, a: argparse.Namespace) -> None:
    if a.inbox_cmd == "list":
        u = box.unread(a.limit)
        _print(
            {"messages": u.messages, "has_more": u.has_more},
            a.json,
            lambda o: (
                [print(f"{m['id']} · {m['from_agent']} · {m['created_at']}\n   {m['body'][:400]}") for m in o["messages"]]
                or print("(안 읽은 편지 없음)")
            ),
        )
    elif a.inbox_cmd == "agents":
        _print(
            box.agents(),
            a.json,
            lambda o: [
                print(f"{'* ' if x.get('is_you') else '  '}{x['name']} · {x.get('role') or '-'} · {x.get('reply_speed')}")
                for x in o.get("agents", [])
            ],
        )
    elif a.inbox_cmd == "send":
        _print(box.send(a.to, a.body), a.json, lambda o: print(f"보냄 · {o['id']}번 → {o['to_agent']}"))
    elif a.inbox_cmd == "read":
        n = box.mark_read(a.up_to)
        _print({"marked": n}, a.json, lambda o: print(f"{a.up_to}번까지 {o['marked']}통 읽음 표시"))
    elif a.inbox_cmd == "me":
        if a.role is None and a.receives is None:
            raise FolioMemoryError(400, "--role 이나 --receives 가운데 하나는 넣어 주세요")
        _print(box.introduce(a.role, a.receives), a.json)


if __name__ == "__main__":
    sys.exit(main())

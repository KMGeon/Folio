"""우편함 버전 동기화 경로: 원하는 판 (웹이 정하고 에이전트가 읽음), 에이전트의 판 보고, 웹 카드 (real DB)."""

import pytest
from tests.test_inbox_routes import box  # noqa: F401 - fixture

from folio_server.inbox.release import PLUGIN_VERSION


def _letters(sql) -> int:
    return sql.execute("select count(*) from app.inbox_messages").fetchone()[0]


async def test_release_post_then_get_and_no_letters(client, box, sql):  # noqa: F811
    empty = await client.get("/mcp/inbox/release", headers=box.h("tok-claude"))
    assert empty.status_code == 200
    assert empty.json() == {"plugin_version": None, "handoff_version": None, "released_at": None}
    before = (await client.get("/api/inbox/release", headers=box.web)).json()
    assert before["plugin_version"] is None and before["latest_plugin_version"] == PLUGIN_VERSION

    r = await client.post("/api/inbox/release", json={"handoff_version": 3}, headers=box.web)
    assert r.status_code == 200, r.text
    made = r.json()
    assert (made["plugin_version"], made["handoff_version"], made["released_by"]) == (PLUGIN_VERSION, 3, "owner")

    agent = (await client.get("/mcp/inbox/release", headers=box.h("tok-bot"))).json()
    assert agent == {"plugin_version": PLUGIN_VERSION, "handoff_version": 3, "released_at": made["released_at"]}
    web = (await client.get("/api/inbox/release", headers=box.web)).json()
    assert web == made
    # 웹은 편지를 쓰지 않는다: 버튼은 표만 바꾼다.
    assert _letters(sql) == 0
    # 다른 계정의 에이전트는 이 판을 보지 않는다.
    other = (await client.get("/mcp/inbox/release", headers=box.h("tok-other"))).json()
    assert other["plugin_version"] is None


async def test_release_post_needs_session(client, box):  # noqa: F811
    assert (await client.post("/api/inbox/release", json={"handoff_version": 1})).status_code == 401
    # 에이전트 토큰으로는 원하는 판을 바꿀 수 없다.
    assert (await client.post("/api/inbox/release", json={"handoff_version": 1}, headers=box.h("tok-claude"))).status_code == 401
    assert (await client.post("/api/inbox/release", json={"handoff_version": 0}, headers=box.web)).status_code == 422
    assert (await client.get("/mcp/inbox/release", headers=box.h("tok-noname"))).status_code == 403


async def _card(client, box, name: str) -> dict:  # noqa: F811
    agents = (await client.get("/api/inbox/agents", headers=box.web)).json()["agents"]
    return next(a for a in agents if a["name"] == name)


async def test_report_shows_on_agent_card(client, box):  # noqa: F811
    blank = await _card(client, box, "claude-code")
    assert (blank["version"], blank["check_ok"], blank["checked_at"]) == (None, None, None)

    r = await client.put(
        "/mcp/inbox/me",
        json={
            "version": "0.4.0",
            "check_ok": False,
            "check_detail": "업데이트 실패: key sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789",  # allow-public: 시험용 가짜 키
        },
        headers=box.h("tok-claude"),
    )
    assert r.status_code == 200, r.text
    card = await _card(client, box, "claude-code")
    assert (card["version"], card["check_ok"]) == ("0.4.0", False)
    assert card["checked_at"] is not None
    assert "sk-ant-api03" not in card["check_detail"] and card["check_detail"].startswith("업데이트 실패")

    await client.put(
        "/mcp/inbox/me", json={"handoff_version": 2, "check_ok": True, "check_detail": "신호 훅 정상"}, headers=box.h("tok-bot")
    )
    bot = await _card(client, box, "research-bot")
    assert (bot["version"], bot["handoff_version"], bot["check_ok"]) == (None, 2, True)


@pytest.mark.parametrize(
    "body",
    [{"version": "0.4.0; rm -rf ~"}, {"version": "latest"}, {"handoff_version": 0}, {"check_detail": "x" * 501}],
)
async def test_report_rejects_bad_version(client, box, body):  # noqa: F811
    assert (await client.put("/mcp/inbox/me", json=body, headers=box.h("tok-claude"))).status_code == 422


async def test_put_me_compat_role_only(client, box):  # noqa: F811
    """옛 플러그인(0.3.x)처럼 role·receives 만 보내도 그대로 되고, 보고 칸은 비어 있다."""
    r = await client.put("/mcp/inbox/me", json={"role": "집 서버 세션", "receives": "pull"}, headers=box.h("tok-claude"))
    assert r.status_code == 200
    got = r.json()
    assert (got["role"], got["receives"], got["version"], got["checked_at"]) == ("집 서버 세션", "pull", None, None)
    card = await _card(client, box, "claude-code")
    assert card["role"] == "집 서버 세션" and card["version"] is None
    # 아무 칸도 없으면 여전히 400.
    assert (await client.put("/mcp/inbox/me", json={}, headers=box.h("tok-claude"))).status_code == 400
    # 보고 뒤 role 만 다시 써도 보고는 그대로 남는다.
    await client.put("/mcp/inbox/me", json={"version": "0.4.0", "check_ok": True}, headers=box.h("tok-claude"))
    await client.put("/mcp/inbox/me", json={"role": "새 일"}, headers=box.h("tok-claude"))
    card = await _card(client, box, "claude-code")
    assert (card["role"], card["version"], card["check_ok"]) == ("새 일", "0.4.0", True)


async def test_report_detail_stays_within_limit_after_masking(client, box):  # noqa: F811
    """손으로 보고하는 에이전트: 가린 뒤에도 500자를 넘지 않는다 (DB 검사에 걸려 500이 나지 않게)."""
    detail = ("token=sk-ant-api03-" + "a" * 40 + " ") * 8
    detail = detail[:500]
    r = await client.put("/mcp/inbox/me", json={"check_ok": False, "check_detail": detail}, headers=box.h("tok-bot"))
    assert r.status_code == 200, r.text
    assert len(r.json()["check_detail"]) <= 500

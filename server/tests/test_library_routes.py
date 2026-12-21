import pytest

from folio_server.library import repo
from folio_server.shared.errors import StoreUnavailable

# The signed-in browser of the moment. The `lib` fixture fills it, and lib.become() switches it.
AUTH: dict[str, str] = {}

DOC_KEYS = {
    "id",
    "title",
    "kind",
    "summary",
    "tags",
    "files",
    "created_at",
    "updated_at",
}


class Lib:
    """Two accounts' browsers (alice, bob) and a look straight into app.library_docs."""

    def __init__(self, make, sql, monkeypatch):
        self.make, self.sql, self.monkeypatch = make, sql, monkeypatch
        self.ids = {"alice": make.account("alice", "member"), "bob": make.account("bob", "member")}
        self.cookies: dict[str, dict] = {}

    async def setup(self):
        for name, account in self.ids.items():
            self.cookies[name] = await self.make.login(account)
        self.become("alice")

    def become(self, name: str) -> None:
        AUTH.clear()
        AUTH.update(self.cookies[name])

    @property
    def docs(self) -> dict[str, dict]:
        cur = self.sql.execute("select * from app.library_docs")
        cols = [c.name for c in cur.description]
        out = {}
        for row in cur.fetchall():
            d = dict(zip(cols, row, strict=True))
            out[str(d["id"])] = d
        return out

    def go_down(self, down: bool = True) -> None:
        async def unavailable(*a, **k):
            raise StoreUnavailable("down")

        for name in ("list_docs", "count_docs", "get_doc", "create_doc", "update_doc", "delete_doc"):
            if down:
                self.monkeypatch.setattr(repo, name, unavailable)
            else:
                self.monkeypatch.undo()


@pytest.fixture
async def lib(make, sql, monkeypatch):
    lb = Lib(make, sql, monkeypatch)
    await lb.setup()
    yield lb
    AUTH.clear()


def doc(**over):
    body = {
        "title": "f-review",
        "kind": "skill",
        "summary": "머지 전 리뷰",
        "tags": ["리뷰", "git"],
        "files": [{"name": "SKILL.md", "body": "# f-review\n\n본문"}],
    }
    body.update(over)
    return body


async def create(client, **over):
    return await client.post("/api/library", json=doc(**over), headers=AUTH)


async def test_create_then_read_back(client, lib):
    r = await create(client, title="  f-review  ")
    assert r.status_code == 201
    made = r.json()
    assert made["title"] == "f-review"
    assert set(made) == DOC_KEYS
    got = await client.get(f"/api/library/{made['id']}", headers=AUTH)
    assert got.status_code == 200
    assert got.json()["files"] == [{"name": "SKILL.md", "body": "# f-review\n\n본문"}]
    listed = await client.get("/api/library", headers=AUTH)
    assert [d["id"] for d in listed.json()] == [made["id"]]
    assert listed.headers["cache-control"] == "no-store"


async def test_list_is_newest_change_first(client, lib):
    a = (await create(client, title="a")).json()
    b = (await create(client, title="b")).json()
    await client.put(f"/api/library/{a['id']}", json=doc(title="a2"), headers=AUTH)
    titles = [d["title"] for d in (await client.get("/api/library", headers=AUTH)).json()]
    assert titles == ["a2", "b"]
    assert b["id"]


async def test_other_accounts_cannot_see_change_or_delete(client, lib):
    made = (await create(client)).json()
    lib.become("bob")
    assert (await client.get("/api/library", headers=AUTH)).json() == []
    assert (await client.get(f"/api/library/{made['id']}", headers=AUTH)).status_code == 404
    assert (await client.put(f"/api/library/{made['id']}", json=doc(), headers=AUTH)).status_code == 404
    assert (await client.delete(f"/api/library/{made['id']}", headers=AUTH)).status_code == 404
    lib.become("alice")
    assert (await client.get(f"/api/library/{made['id']}", headers=AUTH)).status_code == 200


async def test_delete(client, lib):
    made = (await create(client)).json()
    assert (await client.delete(f"/api/library/{made['id']}", headers=AUTH)).status_code == 204
    assert (await client.get(f"/api/library/{made['id']}", headers=AUTH)).status_code == 404


async def test_bad_id_is_404_not_500(client, lib):
    assert (await client.get("/api/library/not-a-uuid", headers=AUTH)).status_code == 404
    assert (await client.delete("/api/library/x", headers=AUTH)).status_code == 404


async def test_tags_are_cleaned_and_deduplicated(client, lib):
    made = (await create(client, tags=["#Git", " git ", "리뷰", "#리뷰"])).json()
    assert made["tags"] == ["Git", "리뷰"]


@pytest.mark.parametrize(
    "over, words",
    [
        ({"title": "   "}, "제목"),
        ({"kind": "poem"}, "종류"),
        ({"files": []}, "문서"),
        ({"files": [{"name": "a.md", "body": "x"}, {"name": "a.md", "body": "y"}]}, "겹칩니다"),
        ({"files": [{"name": "a.md", "body": "가" * 200_000}]}, "512KB"),
        ({"tags": ["t"] * 13}, "태그"),
        ({"kind": "book"}, "종류"),
        ({"kind": "principle"}, "종류"),
    ],
)
async def test_invalid_input_gets_one_korean_sentence(client, lib, over, words):
    r = await create(client, **over)
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str)
    assert words in r.json()["detail"]
    assert lib.docs == {}


@pytest.mark.parametrize(
    "secret",
    [
        "folio_" + "a" * 43,
        "sk-ant-api03-" + "x" * 40,
        "ghp_" + "A" * 36,
        "AKIA" + "ABCDEFGHIJKLMNOP",
        "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
        "sb_secret_" + "k" * 30,
    ],
)
async def test_secrets_are_refused_with_file_and_line(client, lib, secret):
    files = [{"name": "SKILL.md", "body": "ok"}, {"name": "env.md", "body": f"첫 줄\nKEY={secret}"}]
    r = await create(client, files=files)
    assert r.status_code == 422
    assert "env.md 2번째 줄" in r.json()["detail"]
    assert secret not in r.text
    assert lib.docs == {}


async def test_prose_about_tokens_is_fine(client, lib):
    body = "토큰은 `folio_...` 형태다. sk- 로 시작하는 키는 붙여넣지 말 것. Bearer <token>"
    r = await create(client, files=[{"name": "본문", "body": body}])
    assert r.status_code == 201


async def test_secret_on_update_is_refused_and_doc_unchanged(client, lib):
    made = (await create(client)).json()
    r = await client.put(
        f"/api/library/{made['id']}",
        json=doc(files=[{"name": "SKILL.md", "body": "ghp_" + "Z" * 36}]),
        headers=AUTH,
    )
    assert r.status_code == 422
    assert lib.docs[made["id"]]["files"][0]["body"] == "# f-review\n\n본문"


async def test_store_down_is_503(client, lib):
    lib.go_down()
    assert (await client.get("/api/library", headers=AUTH)).status_code == 503
    assert (await create(client)).status_code == 503


async def test_token_principals_are_refused(client, lib):
    token = lib.make.token(lib.ids["alice"])
    assert (await client.get("/api/library", headers={"Authorization": f"Bearer {token}"})).status_code == 401


async def test_old_book_fields_are_ignored(client, lib):
    """A client from before 배움 was removed may still send them: they are dropped, not stored."""
    r = await create(client, author="누군가", reading_status="done", source_note="3장")
    assert r.status_code == 201
    assert "author" not in r.json()
    assert "author" not in lib.docs[r.json()["id"]]


# --- counts ----------------------------------------------------------------------

EMPTY_COUNTS = {"skill": 0, "guide": 0, "note": 0}


async def test_counts_name_every_kind_even_when_empty(client, lib):
    r = await client.get("/api/library/counts", headers=AUTH)
    assert r.status_code == 200  # "counts" is not read as a doc id (that would be 404)
    assert r.json() == EMPTY_COUNTS
    assert list(r.json()) == ["skill", "guide", "note"]
    assert r.headers["cache-control"] == "no-store"


async def test_counts_are_per_kind_and_only_my_docs(client, lib):
    await create(client, title="a")
    await create(client, title="b")
    lib.become("bob")
    await create(client, kind="note")
    assert (await client.get("/api/library/counts", headers=AUTH)).json() == {**EMPTY_COUNTS, "note": 1}
    lib.become("alice")
    assert (await client.get("/api/library/counts", headers=AUTH)).json() == {
        **EMPTY_COUNTS,
        "skill": 2,
    }


async def test_counts_store_down_is_503_and_tokens_are_refused(client, lib):
    lib.go_down()
    assert (await client.get("/api/library/counts", headers=AUTH)).status_code == 503
    lib.go_down(False)
    token = lib.make.token(lib.ids["alice"])
    assert (await client.get("/api/library/counts", headers={"X-API-Key": token})).status_code == 401

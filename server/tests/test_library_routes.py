import pytest

from folio_server.library import repo
from folio_server.shared.errors import StoreConflict, StoreUnavailable

# The signed-in browser of the moment. The `lib` fixture fills it, and lib.become() switches it.
AUTH: dict[str, str] = {}

DOC_KEYS = {
    "id",
    "title",
    "kind",
    "summary",
    "tags",
    "files",
    "author",
    "reading_status",
    "finished_on",
    "source_id",
    "source_note",
    "created_at",
    "updated_at",
}
# What a doc that is neither a book nor a principle carries in the book and source fields.
PLAIN = {"author": "", "reading_status": None, "finished_on": None, "source_id": None, "source_note": ""}
NO_SUCH_DOC = "00000000-0000-4000-8000-0000000000ff"
BAD_SOURCE = "출처로 고른 책을 찾을 수 없습니다"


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
            d["source_id"] = str(d["source_id"]) if d["source_id"] else None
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


def book(**over):
    return doc(
        **{
            "title": "클린 코드",
            "kind": "book",
            "summary": "읽기 좋은 코드를 쓰는 법",
            "tags": ["코드"],
            "files": [{"name": "본문", "body": "## 기억할 문장"}],
            **over,
        }
    )


def principle(**over):
    return doc(
        **{
            "title": "함수는 한 가지 일만 한다",
            "kind": "principle",
            "summary": "",
            "tags": ["코드"],
            "files": [{"name": "본문", "body": "## 왜"}],
            **over,
        }
    )


def extra(made: dict) -> dict:
    """The book and source fields of a response."""
    return {k: made[k] for k in PLAIN}


async def create(client, **over):
    return await client.post("/api/library", json=doc(**over), headers=AUTH)


async def post(client, body: dict):
    return await client.post("/api/library", json=body, headers=AUTH)


async def put(client, doc_id: str, body: dict):
    return await client.put(f"/api/library/{doc_id}", json=body, headers=AUTH)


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
        ({"kind": "book", "author": "가" * 121}, "지은이"),
        ({"kind": "book", "author": 7}, "지은이"),
        ({"kind": "book", "reading_status": "soon"}, "읽기 상태"),
        ({"kind": "book", "reading_status": "done", "finished_on": "어제"}, "다 읽은 날"),
        ({"kind": "book", "reading_status": "done", "finished_on": "2026-02-30"}, "다 읽은 날"),
        ({"kind": "book", "reading_status": "done", "finished_on": "2026-11-20T09:00:00"}, "다 읽은 날"),
        ({"kind": "book", "reading_status": "done", "finished_on": 20261120}, "다 읽은 날"),
        ({"kind": "principle", "source_note": "가" * 201}, "출처 메모"),
        ({"kind": "principle", "source_id": "nope"}, "출처 값"),
        ({"kind": "principle", "source_id": 7}, "출처 값"),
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


# --- 책과 원칙: the book and source fields -------------------------------------


async def test_plain_docs_carry_empty_book_and_source_fields(client, lib):
    made = (await create(client)).json()
    assert extra(made) == PLAIN
    listed = (await client.get("/api/library", headers=AUTH)).json()
    assert extra(listed[0]) == PLAIN


async def test_a_book_starts_as_to_read_and_keeps_its_author(client, lib):
    r = await post(client, book(author="  로버트 C. 마틴  "))
    assert r.status_code == 201
    made = r.json()
    assert made["kind"] == "book"
    assert set(made) == DOC_KEYS
    assert extra(made) == {**PLAIN, "author": "로버트 C. 마틴", "reading_status": "todo"}
    got = (await client.get(f"/api/library/{made['id']}", headers=AUTH)).json()
    assert extra(got) == extra(made)


@pytest.mark.parametrize(
    "sent, status, finished_on",
    [
        ({"reading_status": "done", "finished_on": "2026-11-20"}, "done", "2026-11-20"),
        ({"reading_status": "done"}, "done", None),
        ({"reading_status": "done", "finished_on": ""}, "done", None),
        ({"reading_status": "reading", "finished_on": "2026-11-20"}, "reading", None),
        ({"reading_status": "todo", "finished_on": "2026-11-20"}, "todo", None),
        ({"reading_status": None, "finished_on": "2026-11-20"}, "todo", None),
        ({"finished_on": "2026-11-20"}, "todo", None),
    ],
)
async def test_finished_on_is_kept_only_for_a_finished_book(client, lib, sent, status, finished_on):
    r = await post(client, book(**sent))
    assert r.status_code == 201
    assert r.json()["reading_status"] == status
    assert r.json()["finished_on"] == finished_on


async def test_an_empty_box_means_nothing_was_chosen(client, lib):
    """A form sends "" for an untouched selector or date box; that is the same as null."""
    b = await post(client, book(reading_status="", finished_on="  "))
    assert b.status_code == 201
    assert extra(b.json()) == {**PLAIN, "reading_status": "todo"}
    p = await post(client, principle(source_id="", source_note=""))
    assert p.status_code == 201
    assert extra(p.json()) == PLAIN


STRAY = {
    "author": "누군가",
    "reading_status": "done",
    "finished_on": "2026-11-20",
    "source_id": NO_SUCH_DOC,  # never looked up: only a principle has a source
    "source_note": "3장",
}


@pytest.mark.parametrize(
    "kind, kept",
    [
        ("skill", {}),
        ("guide", {}),
        ("note", {}),
        ("book", {"author": "누군가", "reading_status": "done", "finished_on": "2026-11-20"}),
    ],
)
async def test_fields_of_another_kind_are_reset_not_refused(client, lib, kind, kept):
    r = await create(client, kind=kind, **STRAY)
    assert r.status_code == 201
    assert extra(r.json()) == {**PLAIN, **kept}


async def test_fields_of_another_kind_are_not_even_validated(client, lib):
    garbage = {"author": 7, "reading_status": "soon", "finished_on": "어제", "source_id": "nope", "source_note": 7}
    r = await create(client, kind="note", **garbage)
    assert r.status_code == 201
    assert extra(r.json()) == PLAIN


async def test_a_principle_drops_book_fields(client, lib):
    r = await post(
        client,
        principle(author="누군가", reading_status="done", finished_on="2026-11-20", source_note="  팀 회고  "),
    )
    assert r.status_code == 201
    assert extra(r.json()) == {**PLAIN, "source_note": "팀 회고"}


async def test_changing_the_kind_on_edit_cleans_up(client, lib):
    made = (await post(client, book(author="마틴", reading_status="done", finished_on="2026-11-20"))).json()
    assert extra(made) == {**PLAIN, "author": "마틴", "reading_status": "done", "finished_on": "2026-11-20"}
    r = await put(client, made["id"], doc(author="마틴", reading_status="done", finished_on="2026-11-20"))
    assert r.status_code == 200
    assert r.json()["kind"] == "skill"
    assert extra(r.json()) == PLAIN
    assert {k: lib.docs[made["id"]][k] for k in PLAIN} == PLAIN


async def test_a_principle_can_name_one_of_my_books_as_its_source(client, lib):
    b = (await post(client, book())).json()
    r = await post(client, principle(source_id=b["id"], source_note="  3장 함수  "))
    assert r.status_code == 201
    made = r.json()
    assert extra(made) == {**PLAIN, "source_id": b["id"], "source_note": "3장 함수"}
    # Saving it again as it is (what the editor does) keeps the source.
    again = await put(client, made["id"], principle(source_id=b["id"], source_note="3장 함수"))
    assert again.status_code == 200
    assert extra(again.json()) == extra(made)
    # And the source can be taken off.
    off = await put(client, made["id"], principle(source_id=None))
    assert extra(off.json()) == PLAIN


async def test_the_source_must_be_a_book(client, lib):
    skill = (await create(client)).json()
    other = (await post(client, principle())).json()
    for source in (NO_SUCH_DOC, skill["id"], other["id"]):
        r = await post(client, principle(source_id=source))
        assert r.status_code == 422
        assert r.json()["detail"] == BAD_SOURCE
    assert set(lib.docs) == {skill["id"], other["id"]}


async def test_another_accounts_book_cannot_be_a_source(client, lib):
    lib.become("bob")
    theirs = (await post(client, book())).json()
    lib.become("alice")
    r = await post(client, principle(source_id=theirs["id"]))
    assert r.status_code == 422
    assert r.json()["detail"] == BAD_SOURCE
    assert set(lib.docs) == {theirs["id"]}


async def test_the_source_is_checked_on_edit_and_a_refused_edit_changes_nothing(client, lib):
    b = (await post(client, book())).json()
    p = (await post(client, principle(source_id=b["id"]))).json()
    r = await put(client, p["id"], principle(title="바뀐 제목", source_id=NO_SUCH_DOC))
    assert r.status_code == 422
    assert r.json()["detail"] == BAD_SOURCE
    assert lib.docs[p["id"]]["source_id"] == b["id"]
    assert lib.docs[p["id"]]["title"] == "함수는 한 가지 일만 한다"


async def test_a_doc_cannot_be_its_own_source(client, lib):
    b = (await post(client, book())).json()
    # The doc is a book right now, so only its own id gives it away.
    r = await put(client, b["id"], principle(source_id=b["id"]))
    assert r.status_code == 422
    assert r.json()["detail"] == BAD_SOURCE
    assert lib.docs[b["id"]]["kind"] == "book"


async def test_a_source_that_vanished_while_saving_is_refused_not_a_crash(client, lib, monkeypatch):
    b = (await post(client, book())).json()

    async def refused_by_the_foreign_key(s, account_id, fields):
        raise StoreConflict("library_docs")

    monkeypatch.setattr(repo, "create_doc", refused_by_the_foreign_key)
    r = await post(client, principle(source_id=b["id"]))
    assert r.status_code == 422
    assert r.json()["detail"] == BAD_SOURCE


async def test_a_secret_in_the_source_note_is_refused(client, lib):
    secret = "ghp_" + "A" * 36
    r = await post(client, principle(source_note=f"메모 {secret}"))
    assert r.status_code == 422
    assert "출처 메모 1번째 줄" in r.json()["detail"]
    assert secret not in r.text
    assert lib.docs == {}


async def test_deleting_a_book_keeps_its_principles_without_a_source(client, lib):
    b = (await post(client, book())).json()
    kept = (await post(client, book(title="다른 책"))).json()
    p = (await post(client, principle(source_id=b["id"], source_note="3장"))).json()
    q = (await post(client, principle(title="다른 원칙", source_id=kept["id"]))).json()
    assert (await client.delete(f"/api/library/{b['id']}", headers=AUTH)).status_code == 204
    left = (await client.get(f"/api/library/{p['id']}", headers=AUTH)).json()
    assert left["source_id"] is None
    assert left["source_note"] == "3장"
    untouched = (await client.get(f"/api/library/{q['id']}", headers=AUTH)).json()
    assert untouched["source_id"] == kept["id"]


async def test_store_down_while_looking_up_the_source_is_503(client, lib):
    b = (await post(client, book())).json()
    lib.go_down()
    assert (await post(client, principle(source_id=b["id"]))).status_code == 503


# --- counts ----------------------------------------------------------------------

EMPTY_COUNTS = {"skill": 0, "guide": 0, "note": 0, "book": 0, "principle": 0}


async def test_counts_name_every_kind_even_when_empty(client, lib):
    r = await client.get("/api/library/counts", headers=AUTH)
    assert r.status_code == 200  # "counts" is not read as a doc id (that would be 404)
    assert r.json() == EMPTY_COUNTS
    assert list(r.json()) == ["skill", "guide", "note", "book", "principle"]
    assert r.headers["cache-control"] == "no-store"


async def test_counts_are_per_kind_and_only_my_docs(client, lib):
    await create(client, title="a")
    await create(client, title="b")
    b = (await post(client, book())).json()
    await post(client, principle(source_id=b["id"]))
    lib.become("bob")
    await create(client, kind="note")
    assert (await client.get("/api/library/counts", headers=AUTH)).json() == {**EMPTY_COUNTS, "note": 1}
    lib.become("alice")
    assert (await client.get("/api/library/counts", headers=AUTH)).json() == {
        **EMPTY_COUNTS,
        "skill": 2,
        "book": 1,
        "principle": 1,
    }


async def test_counts_store_down_is_503_and_tokens_are_refused(client, lib):
    lib.go_down()
    assert (await client.get("/api/library/counts", headers=AUTH)).status_code == 503
    lib.go_down(False)
    token = lib.make.token(lib.ids["alice"])
    assert (await client.get("/api/library/counts", headers={"X-API-Key": token})).status_code == 401

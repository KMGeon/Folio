from folio_memory_server.ingest import chunks as store
from folio_memory_server.providers.fake import FakeEmbedder
from folio_memory_server.shared import profile

PAT = ("acme-*", "globex*")


def test_profile_rules():
    assert profile.resolve("work", "personal", None, PAT) == "work"  # 잠금 우선
    assert profile.resolve(None, "hermes-botsmith", None, PAT) == "hermes-botsmith"
    assert profile.resolve(None, None, "acme-admin-back", PAT) == "work"
    assert profile.resolve(None, None, "github.com/x/globex-poc.git", PAT) == "work"
    assert profile.resolve(None, None, "folio-ai", PAT) == "personal"
    assert profile.resolve(None, None, None, PAT) == "personal"
    for bad in ("Work", "-x", "a" * 41, "한글", "a b"):
        try:
            profile.resolve(None, bad, None, PAT)
            raise AssertionError(bad)
        except profile.ProfileError:
            pass


def test_chunking():
    assert store.chunk_text("") == []
    assert store.chunk_text("짧은 글") == ["짧은 글"]
    long = "\n".join(f"- 문장 {i} " + "가" * 100 for i in range(40))
    parts = store.chunk_text(long)
    assert len(parts) > 1 and all(len(p) <= store.CHUNK_CHARS for p in parts)
    assert "".join(p.replace("\n", "") for p in parts) == long.replace("\n", "")
    huge = "x" * 5000
    assert all(len(p) <= store.CHUNK_CHARS for p in store.chunk_text(huge))


def test_fake_embedder_is_deterministic_and_similar():
    e = FakeEmbedder()
    (a, b, c), _ = e.embed(["oracle 서버 배포 방법", "oracle 서버 배포 절차", "고양이 사료 추천"], "document")

    def dot(x, y):
        return sum(i * j for i, j in zip(x, y, strict=False))

    assert len(a) == 1024
    assert dot(a, b) > dot(a, c)
    assert e.embed(["oracle 서버 배포 방법"], "query")[0][0] == a

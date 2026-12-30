"""REST 클라이언트 (urllib). 서버 주소 규격은 server/src/folio_memory_server/api/routes 와 같다."""

from __future__ import annotations

import hashlib
import urllib.parse
from dataclasses import dataclass, field
from typing import Any

from .config import Config, load_config
from .redaction import redact
from .transport import FolioMemoryError, call_json

__all__ = ["FolioMemoryError", "Hit", "MemoryClient"]


@dataclass(frozen=True)
class Hit:
    id: str
    text: str
    score: float
    source_type: str
    page: str | None
    title: str | None
    date: str | None
    age_days: int | None
    repo: str | None
    profile: str | None
    kept: bool
    # 페이지에 들어간 노트 가운데 질문에 맞은 것 [{"id", "text", "date"}]: 페이지 글에서 빠진 숫자·날짜가 여기에 있다.
    # 옛 서버는 주지 않는다. 목록은 해시가 안 되므로 해시에서 뺀다 (Hit를 집합이나 딕셔너리 키로 쓰던 코드가 그대로 돈다).
    evidence: list[dict] = field(default_factory=list, hash=False)
    # score가 무엇으로 만든 값인지: "rerank"(재정렬 모델의 관련도), "rank"(순위로 만든 값. 관련도가 아니다), "similarity"(뜻이 가까운 정도).
    # 옛 서버는 주지 않는다 (None).
    score_kind: str | None = None

    @classmethod
    def from_json(cls, d: dict) -> Hit:
        return cls(
            d["id"],
            d["text"],
            d["score"],
            d["source_type"],
            d.get("page"),
            d.get("title"),
            d.get("date"),
            d.get("age_days"),
            d.get("repo"),
            d.get("profile"),
            bool(d.get("kept")),
            d.get("evidence") or [],
            d.get("score_kind"),
        )

    @property
    def source(self) -> str:
        return self.page or ("기록" if not self.kept else "일회성 기록")

    def evidence_lines(self, indent: str = "") -> list[str]:
        """기억 글 아래에 붙이는 근거 노트 줄. 훅·막힘 풀기·명령줄이 같은 모양으로 쓴다.

        기본은 들여 쓰지 않는다: 페이지 글은 여러 줄이라, 들여 쓰면 그 글의 마지막 글머리에 딸린 설명처럼 읽힌다.
        """
        lines = []
        for e in self.evidence:
            when = f" ({e['date'][:10]})" if e.get("date") else ""
            lines.append(f"{indent}근거 노트{when}: {' '.join(e['text'].split())}")
        return lines


class MemoryClient:
    def __init__(
        self,
        url: str | None = None,
        api_key: str | None = None,
        profile: str | None = None,
        timeout: float | None = None,
        config: Config | None = None,
        agent: str | None = None,
        tool: str | None = None,
    ):
        """agent: 요청에 밝힐 에이전트 이름. tool: 그 에이전트가 도는 프로그램 (기록용). config를 주면 나머지는 보지 않는다."""
        self.config = config or load_config(url, api_key, profile, timeout, agent=agent, tool=tool)

    # ── 낮은 층 ──
    def request(self, method: str, path: str, body: dict | None = None, query: dict | None = None, timeout: float | None = None) -> Any:
        return call_json(
            self.config.url,
            method,
            path,
            config=self.config,
            timeout=timeout or self.config.timeout,
            body=body,
            query=query,
        )

    def _scope(self, profile, repo, agent=None) -> dict:
        return {"profile": profile or self.config.profile, "repo": repo, "agent": agent}

    # ── 상태 ──
    def health(self) -> dict:
        return self.request("GET", "/health")

    # ── 1계층 ──
    def brief(self, agent: str | None = None) -> dict:
        """공용 + 이 에이전트 칸: {"shared", "agent", "agent_body"}."""
        return self.request("GET", "/api/memory/brief", query={"agent": agent} if agent else None)

    def briefs(self) -> dict:
        """관리자: 모든 칸 {"limit", "scopes": [{scope, body, version, approved_at}]}."""
        return self.request("GET", "/api/memory/briefs")

    def set_brief(self, scope: str, body: str, base_version: int | None = None) -> dict:
        """칸 하나('shared' 또는 에이전트 이름)를 고친다. 에이전트 토큰은 자기 칸만.

        base_version: 읽은 판. 그사이 바뀌었으면 쓰지 않고 {"status": "stale"}을 돌려준다."""
        sent = {"scope": scope, "body": body, "base_version": base_version}
        return self.request("PUT", "/api/memory/brief", {k: v for k, v in sent.items() if v is not None})

    # ── 검색 ──
    def recall(
        self,
        query: str,
        top_k: int = 5,
        *,
        profile: str | None = None,
        repo: str | None = None,
        agent: str | None = None,
        type: str | None = None,
        include_evidence: bool = False,
        min_score: float = 0.0,
        session_id: str | None = None,
        timeout: float | None = None,
    ) -> list[Hit]:
        body = {
            "query": redact(query),  # 검색어도 기기를 떠나기 전에 가린다 (서버는 이것을 임베딩 회사에 보낸다)
            "top_k": top_k,
            "type": type,
            "include_evidence": include_evidence,
            "min_score": min_score,
            "session_id": session_id,
            **self._scope(profile, repo, agent),
        }
        res = self.request("POST", "/api/memory/recall", {k: v for k, v in body.items() if v is not None}, timeout=timeout)
        return [Hit.from_json(r) for r in res["results"]]

    search = recall

    # ── 쓰기 ──
    def remember(
        self,
        text: str,
        *,
        idempotency_key: str | None = None,
        kind: str = "event",
        profile: str | None = None,
        repo: str | None = None,
        agent: str | None = None,
        session_id: str | None = None,
        occurred_at: str | None = None,
        origin: str | None = None,
    ) -> dict:
        """기억 하나를 남긴다. origin: "user"(사용자가 직접 말함) · "inferred"(AI가 정리하거나 짐작함). 모르면 비운다.

        옛 서버는 origin을 무시한다."""
        same = f"{repo}|{text}" + (f"|{origin}" if origin else "")  # 짐작으로 남긴 글도 직접 말하면 새로 저장한다
        key = idempotency_key or "sdk:" + hashlib.sha256(same.encode()).hexdigest()[:40]
        body = {
            "body": text,
            "idempotency_key": key,
            "kind": kind,
            "origin": origin,
            "session_id": session_id,
            "occurred_at": occurred_at,
            **self._scope(profile, repo, agent),
        }
        return self.request("POST", "/api/memory/episodes", {k: v for k, v in body.items() if v is not None})

    add = remember

    def upload_lines(
        self,
        session_id: str,
        lines: list[dict],
        *,
        profile: str | None = None,
        repo: str | None = None,
        agent: str | None = None,
        batch: int = 500,
        flush: bool = False,
    ) -> dict:
        """세션 원문 줄 [{uuid, role, text, ts?}]. 같은 uuid는 서버가 한 번만 저장한다.

        flush: 세션이 끝났으니 기다리지 말고 노트를 뽑으라고 알린다 (올릴 줄이 없어도 보낸다). 모르는 옛 서버는 무시한다."""
        total = {"inserted": 0, "duplicates": 0}
        for i in range(0, max(len(lines), int(flush)), batch):
            body = {"lines": lines[i : i + batch], **self._scope(profile, repo, agent)}
            if flush and i + batch >= len(lines):
                body["flush"] = True
            r = self.request(
                "POST", f"/api/sessions/{urllib.parse.quote(session_id, safe='')}/lines", {k: v for k, v in body.items() if v is not None}
            )
            total["inserted"] += r["inserted"]
            total["duplicates"] += r["duplicates"]
            total["profile"] = r["profile"]
        return total

    # ── 2계층 ──
    def pages(
        self, *, profile: str | None = None, repo: str | None = None, type: str | None = None, status: str | None = None
    ) -> list[dict]:
        return self.request("GET", "/api/memory/pages", query={"type": type, "status": status, **self._scope(profile, repo)})["pages"]

    def page(self, type: str, slug: str, *, profile: str | None = None) -> dict:
        return self.request("GET", f"/api/memory/pages/{type}/{slug}", query={"profile": profile or self.config.profile})

    def history(self, page_id: int, version: int | None = None) -> dict:
        return self.request("GET", f"/api/memory/pages/{page_id}/history", query={"version": version})

    # ── 관리 ──
    def cards(self, status: str = "pending") -> list[dict]:
        return self.request("GET", "/api/memory/cards", query={"status": status})["cards"]

    def decide_card(self, card_id: str, approve: bool) -> dict:
        return self.request("POST", f"/api/memory/cards/{card_id}/{'approve' if approve else 'reject'}")

    def redact(self, episode_id: int, phrases: list[str], reason: str) -> dict:
        return self.request("POST", f"/api/memory/episodes/{episode_id}/redact", {"phrases": phrases, "reason": reason})

    def usage(self, days: int = 30) -> dict:
        return self.request("GET", "/api/memory/usage", query={"days": days})

    # ── MCP ──
    def mcp(self, message: dict) -> dict | None:
        return self.request("POST", "/mcp", message)

"""Anthropic 구조화 출력(json_schema)으로 추출·드림."""

from __future__ import annotations

import time

import anthropic

from ..base import OutputTruncated, Usage
from .prompts import DREAM_SYSTEM, EXTRACT_SYSTEM, STANDUP_SYSTEM
from .schemas import DreamOutput, Extraction, StandupOutput, standup_prompt


class AnthropicLLM:
    def __init__(self, api_key: str, extract_model: str, dream_model: str):
        self.client = anthropic.Anthropic(api_key=api_key, max_retries=3, timeout=300)
        self.extract_model = extract_model
        self.dream_model = dream_model

    def _parse(self, model, system, user, schema, purpose, max_tokens):
        started = time.perf_counter()
        # messages.parse는 잘린 답을 stop_reason을 보기 전에 형식 오류로 던진다 → 직접 부르고 끝난 까닭부터 본다
        resp = self.client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)}},
        )
        usage = Usage(
            "anthropic",
            model,
            purpose,
            resp.usage.input_tokens,
            resp.usage.output_tokens,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        if resp.stop_reason == "max_tokens":
            raise OutputTruncated(purpose, usage)
        answer = "".join(b.text for b in resp.content if b.type == "text")
        if resp.stop_reason == "refusal" or not answer:
            raise RuntimeError(f"{purpose}: stop_reason={resp.stop_reason}")
        return schema.model_validate_json(answer), usage

    def extract(self, lines: list[dict], repo: str | None, today: str):
        body = "\n".join(f"[{ln['line_uuid']}] {ln['role']}: {ln['text'][:4000]}" for ln in lines)
        user = f"오늘: {today}\n저장소: {repo or '(없음)'}\n\n세션 기록:\n{body}"
        return self._parse(self.extract_model, EXTRACT_SYSTEM, user, Extraction, "extract", 8000)

    def dream(self, profile: str, episodes: list[dict], pages: list[dict], today: str, briefs: dict[str, str] | None = None):
        ep = "\n".join(
            f"- id={e['id']} ({(e['occurred_at'] or e['received_at']).date()}, {e['kind']}, "
            f"repo={e['repo'] or '-'}, agent={e.get('agent') or '-'}): {e['body']}"
            for e in episodes
        )
        pg = (
            "\n\n".join(
                f"### {p['type']}/{p['slug']} v{p['version']} — {p['title']}\n요약: {p['summary']}"
                + (f"\n{p['current']}" if p.get("full") else "")
                + (f"\n근거 노트 id: {', '.join(map(str, p['evidence']))}" if p.get("evidence") else "")
                for p in pages
            )
            or "(페이지 없음)"
        )
        if briefs is None:
            br = "(이 프로필 드림은 브리프를 고칠 수 없다)"
        else:
            br = "\n\n".join(f"### {k}\n{(v or '').strip() or '(비어 있음)'}" for k, v in briefs.items())
        user = f"오늘: {today}\nprofile: {profile}\n\n## 지금 브리프 (1계층)\n{br}\n\n## 지금 페이지\n{pg}\n\n## 새 노트\n{ep}"
        return self._parse(self.dream_model, DREAM_SYSTEM, user, DreamOutput, "dream", 32000)

    def standup(self, day: str, yesterday: list[dict], today: list[dict], previous: dict | None):
        return self._parse(
            self.extract_model, STANDUP_SYSTEM, standup_prompt(day, yesterday, today, previous), StandupOutput, "standup", 4000
        )

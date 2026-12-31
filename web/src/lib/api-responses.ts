/**
 * What each address answers, by endpoint id. Taken from a real server running the test
 * models, then shortened: long lists keep one item, and names and scores are tidied.
 */
export const API_RESPONSES: Record<string, string> = {
  "health": `{
  "ok": true,
  "chunks": 128,
  "fake_models": false,
  "llm": true,
  "embed": true
}`,
  "episode-add": `{
  "id": 1,
  "created": true,
  "profile": "personal"
}`,
  "session-lines": `{
  "inserted": 1,
  "duplicates": 0,
  "profile": "personal"
}`,
  "recall": `{
  "results": [
    {
      "id": "page:1",
      "source_type": "page",
      "source_id": 1,
      "text": "[playbook/shop-deploy] shop 배포 방법\\n배포 전에 마이그레이션을 먼저 올린다\\n\\n- 배포는 금요일에 하지 않는다 (2026-12-24 기준)\\n- 배포 전에 마이그레이션을 먼저 올린다 (2026-12-24 기준)",
      "page": "playbook/shop-deploy",
      "title": "shop 배포 방법",
      "episode_kind": null,
      "kept": false,
      "profile": "personal",
      "repo": "shop",
      "agent": null,
      "date": "2026-12-24T13:55:00+00:00",
      "age_days": 0,
      "score": 0.91,
      "score_kind": "rerank",
      "similarity": 0.58,
      "keyword_hits": 2,
      "keyword_terms": 3,
      "evidence": [
        {
          "id": "episode:2",
          "text": "배포는 금요일에 하지 않는다. 12월 11일 금요일 배포 뒤 주말 내내 장애가 났다",
          "date": "2026-12-24T13:50:00+00:00"
        }
      ]
    }
  ],
  "reranked": true,
  "trace": null,
  "timing_ms": {
    "embed": 120.4,
    "db": 18.2,
    "total": 310.5
  },
  "profile": "personal"
}`,
  "related": `{
  "results": [
    {
      "id": "page:2",
      "source_type": "page",
      "source_id": 2,
      "text": "[work/shop-payment] shop 결제\\n결제 타임아웃은 30초다. 카드사 응답이 늦어 10초에서 늘렸다\\n\\n- 결제 타임아웃은 30초다. 카드사 응답이 늦어 10초에서 늘렸다 (2026-12-24 기준)",
      "page": "work/shop-payment",
      "title": "shop 결제",
      "episode_kind": null,
      "kept": false,
      "profile": "personal",
      "repo": "shop",
      "agent": null,
      "date": "2026-12-24T13:55:00+00:00",
      "age_days": 0,
      "score": 0.62,
      "score_kind": "similarity",
      "similarity": 0.62,
      "keyword_hits": 0,
      "keyword_terms": 0,
      "evidence": []
    }
  ],
  "source": "page:1",
  "profile": "personal"
}`,
  "brief": `{
  "shared": "- 한국어로 답한다",
  "agent": "laptop",
  "agent_body": "- 이 컴퓨터에서는 pnpm을 쓴다",
  "agent_version": 1
}`,
  "briefs": `{
  "limit": 6000,
  "scopes": [
    {
      "scope": "shared",
      "body": "- 한국어로 답한다",
      "version": 1,
      "approved_at": "2026-12-24T13:56:00+00:00",
      "edited_by": "person",
      "limit": 3000
    },
    {
      "scope": "laptop",
      "body": "- 이 컴퓨터에서는 pnpm을 쓴다",
      "version": 1,
      "approved_at": "2026-12-24T13:56:00+00:00",
      "edited_by": "laptop",
      "limit": 6000
    }
  ]
}`,
  "pages": `{
  "profile": "personal",
  "pages": [
    {
      "id": 1,
      "profile": "personal",
      "type": "playbook",
      "slug": "shop-deploy",
      "repo": "shop",
      "title": "shop 배포 방법",
      "summary": "배포 전에 마이그레이션을 먼저 올린다",
      "status": "active",
      "version": 2,
      "pinned": false,
      "updated_at": "2026-12-24T13:55:00+00:00"
    }
  ]
}`,
  "page": `{
  "page": {
    "id": 1,
    "account": "owner",
    "profile": "personal",
    "type": "playbook",
    "slug": "shop-deploy",
    "repo": "shop",
    "title": "shop 배포 방법",
    "summary": "배포 전에 마이그레이션을 먼저 올린다",
    "current": "- 배포는 금요일에 하지 않는다 (2026-12-24 기준)\\n- 배포 전에 마이그레이션을 먼저 올린다 (2026-12-24 기준)",
    "status": "active",
    "merged_into": null,
    "version": 2,
    "pinned": false,
    "created_at": "2026-12-24T13:55:00+00:00",
    "updated_at": "2026-12-24T13:55:00+00:00"
  },
  "history": [
    {
      "version": 2,
      "change": "추가: 배포 전에 마이그레이션을 먼저 올린다",
      "created_at": "2026-12-24T13:55:00+00:00"
    }
  ],
  "evidence": [
    {
      "id": 2,
      "kind": "event",
      "body": "배포 전에 마이그레이션을 먼저 올린다",
      "at": "2026-12-24T13:55:00+00:00"
    }
  ]
}`,
  "page-history": `{
  "page": {
    "id": 1,
    "type": "playbook",
    "slug": "shop-deploy",
    "title": "shop 배포 방법",
    "version": 2
  },
  "history": [
    {
      "version": 2,
      "change": "추가: 배포 전에 마이그레이션을 먼저 올린다",
      "previous_current": "- 배포는 금요일에 하지 않는다 (2026-12-24 기준)",
      "fact_changed_at": null,
      "run_id": "97ded418-3cd2-47c6-a1c3-768525709573",
      "card_id": null,
      "created_at": "2026-12-24T13:55:00+00:00"
    }
  ]
}`,
  "episodes": `{
  "episodes": [
    {
      "id": 5,
      "profile": "personal",
      "kind": "note",
      "body": "앞으로 커밋 제목은 한국어로 쓴다",
      "repo": "shop",
      "agent": "laptop",
      "tool": "claude-code",
      "source": "demo-1",
      "created_at": "2026-12-24T13:56:00+00:00"
    }
  ],
  "next_before_id": 5
}`,
  "episode": `{
  "id": 1,
  "profile": "personal",
  "kind": "event",
  "body": "배포는 금요일에 하지 않는다",
  "repo": "shop",
  "agent": "laptop",
  "tool": "claude-code",
  "source": null,
  "created_at": "2026-12-24T13:55:00+00:00",
  "occurred_at": null,
  "redacted": false
}`,
  "stats": `{
  "episodes": 5,
  "pages": 3,
  "by_profile": {
    "personal": 5
  },
  "by_kind": {
    "event": 3,
    "note": 2
  },
  "pending_cards": 0,
  "last_dream_at": "2026-12-24T13:56:00+00:00",
  "held_notes": 0,
  "last_review_at": null,
  "pages_to_review": 0,
  "closed_held_notes": 0,
  "skipped_notes_7d": 0,
  "failed_jobs": 0,
  "stale_dream_runs": 0
}`,
  "profiles": `{
  "profiles": [
    {
      "name": "personal",
      "episodes": 5,
      "pages": 3
    }
  ]
}`,
  "trend": `{
  "span": "7d",
  "unit": "day",
  "timezone": "Asia/Seoul",
  "buckets": [
    "2026-12-18",
    "2026-12-19",
    "2026-12-20",
    "2026-12-21",
    "2026-12-22",
    "2026-12-23",
    "2026-12-24"
  ],
  "agents": [
    {
      "agent": "laptop",
      "counts": [
        4,
        0,
        2,
        9,
        3,
        0,
        5
      ],
      "total": 23
    }
  ],
  "total": 23,
  "searches": [
    12,
    3,
    8,
    20,
    9,
    0,
    14
  ],
  "searches_total": 66
}`,
  "usage": `{
  "usage": [
    {
      "day": "2026-12-24",
      "provider": "openai",
      "model": "<정리용 모델>",
      "purpose": "extract",
      "calls": 4,
      "input_tokens": 5210,
      "output_tokens": 640,
      "rate_limited": 0,
      "avg_latency_ms": 2100
    }
  ],
  "jobs": [
    {
      "kind": "dream",
      "status": "done",
      "n": 3
    }
  ]
}`,
  "mcp": `{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[{\\"id\\": \\"page:1\\", \\"page\\": \\"playbook/shop-deploy\\", \\"text\\": \\"…\\", \\"score\\": 0.91}]"
      }
    ],
    "isError": false
  }
}`,
  "inbox-send": `{
  "id": 1,
  "from_agent": "laptop",
  "to_agent": "research-bot",
  "body": "어제 배포 기록 확인해 줘",
  "payload": {},
  "created_at": "2026-12-24T13:56:00+00:00",
  "read_at": null,
  "read_via": null
}`,
  "inbox-unread": `{
  "messages": [
    {
      "id": 1,
      "from_agent": "laptop",
      "to_agent": "research-bot",
      "body": "어제 배포 기록 확인해 줘",
      "payload": {},
      "created_at": "2026-12-24T13:56:00+00:00",
      "read_at": null,
      "read_via": null
    }
  ],
  "has_more": false
}`,
  "inbox-read": `{
  "marked": 1
}`,
  "inbox-me": `{
  "agent": "research-bot",
  "role": "배포 기록 확인",
  "receives": "pull",
  "updated_at": "2026-12-24T13:56:00+00:00",
  "updated_by": "research-bot",
  "version": null,
  "handoff_version": null,
  "checked_at": null,
  "check_ok": null,
  "check_detail": null
}`,
  "inbox-agents": `{
  "you": "laptop",
  "rules": [
    "받는 이는 아래 agents의 name 가운데 하나다. 자기 자신에게는 보내지 않는다."
  ],
  "agents": [
    {
      "name": "research-bot",
      "role": "배포 기록 확인",
      "receives": "pull",
      "reply_speed": "몇 초 안에 (에이전트가 확인하는 주기마다)",
      "last_seen": "2026-12-24T13:56:00+00:00",
      "is_you": false
    }
  ]
}`,
  "token-create": `{
  "id": "5f0c2b0e-6d53-4c0e-9f0a-2f6f3f0d8a11",
  "name": "내 토큰",
  "agent": null,
  "profile": null,
  "reads_shared": true,
  "inject_briefs": true,
  "prefix": "folio_exam",
  "scopes": [
    "memory"
  ],
  "created_at": "2026-12-24T13:56:00+00:00",
  "last_used_at": null,
  "token": "<토큰>"
}`,
  "agent-create": `{
  "name": "research-bot",
  "retired": false
}`,
  "agent-retire": `{
  "name": "research-bot",
  "retired": true
}`,
  "agent-restore": `{
  "name": "research-bot",
  "retired": false
}`,
  "cards": `{
  "cards": [
    {
      "id": "2cead05e-b844-4ef1-916a-4802ba9acffa",
      "account": "owner",
      "profile": "personal",
      "run_id": "97ded418-3cd2-47c6-a1c3-768525709573",
      "kind": "brief_edit",
      "title": "공용 칸에 커밋 제목 규칙 더하기",
      "reason": "노트 6개에서 되풀이됨",
      "payload": {
        "scope": "shared",
        "body": "- 한국어로 답한다\\n- 커밋 제목은 한국어로 쓴다",
        "evidence_episode_ids": [
          3,
          5,
          8,
          13,
          21,
          34
        ]
      },
      "base_version": 1,
      "status": "pending",
      "created_at": "2026-12-24T13:56:00+00:00",
      "decided_at": null
    }
  ]
}`,
  "card-decide": `{
  "status": "applied",
  "brief_version": 2
}`,
  "brief-edit": `{
  "status": "applied",
  "brief_version": 1
}`,
  "episode-redact": `{
  "episode": 1,
  "pages": [
    1
  ]
}`,
};

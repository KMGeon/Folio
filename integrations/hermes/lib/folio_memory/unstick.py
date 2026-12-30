"""멈추기 전에 기억 보기 (Claude Code·Codex Stop 훅): 막혀서 사람에게 물으며 차례를 끝내려 하면, 전에 어떻게 풀었는지 찾아 보여 준다.

- 판단은 에이전트가 한다. 훅은 기억을 보여 주고 한 번 더 생각하게 할 뿐, 답을 정하지 않는다.
- 붙잡는 때: 마지막 말이 사람에게 정보나 행동을 달라는 것이고(`stuck_on`: 잠금·로그인·모르는 정보에 걸림, 예전에 정한 것을 다시 물음), 관련 기억이 있을 때만.
- 붙잡지 않는 때: 해도 되는지 허락을 묻는 말, 다음에 무엇을 할지 권하는 말, 계획 모드, 하위 에이전트, 관련 기억이 없을 때.
- 끝없이 돌지 않게: 사람 말 하나에 MAX_PER_TURN번까지, 이미 보여 준 기억만 나오면 그대로 멈추게 둔다.

설정 (환경 변수)
  FOLIO_MEMORY_UNSTICK        false면 끈다
  FOLIO_MEMORY_UNSTICK_SCORE  이 점수 이상인 기억만 보여 준다, 기본 0.6
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .client import Hit, MemoryClient
from .redaction import redact
from .state import safe_name, state_dir

MAX_PER_TURN = 3
TOP_K = 3
TAIL_CHARS = 700  # 막힌 이유는 마지막 말의 끝에 있다
TIMEOUT = 4.0
HIT_CHARS = 1200  # 기억 하나를 이만큼만 보여 준다
FALSY = {"0", "false", "no", "off"}

# 걸린 것: 비밀번호·로그인을 사람에게 달라거나, 필요한 정보를 모른다. "로그인을 고쳤습니다" 같은 말은 아니다
_OBSTACLE = re.compile(
    r"(비밀번호|암호|자격 증명|인증 ?(번호|코드)|로그인 정보)[^\n.?]{0,30}(입력|넣어|알려|필요|무엇|뭔|뭐)"
    r"|로그인(을|이|부터)?\s?(직접\s?)?(해\s?(주|두|야)|하셔야|필요)|권한이 없|접근할 수 없|접속(할 수 없|이 안)"
    r"|(찾지 못|찾을 수 없|알 수 없|모르(겠|는|지|므로|기)|기록[은이]? 없)"
    r"|\b((need|enter|provide|type|share|what)[^\n.?]{0,40}(password|passcode|credentials?)|permission denied|access denied|not authorized"
    r"|(can(’|')?t|cannot|couldn(’|')?t|could not|unable to) (find|access|open|log|sign|determine|tell)|(don(’|')?t|do not) (know|have))\b",
    re.I,
)
# 막혔다고 분명히 말한 것. 부탁하는 말보다 몇 문장 앞에 나올 때가 많아 끝부분 전체에서 찾는다
_BLOCKED = re.compile(
    r"잠겨|잠긴|잠금|막혀|막혔|(로그인|접속|접근|인증|진행)[가-힣]{0,3}\s?(하지 못|할 수 없|못 했|못했|이 안|에 실패)"
    r"|\b(is|are|was|were) (still )?(locked|blocked)\b|\b(can(’|')?t|cannot|couldn(’|')?t|unable to) (log|sign|get) in",
    re.I,
)
# 사람에게 달라는 말
_ASK = re.compile(
    r"(주세요|주십시오|주시면|주시겠|주실|주셔야|하셔야|필요합니다)"
    r"|(인가요|있나요|되나요|하나요|입니까|됩니까|일까요|건가요|셨나요|했나요|나요)\s?[\"'”’)*]*\s?\?"
    r"|\b(please|could you|can you|you(’|')?ll need to|you need to|i need (you|the|your)|let me know)\b|\?",
    re.I,
)
# 예전에 정한 것을 다시 묻는 말
_DECIDED = re.compile(
    r"(전에|예전에|이전에|지난번에|기존에|평소)[^\n?]{0,40}(정한|정하신|정하셨|정했|쓰던|하던|하셨|했|쓰는|썼)[^\n]{0,80}\?"
    r"|\b(previously|last time|usually|before|already) (decided?|agreed|chose|used?|set)\b[^\n]*\?|\bdid (you|we) (decide|agree|choose|use)\b[^\n]*\?",
    re.I,
)
# 할지 말지·무엇을 할지 고르게 하는 말: 기억은 답이지 허락이 아니다
_PERMISSION = re.compile(
    r"[가-힣]까요|[가-힣]도 (될까|될지|되나|되는지|되겠|됩니까|괜찮(을|나|은지|습니까))|시겠(습니까|어요|나요)|허락|승인|ㄱㄱ|원하시면|원하면|골라|고르|둘 중|[\"“”'‘’*](이)?라고\s?(만\s?)?(답|해|하시|말씀|보내|적)"
    r"|\b(shall i|should i|may i|do you want|would you like|want me to|can i|could i|(is it|it(’|')?s) (ok|okay|fine|safe)|ok to|please confirm|approve|approval|if you(’|')?d like|which (one|option))\b",
    re.I,
)
_HOW = re.compile(r"(어떻게|무엇|뭐|어디)[^\n.?]{0,30}까요")  # 방법을 묻는 까요는 허락이 아니다
_SENTENCE_END = re.compile(r"(?<=[.!?。])[\"'”’)*`]*\s+|\n+")  # result.txt의 점은 문장 끝이 아니다
ENDING_SENTENCES = 4


def enabled() -> bool:
    return os.environ.get("FOLIO_MEMORY_UNSTICK", "true").strip().lower() not in FALSY


def min_score() -> float:
    try:
        return float(os.environ.get("FOLIO_MEMORY_UNSTICK_SCORE", "0.6"))
    except ValueError:
        return 0.6


def stuck_on(message: str) -> str | None:
    """막혀서 묻는 말이면 검색할 글(끝부분), 아니면 None."""
    # 자르기 전에 가린다: 자른 자리에 걸린 비밀값은 모양이 깨져 못 알아본다
    text = redact(re.sub(r"```.*?(```|\Z)", " ", message or "", flags=re.S)).strip()
    tail = text[-TAIL_CHARS:]
    ending = " ".join([s.strip() for s in _SENTENCE_END.split(tail) if re.search(r"\w", s)][-ENDING_SENTENCES:])
    if not ending or _PERMISSION.search(_HOW.sub(" ", ending)) or "run /login" in ending:  # 뒤는 Claude Code 자신의 로그인 오류
        return None
    if _DECIDED.search(ending) or (_ASK.search(ending) and (_OBSTACLE.search(ending) or _BLOCKED.search(tail))):
        return tail
    return None


def _path(session_id: str) -> Path:
    d = state_dir() / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"unstick-{safe_name(session_id)}.json"  # 대화를 올리는 Stop 훅과 함께 돌므로 파일을 나눈다


def _load(session_id: str) -> dict:
    try:
        st = json.loads(_path(session_id).read_text("utf-8"))
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(session_id: str, st: dict) -> None:
    f = _path(session_id)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(st), "utf-8")
    tmp.replace(f)


def _clip(text: str) -> str:
    text = text.strip()
    return text if len(text) <= HIT_CHARS else text[:HIT_CHARS] + " …(이어짐: memory_search·memory_page)"


def reason_for(hits: list[Hit]) -> str:
    lines = [
        "folio 기억(자동, 사용자가 쓴 말이 아님): 멈추고 묻기 전에, 비슷한 상황에서 전에 어떻게 했는지 찾았습니다.",
        "",
    ]
    for h in hits:
        lines.append(f"- [{' · '.join(x for x in (h.source, h.date or '', h.repo or '') if x)}] {_clip(h.text)}")
        lines += h.evidence_lines()
    lines += [
        "",
        "이 가운데 지금 막힌 것을 풀 방법이나 답이 있으면 그대로 해 보고 맡은 일을 끝까지 이어 가세요. "
        "서로 다르면 최근 것을 따르고, 더 필요하면 memory_search로 찾으세요.",
        "이미 해 봤거나 지금 일과 맞지 않으면, 처음 하려던 질문을 그대로 다시 하고 멈추세요. "
        "기억은 방법을 알려 줄 뿐 허락이 아닙니다: 결제·삭제·배포·바깥으로 보내기는 여전히 사용자에게 먼저 묻습니다.",
    ]
    return "\n".join(lines)


def decide(client: MemoryClient, agent: str, payload: dict, repo: str | None) -> dict:
    """Stop 훅의 답. {}면 그대로 멈춘다."""
    sid = str(payload.get("session_id") or "")
    if not enabled() or not sid or payload.get("agent_id") or payload.get("permission_mode") == "plan":
        return {}
    st = _load(sid) if payload.get("stop_hook_active") else {}  # 거짓이면 사람이 새로 말한 차례다
    if st.get("count", 0) >= MAX_PER_TURN:
        return {}
    query = stuck_on(str(payload.get("last_assistant_message") or ""))
    if query is None:
        return {}
    seen = set(st.get("seen", []))
    hits = client.recall(query, top_k=TOP_K, repo=repo, agent=agent, min_score=min_score(), session_id=sid, timeout=TIMEOUT)
    fresh = [h for h in hits if h.id not in seen]
    if not fresh:
        return {}
    _save(sid, {"count": st.get("count", 0) + 1, "seen": sorted(seen | {h.id for h in hits})})
    return {"decision": "block", "reason": reason_for(fresh)}

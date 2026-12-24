"""가리기 시험용 가짜 비밀값. 저장소에 진짜 키 모양 문자열을 두지 않으려고 실행할 때 조립한다.

모양(접두어·길이)은 각 서비스의 실제 키 형식과 같아야 가리기 규칙을 제대로 시험한다.
대화 기록 시험 자료(fixtures/*.jsonl)는 `${이름}` 자리표시를 쓰고 render()로 채워 쓴다.
"""

from __future__ import annotations

import string
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def _fill(prefix: str, n: int, alphabet: str = string.ascii_letters + string.digits) -> str:
    return prefix + (alphabet * (n // len(alphabet) + 1))[:n]


ANTHROPIC = _fill("sk-" + "ant-api03-", 32)
OPENAI_PROJECT = _fill("sk-" + "proj-", 30)
GITHUB = _fill("gh" + "p_", 36)
AWS_ACCESS_KEY = _fill("AK" + "IA", 16, string.ascii_uppercase + string.digits)
SLACK_BOT = "xo" + "xb-" + "1234567890-" + _fill("", 10, string.ascii_lowercase)
VOYAGE = _fill("p" + "a-", 40)

# 이름 붙은 값(password=…, api_key, URL 비밀번호, Bearer)에 들어갈 가짜 값
PASSWORD = _fill("pw", 12)
API_KEY_VALUE = _fill("ak", 12)
DB_PASSWORD = _fill("db", 10)
BEARER = _fill("bt", 24, string.ascii_lowercase)

TOKENS = {
    "FAKE_ANTHROPIC_KEY": ANTHROPIC,
    "FAKE_OPENAI_PROJECT_KEY": OPENAI_PROJECT,
    "FAKE_GITHUB_TOKEN": GITHUB,
    "FAKE_AWS_ACCESS_KEY": AWS_ACCESS_KEY,
    "FAKE_SLACK_BOT_TOKEN": SLACK_BOT,
    "FAKE_VOYAGE_KEY": VOYAGE,
    "FAKE_FOLIO_TOKEN": _fill("folio" + "_", 43),
    "FAKE_FOLIO_MEMORY_KEY": _fill("f" + "m_", 43),
    "FAKE_STRIPE_KEY": _fill("sk" + "_live_", 24),
    "FAKE_WEBHOOK_SECRET": _fill("whsec" + "_", 32),
    "FAKE_GITLAB_TOKEN": _fill("gl" + "pat-", 20),
    "FAKE_NPM_TOKEN": _fill("np" + "m_", 36),
    "FAKE_HUGGINGFACE_TOKEN": _fill("h" + "f_", 34),
    "FAKE_ONEPASSWORD_TOKEN": _fill("op" + "s_", 60),
    "FAKE_DOPPLER_TOKEN": _fill("dp." + "pt.", 43),
    "FAKE_GOOGLE_OAUTH_SECRET": _fill("GOC" + "SPX-", 28),
}


def render(name: str, dest_dir: Path) -> Path:
    """fixtures/<name>의 ${FAKE_*} 자리를 가짜 비밀값으로 채워 dest_dir/<name>에 쓴다. 모르는 자리표시가 있으면 실패."""
    text = string.Template((FIXTURES / name).read_text("utf-8")).substitute(TOKENS)
    out = dest_dir / name
    out.write_text(text, "utf-8")
    return out

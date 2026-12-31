# memory/sdk — 작업 안내

- 표준 라이브러리만 쓴다 (플러그인 lib/에 그대로 복사되기 때문). 새 의존성 금지.
- 에이전트별 차이는 `hooks.py`의 `normalize`·`emit`과 `transcripts.py`의 파서에만 둔다.
- 브리프를 전하는 자리와 파일 쓰기는 `brief_file.py` 한 곳에 둔다. 세션 시작 훅을 부르는 시험은 `HOME`을 임시 폴더로 바꾼다 (진짜 `~/.claude/rules`에 쓰지 않게).
- 가리기 규칙(`redaction.py`)은 서버도 쓴다. 바꾸면 서버 테스트도 돌린다.
- 주소 두 개: `url` = memory(`https://<도메인>/memory`), `server_url` = server 뿌리(`https://<도메인>`, 우편함).
  `url`에서 `server_url`을 짐작해 만들지 않는다. 합칠 때는 `config.memory_url_of`(CONTRACTS 4장의 `/memory`)만 쓴다.
- 요청은 모두 `transport.call_json`으로 보낸다. 토큰과 에이전트 이름(`X-Agent-Id`), 도구(`X-Agent-Tool`)를 여기서 싣는다. 다른 파일에서 `urllib`로 직접 보내지 않는다 (`tests/test_agent_name.py`가 확인).
- 우편함(`inbox.py`·`inbox_watch.py`)은 server `inbox/router.py`의 모양을 따른다. 시험의 가짜 서버는 `tests/fake_folio.py`.
- 판 번호는 `_version.py` 한 곳 (+ `pyproject.toml`). 플러그인 `plugin.json` 판도 같이 올린다.
- 고친 뒤 (memory 폴더에서): `uv run ruff check sdk && uv run pyright && uv run pytest -q sdk/tests`
  → 루트에서 `python3 integrations/sync.py` → `uv run pytest -q tests/integration` (docker).

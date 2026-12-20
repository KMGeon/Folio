# 완성 예시

양식이 실제로 어떻게 채워지는지 보여주는 예시다. 실제 PR에서 가져와 조금 줄였다.
내용(LLM 단계 설정)은 따라 할 대상이 아니다. **채우는 방식**만 참고한다.

## 커밋 4개

```text
1. chore(deps): openai-codex 핀을 0.163.0으로 올린다
   운영 컨테이너에는 이미 수동 설치·재시작·실제 호출로 검증했다.
   이미지를 다시 빌드할 때 0.155.1로 돌아가지 않도록 핀과 lock 파일을 맞춘다.

2. refactor(agents): 단계별 LLM 설정을 llm_stages.toml로 모은다
   공급자·모델·effort·타임아웃을 한 파일에서 정하고, 부팅 때 전체를 검증한다.
   운영 값은 바뀌지 않는다.

3. feat(agents): 답변 작성은 gpt-6-sol, 나머지 단계는 medium·180초로 고정한다
   gpt-6-sol은 운영 계정에서 호출을 확인한 뒤 허용 목록에 넣었다.

4. fix(agents): Claude 공급자의 토큰 집계와 형식 오류 재시도를 Codex와 맞춘다
   - input_tokens에서 빠지는 캐시 읽기·생성 토큰을 더해 전체 입력으로 기록한다
   - 설정에 없는 에이전트 키는 사용 가능한 섹션 목록을 담은 KeyError로 실패한다
```

쪼갠 이유:

- 1은 의존성 변경이다. 버전 문제로 이것만 되돌릴 수 있다.
- 2는 값을 그대로 옮기기만 한다. 리뷰어는 "동작이 같은가"만 확인하면 된다.
- 3은 실제로 운영 값을 바꾸는 커밋이다. 리뷰의 핵심이고, 작게 유지했다.
- 4는 리뷰와 검증 중에 나온 수정이다. 처음 설계와 구분된다.

## 제목

```text
feat(agents): 단계별 LLM 설정을 llm_stages.toml로 모으고 답변은 gpt-6-sol로 바꾼다
```

refactor·chore·fix가 섞여 있지만, 운영 동작을 바꾼 커밋 3을 대표로 삼아 `feat`이다.

## 본문

````markdown
## ELI5

> AI가 단계마다 어떤 모델을 얼마나 깊게 생각하게 쓸지를 설정 파일 하나에 적어 두게 바꿨습니다.
> 앞으로 모델을 바꿀 때 코드를 뒤지지 않고 이 파일 한 줄만 고치면 되고, 틀리게 적으면 서버가 켜질 때 바로 알려 줍니다.
> 이 파일로 첫 변경도 함께 했습니다: 고객에게 보내는 답변은 더 좋은 모델이 씁니다.

## Summary

- `app/agents/llm_stages.toml` 한 파일이 단계별(analyzer·assessor·evidence_selector·past_verifier·composer) `provider`·`model`·`effort`·`timeout_seconds`를 정한다. 두 번째 커밋은 기존 하드코딩 값을 그대로 옮기고(운영 값 동일), 세 번째 커밋에서 **운영 값을 변경**한다: composer는 `gpt-6-sol`, effort는 전부 `medium`(일부 low→medium), 타임아웃은 전부 180초(90→180).
- `core/llm_stages.py`가 pydantic 판별 유니온과 허용 모델 목록으로 검증한다. api(lifespan)와 worker(`celeryd_init`, `SystemExit`)가 부팅 때 파일 전체를 검사한다.
- 공급자를 바꿔도 동작이 같도록 맞춘다(`2d218f31`): 토큰 집계 기준, 형식 오류 재시도 규칙, 없는 키 에러 메시지.
- `openai-codex` 핀 0.155.1 → 0.163.0 (별도 커밋). 운영 컨테이너 3개에서 설치·재시작·실제 호출 검증을 마쳤다.

| Files | Added | Deleted | Net |
| ---: | ---: | ---: | ---: |
| **18** | $\color{#1f883d}{\mathbf{+549}}$ | $\color{#cf222e}{\mathbf{−101}}$ | $\color{#1f883d}{\mathbf{+448}}$ |

### 나중에 모델을 바꾸는 법

1. `app/agents/llm_stages.toml`에서 해당 섹션 값을 고친다. 예: `[shop_a.composer] model = "gpt-5.6-sol"`
2. 허용 목록에 없는 모델이면 먼저 `CodexModel`에 추가한다. 운영 계정에서 호출을 확인한 모델만 넣는다.
3. PR로 올린다. 환경변수로 바꾸지 않는다. 사용 한도를 운영과 함께 쓰므로 리뷰를 거쳐야 한다.

## 테스트 및 검증

> [!IMPORTANT]
> ### READY FOR REVIEW
> **모든 로컬 검증 통과** · Finding **0건** · 테스트 실패 **0건**

| Test Status | Passed | Failed | Skipped |
| :--- | ---: | ---: | ---: |
| ✅ Success | 1558 | 0 | 3 |

- 검증(최종 HEAD `2d218f31`): pytest 1558 passed, ruff check·format, pyright 0 errors. 1차 리뷰 finding 1건(예외 삼킴)을 고친 뒤 재리뷰 0건.
- 테스트 밖 스모크: 에이전트 2종을 기존 설정·Claude 설정·최종 설정으로 각 1건씩 돌려 6건 모두 `accepted`. 최종 설정 소요 시간은 106초 → 209초.
- 미검증: Langfuse UI에서 Claude 트레이스가 보이는지는 확인하지 않음. 운영 컨테이너를 이 브랜치로 띄워 보지는 않음.

```mermaid
flowchart LR
  T[llm_stages.toml] --> L[llm_stages.py<br/>검증 · 허용 모델]
  L -->|codex| C[Codex 생성기]
  L -->|claude| K[Claude 생성기]
  L --> B[build_models]
  M[api lifespan] -.부팅 검증.-> L
  W[worker init] -.부팅 검증 · SystemExit.-> L
```

## 상세 변경

| 영역 | 파일 | 변경 |
| :--- | :--- | :--- |
| 설정 | `app/agents/llm_stages.toml` (신규) | 10개 단계. composer gpt-6-sol, 나머지 medium·180초 |
| core | `app/agents/core/llm_stages.py` (신규) | `CodexStage`/`ClaudeStage`, `load_stage_specs`, 없는 키는 목록을 담은 `KeyError` |
| core | `app/agents/core/claude_cli.py` | 트레이스 기록, 캐시를 포함한 토큰 집계, `ClaudeCliInvalidOutputError` |
| 에이전트 | `app/agents/{shop_a,shop_b}/agents.py` | 하드코딩 제거, `build_models(specs=None)` |
| 부팅 | `app/main.py`, `app/workers/celery_app.py` | 설정 파일 전체 검증 |
| 테스트 | `tests/app/test_llm_stages.py` (신규) 외 5개 | 단계 이름 일치, 설정 반영, 오타 6종 거부 |
| 의존성 | `pyproject.toml`, `uv.lock` | `openai-codex==0.163.0` |

## 리뷰

- 설정 파일의 단계 키와 코드의 필드가 다른 파일에 있어 어긋날 수 있다. `test_toml_stage_names_match_agent_models_fields`가 지킨다.
- 빈 override를 운영 설정으로 조용히 바꾸지 않고 일부러 `KeyError`로 실패시킨다. 그렇게 안 하면 평가가 운영 한도를 쓰게 된다.
- effort가 올라가고 상위 모델을 써서 문의당 사용량과 지연이 늘어난다(스모크 기준 약 2배). 배포 뒤 주간 사용량을 지켜볼 것.
- 범위 밖: 다른 에이전트는 기존 상수를 그대로 쓴다.

## References

- `docs/agents/core.md` 결정 4 (이 PR에서 갱신)
````

## 이 예시에서 볼 점

- ELI5만 읽어도 무엇이 좋아지는지 안다.
- Summary는 커밋 흐름("두 번째는 옮기기, 세 번째는 변경")을 밝혀서 리뷰어가 커밋을 어떤 순서로 볼지 알려 준다.
- 운영 값 변경은 굵게 쓰고 `이전 → 이후`로 적었다.
- 검증에는 테스트 수치, 테스트 밖 스모크, 미검증이 모두 있다. 미검증을 숨기지 않았다.
- 리뷰에는 "어디를 조심할지"와 그것을 지키는 테스트 이름이 있다.

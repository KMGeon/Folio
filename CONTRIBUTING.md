# 기여와 릴리스

## 개발

Docker, [uv](https://docs.astral.sh/uv/), Node 26, pnpm이 필요합니다.

```bash
make setup          # memory·server·web 설치 + git 훅
make check-changed  # 바뀐 폴더와 경계·공통 검사만 실행 (푸시 전 기본)
make check          # 전체 검사
```

전체를 띄워 보려면 `selfhost/setup.sh`를 돌립니다. 저장소 안에서는 소스로 빌드합니다. AI 키 없이 보려면 `MEMORY_FAKE_MODELS=1 ./setup.sh`입니다.

전체 패키지 구조와 새 코드 위치는 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), 폴더별 안내는 `memory/AGENTS.md`, `server/AGENTS.md`, `web/AGENTS.md`, `integrations/AGENTS.md`에 있습니다.

## 함께 지킬 것

이슈와 PR에서는 [행동 강령](CODE_OF_CONDUCT.md)을 따릅니다. 보안 문제는 공개 이슈 대신 [보안 정책](SECURITY.md)의 방법으로 알려 주세요.

SDK 함수, 환경 변수, MCP 도구를 바꾸면 AI용 사용 안내인 [`LLM.md`](LLM.md)도 함께 고칩니다.

## PR

- `main`에 직접 커밋하지 않습니다. 이유 하나에 커밋 하나, 제목은 `feat: 한국어 요약` 모양입니다.
- 쓰는 사람이 알아챌 변경이면 `CHANGELOG.md`(서버)나 `integrations/CHANGELOG.md`(플러그인)의 **[다음 버전]** 칸에 한 줄 적습니다.
- 커밋 작성자 이메일은 GitHub 가림 주소(`…@users.noreply.github.com`)여야 합니다.
- `main`에 합쳐도 배포되지 않습니다. 릴리스할 때만 나갑니다.

## 릴리스

| 무엇 | 태그 | 결과물 |
|---|---|---|
| 서버 묶음 (`folio`) | `v0.3.0` | GHCR 이미지 네 개(amd64·arm64), 설치 묶음, GitHub Release |
| 플러그인 (`plugin`) | `plugin-v0.6.2` | GitHub Release. 플러그인 파일은 `main`에서 바로 설치된다 |

번호는 고침이면 끝자리, 기능이면 가운데, 1.0부터 호환이 깨지면 첫 자리를 올립니다.

1. 버전을 올리는 PR을 만들어 합칩니다. 버전 파일과 변경 기록을 스크립트가 함께 고칩니다.
   ```bash
   python3 scripts/release.py bump folio 0.4.0
   ```
2. 합친 `main`에 태그를 답니다.
   ```bash
   git switch main && git pull
   git tag v0.4.0 && git push origin v0.4.0
   ```
3. `release` 워크플로가 전체 시험, 이미지 올리기, 올린 이미지로 설치해 보기까지 통과하면 릴리스를 만듭니다. 중간에 실패하면 릴리스와 `latest`는 바뀌지 않습니다.

이미 나간 버전은 고치지 않습니다. 문제가 있으면 다음 번호를 냅니다.

# 기여와 릴리스

## 개발

Docker, [uv](https://docs.astral.sh/uv/), Python 3.12 이상, Node 26, pnpm이 필요합니다. 시험은 진짜 PostgreSQL 컨테이너를 쓰므로 시험용 이미지를 처음에 한 번 만듭니다.

```bash
docker build -t folio-memory-postgres:0.8.7-bigm memory/docker/postgres   # 처음 한 번
make setup          # memory·server·web 설치 + git 훅
make check-changed  # 바뀐 폴더와 경계·공통 검사만 실행
make check          # 전체 검사
```

git 훅이 때마다 필요한 것만 봅니다. 실패하면 `--no-verify`로 넘기지 말고 원인을 고칩니다.

| 언제 | 무엇을 | 설정 |
|---|---|---|
| 커밋할 때 | 비밀값·개인 정보, 파일 문법, ruff, 복사본이 원본과 같은지 | `.pre-commit-config.yaml` |
| 커밋 메시지 | 제목 모양 | `scripts/check_commit_msg.py` |
| 푸시할 때 | 저장소 검사 + **바뀐 폴더**의 검사와 시험 | `Makefile`의 `check-*` |
| PR | 바뀐 폴더의 검사 + 통합·브라우저·설치 시험 | `.github/workflows/` |

### 워크플로

파일은 **언제 도는지**로만 나눕니다. 검사를 더할 때 새 파일을 만들지 않습니다.

| 파일 | 언제 | 하는 일 |
|---|---|---|
| `ci.yml` | PR, `main` | 폴더마다 job 하나. 마지막 `gate`가 결과를 하나로 모은다 |
| `pr-title.yml` | PR을 열거나 고칠 때 | 제목 모양 |
| `release.yml` | 태그 | 전체 시험 → 이미지 → 설치 시험 → 릴리스 |

두 job이 함께 쓰는 준비는 `.github/actions/`에 둡니다. 새 검사는 `ci.yml`에 job으로 넣고 `gate`의 `needs`와 `.pre-commit-config.yaml`의 푸시 검사에 더합니다.

설치 안내문([`docs/guide/agent-install.md`](docs/guide/agent-install.md))의 명령 상자는 `scripts/install_guide.py`가 적힌 그대로 돌립니다. 안내문이나 `selfhost/`를 고치면 `ci.yml`의 `guide` job이 리눅스(인텔, ARM)에서 설치부터 기억 찾기까지 해 봅니다. 인텔 맥은 20분 가까이 걸려 손으로 돌릴 때만 합니다: `gh workflow run ci.yml --ref <가지> -f all=false`. GitHub의 애플 칩 맥에서는 Docker가 돌지 않으니, 애플 칩은 직접 돌립니다. 윈도우의 WSL은 아직 시험하지 않습니다. Folio가 없는 컴퓨터여야 합니다.

```bash
MEMORY_FAKE_MODELS=1 python3 scripts/install_guide.py
```

전체를 띄워 보려면 `selfhost/setup.sh`를 돌립니다. 저장소 안에서는 소스로 빌드합니다. AI 키 없이 보려면 `MEMORY_FAKE_MODELS=1 ./setup.sh`입니다.

전체 패키지 구조와 새 코드 위치는 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), 폴더별 안내는 `memory/AGENTS.md`, `server/AGENTS.md`, `web/AGENTS.md`, `integrations/AGENTS.md`에 있습니다.

## 함께 지킬 것

이슈와 PR에서는 [행동 강령](CODE_OF_CONDUCT.md)을 따릅니다. 보안 문제는 공개 이슈 대신 [보안 정책](SECURITY.md)의 방법으로 알려 주세요.

SDK 함수, 환경 변수, MCP 도구를 바꾸면 AI용 사용 안내인 [`LLM.md`](LLM.md)도 함께 고칩니다.

## 이슈

버그, 기능 제안, 질문 양식이 따로 있습니다. 비밀값과 기억 원문은 지우고 올립니다.

## PR

- 본문은 `.github/pull_request_template.md`의 칸을 채웁니다. 돌리지 않은 시험은 미검증이라고 적습니다.
- `main`에 직접 커밋하지 않습니다. 이유 하나에 커밋 하나, 제목은 `feat(폴더): 한국어 요약` 모양입니다. PR 제목도 같습니다.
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
   scripts/python.sh scripts/release.py bump folio 0.4.0
   ```
2. 합친 `main`에 태그를 답니다.
   ```bash
   git switch main && git pull
   git tag v0.4.0 && git push origin v0.4.0
   ```
3. `release` 워크플로가 전체 시험, 이미지 올리기, 올린 이미지로 설치해 보기까지 통과하면 릴리스를 만듭니다. 중간에 실패하면 릴리스와 `latest`는 바뀌지 않습니다.

이미 나간 버전은 고치지 않습니다. 문제가 있으면 다음 번호를 냅니다.

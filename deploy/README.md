# 배포

이 폴더는 folio.ai.kr 운영용이다 (1Password · ARM · 무중단 교체). 내 서버에 새로 띄우려면 [`selfhost/`](../selfhost/README.md)를 쓴다.

```
main push → CI: 바뀐 폴더만 시험 (비밀값 없음)
          → ARM 러너에서 바뀐 서비스만 이미지 빌드 (빌드 캐시 사용)
          → 1Password 에서 env/prod/*.env.op 를 채움 (op inject)
          → tar(manifest + env + 이미지) 를 SSH 로 서버에 보냄
서버: folio-deploy (배포 전용 키의 command= 로만 실행)
          → 바뀐 서비스만: memory 는 마이그레이션 → 교체, server·web 은 쉬는 칸에 띄워 확인 → HAProxy 표 한 줄 전환
```

| 구성 | 위치 |
|---|---|
| 컨트롤러 | `deploy/folio-deploy` → 서버 `/home/ubuntu/folio2/bin/folio-deploy` |
| DB · memory · 작업자 | `deploy/compose/base.yaml` (프로젝트 `folio2-base`) |
| server · web 칸 | `deploy/compose/server.yaml`, `web.yaml` (프로젝트 `folio2-<서비스>-<blue|green>`) |
| 라우터 | `deploy/haproxy.cfg` (컨테이너 `folio2-router`, server 8898 · web 3098) |
| DB 첫 준비 | `deploy/db/init.sh` (역할·스키마·확장, 여러 번 돌려도 안전) |
| 운영 env | `env/prod/*.env.op` (1Password 참조만) → 서버 `/home/ubuntu/folio2/env/*.env` (권한 600) |

## 이미지 전달

레지스트리(GHCR)를 쓰지 않는다. CI가 만든 이미지를 zstd 로 묶어 배포 SSH 로 바로 보낸다.
서버에 레지스트리 토큰을 둘 필요가 없고, 운영 이미지가 밖에 공개되지 않는다.

## 명령

| 하고 싶은 것 | 명령 |
|---|---|
| 컨트롤러 설치·갱신 | 검토한 `deploy/` 를 서버에 복사 → `bash deploy/install.sh` |
| 상태 보기 | `ssh -i <배포 키> <서버> status` |
| 되돌리기 | `ssh -i <배포 키> <서버> rollback server` (또는 `web`) — 직전 칸이 살아 있을 때 |
| 전체 다시 배포 | GitHub Actions → ci → Run workflow → all |

## 컨트롤러 설정

서버의 `/home/ubuntu/folio2/controller.json` (없으면 기본값).

| 키 | 기본 | 뜻 |
|---|---|---|
| `public_check` | true | 전환 뒤 바깥 주소(Caddy 경유)로도 확인. 바깥 주소가 아직 이 스택을 가리키지 않는 리허설 동안만 false |

## 규칙

- server·web 의 직전 칸은 계속 살아 있다. 되돌리기는 HAProxy 표 한 줄만 바꾼다.
- memory 작업자는 SIGTERM 을 받으면 하던 작업을 끝내고 내려간다 (최대 300초).
- DB 변경은 새 이미지로 전환하기 **전에** 마이그레이션한다. 옛 코드가 버틸 수 있게 넓히기 → 옮기기 → 좁히기 순서로 나눈다.
- 서버에 남는 이미지는 서비스마다 최근 3개.

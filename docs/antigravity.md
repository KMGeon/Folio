# Antigravity

Google Antigravity의 명령줄(`agy`)에 붙이는 플러그인입니다. 기억을 꺼내고 대화를 올리는 일은 Claude Code 플러그인과 같습니다.

## 설치

`agy`와 `git`, Python 3이 필요합니다. 웹의 **관리 > 토큰**에서 에이전트 이름을 적은 토큰을 먼저 만듭니다.

```bash
git clone https://github.com/KMGeon/Folio
cd Folio/plugins/antigravity
./install.sh
python3 bin/folio-memory login --server <내 Folio 주소>
```

마지막 줄이 토큰을 묻습니다. 이 컴퓨터에서 이미 `login`을 했다면 건너뛰어도 됩니다. 접속 정보는 모든 에이전트가 함께 씁니다.

## 저절로 되는 일

| 언제 | 하는 일 |
|---|---|
| 세션을 열 때 | [브리프](brief.md)를 대화에 넣는다 |
| 질문할 때 | 관련 기억을 5개까지 찾아 넣는다. 안 읽은 편지가 늘었으면 한 줄로 알린다 |
| 대답이 끝날 때 | 새 대화만 서버로 올린다 |

하위 대화에서는 찾거나 올리지 않습니다.

## Claude Code와 다른 점

| | Claude Code | Antigravity |
|---|:---:|:---:|
| 기억 넣고 찾기 | ✅ | ✅ |
| 대화 자동 저장 | ✅ | ✅ |
| 우편함 도구 | ✅ | ✅ |
| 쉬는 세션 깨우기 | ✅ | |
| 웹에서 플러그인 업데이트 | ✅ | |

새 편지는 다음 질문을 할 때 알려 줍니다.

한 컴퓨터에서 Claude Code와 함께 쓰면 접속 정보가 같아 우편함 이름도 같습니다. 이름을 나누려면 Antigravity를 띄우는 셸에서 `FOLIO_MEMORY_API_KEY`에 다른 토큰을 넣습니다.

## 업데이트

받아 둔 저장소에서 `git pull`을 한 뒤 `./install.sh`를 다시 돌립니다.

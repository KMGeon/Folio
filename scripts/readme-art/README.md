# README 그림

README의 픽셀 그림을 그립니다. 웹 첫 화면을 그리는 코드(`web/src/components/landing/pixel/`)를 그대로 불러 쓰므로, 다람쥐나 숲을 고치면 여기서도 다시 그립니다.

```bash
cd scripts/readme-art
npm ci
npm run draw                 # 전부 docs/assets/에
npm run draw -- banner.png   # 하나만
```

Node 22 이상, `inbox.gif`에는 ffmpeg가 필요합니다.

| 그림 | 무엇 |
|---|---|
| `banner.png` · `.en` · `.ja` | 맨 위 그림. 갈무리에 간체 한자가 없어 중국어 README는 영어판을 쓴다 |
| `agents.png` | 나무 도서관 하나를 함께 쓰는 에이전트들 |
| `steps.png` | 모으기 → 뽑기 → 정리하기 → 꺼내기 |
| `inbox.gif` | 편지를 나르는 다람쥐 (12초 반복) |
| `memory-architecture.png` · `.en` · `.ja` · `.zh-CN` | 기억의 네 층. 글과 색은 `memory-architecture.ts`에 있다 |
| `end.png` | 맨 아래 그림 |

벤치마크 그래프는 `bench/scripts/chart.py`가, 자세한 기억 계층도는 `docs/assets/memory-layers*.drawio`가 원본입니다.

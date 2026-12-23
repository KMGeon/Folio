# README 픽셀 그림

README의 그림 6장(`banner.png`, `agents.png`, `inbox.png`, `memory-layers.png`, `benchmark-locomo-flow.png`, `benchmark-locomo.png`)은 [pixelcore](https://github.com/xikhar/pixelcore) 엔진으로 그린다.
배경은 배너와 같은 밤의 서재(책장 · 창문 · 스탠드 불빛)이고, 그림 위 글자는 갈무리 픽셀 글꼴(OFL)이다.

| 파일 | 하는 일 |
|---|---|
| `briefs.mjs` | 그림마다 서재 장면의 설계(brief)를 만든다. 배너는 카드 서랍장 · 시계 · 스탠드, 에이전트 그림은 책상 · 서버 · 폰 · 로봇까지 (크기: 배너·에이전트 600×300, 우편함 720×330, 기억 계층 720×520, 측정 흐름 960×270, 막대 800×300) |
| `main.js` | 장면을 빛으로 그린 뒤(배너의 앉아 읽는 사람은 엔진의 인물 도구) 그 위에 상자 · 화살표 · 막대 · 한글 글자를 픽셀로 그린다. `?fig=banner\|agents\|inbox\|layers\|flow\|chart` |

## 다시 그리기

```bash
S=~/.claude/skills/pixelcore            # npx skills add xikhar/pixelcore -g
node $S/scripts/new-project.mjs /tmp/folio-pixel --kind ui
cp docs/assets/pixel/main.js /tmp/folio-pixel/main.js
mkdir -p /tmp/folio-pixel/briefs /tmp/folio-pixel/fonts
cp docs/assets/pixel/briefs.mjs /tmp/folio-pixel/briefs/make.mjs
# 갈무리 글꼴: https://github.com/quiple/galmuri/releases 에서 Galmuri11.ttf · Galmuri11-Bold.ttf · Galmuri9.ttf · Galmuri14.ttf 를 fonts/ 에
cd /tmp/folio-pixel && node briefs/make.mjs
export PX_PORT=8871 && node $S/scripts/serve.mjs --port $PX_PORT --detach   # 이 폴더를 띄울 로컬 서버
for f in banner agents inbox layers flow chart; do
  node $S/scripts/refkit.mjs plan --brief briefs/$f.json --out plan-$f.json
  node $S/scripts/shot.mjs "index.html?fig=$f" --hud --scale 2 --out shots/$f.png
done
```

숫자를 바꿀 때는 `main.js`의 `drawChart` 안 `rows`를 고친다 (값의 출처: `bench/results/locomo-2026-12-21.json`).

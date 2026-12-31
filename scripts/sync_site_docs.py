#!/usr/bin/env python3
"""저장소의 문서(docs/ 등)를 공개 화면 /docs 가 읽는 파일로 옮긴다.

원본은 저장소의 .md 한 벌뿐이다. 웹 이미지는 web/ 폴더만으로 빌드하므로 글과 그림을 그 안에 복사해 둔다.
    python3 scripts/sync_site_docs.py          # 다시 만든다 (make site-docs)
    python3 scripts/sync_site_docs.py --check  # 커밋된 것이 원본과 같은지만 본다 (make check, CI)

옮기면서 바꾸는 것: 문서끼리의 링크 → /docs/<이름>, 그 밖의 저장소 파일 → GitHub 주소,
그림 → /docs/assets/, GitHub 전용 문법(알림 상자, <img>) → 보통 마크다운,
벤치마크 그림 → 결과 숫자를 담은 ```benchmark 상자 (화면이 그래프로 그린다).
"""

from __future__ import annotations

import json
import posixpath
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "src" / "content" / "docs.gen.ts"
ASSETS = ROOT / "web" / "public" / "docs" / "assets"
GITHUB = "https://github.com/KMGeon/Folio/blob/main/"
# 화면 주소(/docs/<이름>) → 원본. 메뉴에 나오는 순서와 묶음은 web/src/lib/site/docs.ts 가 정한다.
PAGES = {
    "introduction": "docs/guide/introduction.md",
    "agent-install": "docs/guide/agent-install.md",
    "quickstart": "docs/guide/quickstart.md",
    "integrations": "docs/guide/integrations.md",
    "faq": "docs/guide/faq.md",
    "glossary": "docs/guide/glossary.md",
    "how-it-works": "docs/guide/how-it-works.md",
    "memory-layers": "docs/guide/memory-layers.md",
    "dream": "docs/guide/dream.md",
    "search": "docs/guide/search.md",
    "brief": "docs/guide/brief.md",
    "profiles": "docs/guide/profiles.md",
    "add-memory": "docs/guide/add-memory.md",
    "search-memory": "docs/guide/search-memory.md",
    "update-memory": "docs/guide/update-memory.md",
    "delete-memory": "docs/guide/delete-memory.md",
    "cookbook-chatbot": "docs/guide/cookbook-chatbot.md",
    "cookbook-daily-script": "docs/guide/cookbook-daily-script.md",
    "cookbook-two-agents": "docs/guide/cookbook-two-agents.md",
    "cookbook-two-computers": "docs/guide/cookbook-two-computers.md",
    "cookbook-import-notes": "docs/guide/cookbook-import-notes.md",
    "claude-code": "docs/guide/claude-code.md",
    "codex": "docs/guide/codex.md",
    "antigravity": "docs/guide/antigravity.md",
    "mcp": "docs/guide/mcp.md",
    "cli": "docs/guide/cli.md",
    "usage": "docs/guide/usage.md",
    "inbox": "docs/guide/inbox.md",
    "inbox-webhook": "docs/guide/inbox-webhook.md",
    "hermes": "integrations/hermes/README.md",
    "selfhost": "selfhost/README.md",
    "ai-models": "docs/guide/ai-models.md",
    "configuration": "docs/guide/configuration.md",
    "accounts": "docs/guide/accounts.md",
    "security": "docs/guide/security.md",
    "troubleshooting": "docs/guide/troubleshooting.md",
    "changelog": "CHANGELOG.md",
    "plugin-changelog": "integrations/CHANGELOG.md",
    "benchmark": "docs/guide/benchmark.md",
}
BY_SOURCE = {source: slug for slug, source in PAGES.items()} | {"docs/README.md": ""}
# GitHub 에서는 그림으로, 화면에서는 그래프로 보일 것: 그림 → 그 그림을 만든 결과 파일
CHARTS = {"docs/assets/benchmark-locomo.png": "bench/results/locomo-2026-12-28.json"}
# 결과 파일의 이름(summarize.py) → 화면에 보일 이름
SYSTEMS = {
    "Hindsight (오픈소스)": "Hindsight",
    "mem0 (오픈소스)": "mem0",
    "Folio (드림+원문 근거)": "Folio 페이지 + 원문 근거",
    "Folio (원문 검색)": "Folio 원문만",
    "Folio (드림 페이지만)": "Folio 페이지만",
}
ALERTS = {"NOTE": "참고", "TIP": "도움말", "IMPORTANT": "중요", "WARNING": "주의", "CAUTION": "주의"}
FENCE = re.compile(r"(^```.*?^```[^\S\n]*$)", re.M | re.S)
HTML_IMAGE = re.compile(r'<p align="center">\s*<img src="([^"]+)" alt="([^"]*)"[^>]*>\s*</p>')
LINK = re.compile(r"(!?)\[((?:[^\[\]]|\[[^\]]*\])*)\]\(([^)\s]+)\)")


def chart(alt: str, results: Path) -> str:
    """결과 파일 → 화면이 그래프로 그릴 상자. 정답률 높은 순."""
    data = json.loads(results.read_text(encoding="utf-8"))
    rows = [
        {
            "system": SYSTEMS[name],
            "accuracy": r["overall"],
            "tokens": r["context_tokens"],
            "seconds": r["search_p50_ms"] / 1000,
        }
        for name, r in sorted(data.items(), key=lambda kv: -kv[1]["overall"])
    ]
    lines = ",\n".join("    " + json.dumps(row, ensure_ascii=False) for row in rows)
    return f'```benchmark\n{{\n  "title": {json.dumps(alt, ensure_ascii=False)},\n  "rows": [\n{lines}\n  ]\n}}\n```'


def convert(source: str, text: str, images: set[str]) -> tuple[str, str]:
    """원본 글 → (제목, 화면용 글). 쓰인 그림의 저장소 경로를 images 에 더한다."""
    title, body = re.match(r"# (.+)\n([\s\S]*)", text).groups()

    def link(m: re.Match) -> str:
        bang, label, target = m.groups()
        if re.match(r"[a-z]+:|#", target):
            return m[0]
        path, _, anchor = target.partition("#")
        repo_path = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
        if not (ROOT / repo_path).exists():
            raise SystemExit(f"{source}: 없는 파일을 가리킵니다: {target}")
        if bang and repo_path in CHARTS:
            return chart(label, ROOT / CHARTS[repo_path])
        if bang:
            images.add(repo_path)
            return f"![{label}](/docs/assets/{posixpath.basename(repo_path)})"
        url = f"/docs/{BY_SOURCE[repo_path]}".rstrip("/") if repo_path in BY_SOURCE else GITHUB + repo_path
        return f"[{label}]({url}{'#' + anchor if anchor else ''})"

    def prose(part: str) -> str:
        part = HTML_IMAGE.sub(r"![\2](\1)", part)
        part = re.sub(r"^> \[!([A-Z]+)\]\n> ", lambda m: f"> **{ALERTS[m[1]]}**: ", part, flags=re.M)
        if posixpath.basename(source) == "CHANGELOG.md":
            part = re.sub(r"^## \[다음 버전\][\s\S]*?(?=^## )", "", part, flags=re.M)
            part = re.sub(r"^## \[(.+?)\]", r"## \1", part, flags=re.M)
        return LINK.sub(link, part)

    # 코드 상자 안은 그대로 둔다 (split 의 홀수 번째가 코드 상자).
    parts = FENCE.split(body)
    return title.strip(), "".join(p if i % 2 else prose(p) for i, p in enumerate(parts)).strip() + "\n"


def build() -> dict[Path, bytes]:
    """만들어질 파일 전부: 경로 → 내용."""
    images: set[str] = set()
    pages = {}
    for slug, source in PAGES.items():
        title, body = convert(source, (ROOT / source).read_text(encoding="utf-8"), images)
        pages[slug] = {"title": title, "source": source, "body": body}
    code = (
        "// 손으로 고치지 않는다. 원본은 저장소의 .md 이고, 저장소 루트에서 `make site-docs`로 다시 만든다.\n"
        f"export const DOC_PAGES = {json.dumps(pages, ensure_ascii=False, indent=2)} as const;\n"
    )
    files = {OUT: code.encode()}
    for image in sorted(images):
        files[ASSETS / posixpath.basename(image)] = (ROOT / image).read_bytes()
    return files


def main(argv: list[str]) -> int:
    files = build()
    extra = [p for p in ASSETS.glob("*") if p not in files]
    if "--check" in argv:
        stale = [p for p, data in files.items() if not p.is_file() or p.read_bytes() != data] + extra
        for p in stale:
            print(f"원본 문서와 다릅니다: {p.relative_to(ROOT)}")
        if stale:
            print("make site-docs 뒤 함께 커밋하세요.")
        return 1 if stale else 0
    for p in extra:
        p.unlink()
    for p, data in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    print(f"문서 {len(PAGES)}개, 그림 {len(files) - 1}개")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

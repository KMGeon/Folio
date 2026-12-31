#!/usr/bin/env bash
# 새 컴퓨터에 Claude Code 와 Codex 를 공식 설치 방법으로 깐다. 설치 안내문 시험(install_guide.py)이 쓴다.
set -euo pipefail
curl -fsSL https://claude.ai/install.sh | bash
curl -fsSL https://chatgpt.com/codex/install.sh | CODEX_NON_INTERACTIVE=1 sh # 없으면 끝에 "Start Codex now?"를 묻고 기다린다
export PATH="$HOME/.local/bin:$PATH"
claude --version
codex --version

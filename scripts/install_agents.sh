#!/usr/bin/env bash
# 새 컴퓨터에 Claude Code 와 Codex 를 공식 설치 방법으로 깐다. 설치 안내문 시험(install_guide.py)이 쓴다.
set -euo pipefail
curl -fsSL https://claude.ai/install.sh | bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
claude --version
codex --version

#!/usr/bin/env bash
# mem0 가 공개한 측정 도구를 받고, Folio 연결부(folio_client.py)와 작은 수정(memory-benchmarks.patch)을 넣는다.
#   bench/mem0-bench/setup.sh            # ~/memory-benchmarks 에 받는다. 다른 곳은 MEM0_BENCH_DIR 로 정한다
# 다시 돌리면 연결부만 새로 넣는다. 결과와 시험지는 건드리지 않는다.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DIR="${MEM0_BENCH_DIR:-$HOME/memory-benchmarks}"
COMMIT=4b61c5d31b9c668a12b4f5e78064248a02c82d2b
if [[ ! -d "$DIR" ]]; then
  git clone -q https://github.com/mem0ai/memory-benchmarks "$DIR"
  git -C "$DIR" checkout -q "$COMMIT"
fi
if git -C "$DIR" apply --check "$HERE/memory-benchmarks.patch" 2>/dev/null; then
  git -C "$DIR" apply "$HERE/memory-benchmarks.patch"
elif ! git -C "$DIR" apply --check -R "$HERE/memory-benchmarks.patch" 2>/dev/null; then
  echo "수정본을 넣을 수 없습니다: $DIR 이 $COMMIT 인지 확인해 주세요"; exit 1
fi
cp "$HERE/folio_client.py" "$DIR/benchmarks/common/folio_client.py"
[[ -d "$DIR/.venv" ]] || uv venv -q -p 3.12 "$DIR/.venv"
uv pip install -q -p "$DIR/.venv" -r "$DIR/requirements.txt" python-dateutil datasets
echo "준비됨: $DIR"

#!/usr/bin/env bash
# 설치 묶음 folio-selfhost.tar.gz 를 만든다: selfhost/ 의 커밋된 파일 + VERSION. 릴리스 워크플로가 쓴다.
#   scripts/bundle.sh 0.3.0 dist
set -euo pipefail
version=${1:?version} out=${2:?output folder}
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "bundle: bad version $version" >&2; exit 1; }
cd "$(dirname "$0")/.."
mkdir -p "$out"
git archive --format=tar --prefix=folio/ --add-virtual-file="folio/VERSION:$version" HEAD:selfhost | gzip -n > "$out/folio-selfhost.tar.gz"
echo "$out/folio-selfhost.tar.gz"

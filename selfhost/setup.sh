#!/usr/bin/env bash
# Folio 설치·업데이트. 여러 번 돌려도 된다: .env 가 있으면 그대로 쓰고 다시 빌드해 띄운다.
#   ./setup.sh                              이 컴퓨터에서만 (http://localhost:8080)
#   ./setup.sh http://192.168.0.10:8080     집 안 다른 기기에서도
#   ./setup.sh https://folio.example.com    인터넷에서 (도메인이 이 서버를 가리키고 80·443이 열려 있어야 한다)
set -euo pipefail
cd "$(dirname "$0")"
umask 077

die() { echo "setup: $*" >&2; exit 1; }
command -v docker > /dev/null || die "docker가 필요합니다: https://docs.docker.com/get-docker/"
docker compose version > /dev/null 2>&1 || die "docker compose(v2)가 필요합니다"
docker info > /dev/null 2>&1 || die "docker가 꺼져 있거나 권한이 없습니다"
command -v openssl > /dev/null || die "openssl이 필요합니다"

value() { sed -n "s/^$1=//p" .env | tail -1; }

if [ -f .env ]; then
  [ $# -eq 0 ] || [ "${1%/}" = "$(value FOLIO_PUBLIC_URL)" ] || die "주소는 이미 $(value FOLIO_PUBLIC_URL) 입니다. 바꾸려면 README의 '주소 바꾸기'를 보세요"
else
  # DB 가 이미 있는데 .env 만 없으면, 새 비밀번호로는 그 DB 를 열 수 없다
  docker volume inspect folio_db > /dev/null 2>&1 && die "이전 설치의 DB(도커 볼륨 folio_db)가 있는데 .env가 없습니다. 그때의 .env를 selfhost/에 돌려놓으세요"
  url=${1:-http://localhost:8080}
  url=${url%/}
  [[ $url =~ ^(https?)://([A-Za-z0-9.-]+)(:([0-9]+))?$ ]] || die "주소 모양이 아닙니다: $url (예: https://folio.example.com)"
  scheme=${BASH_REMATCH[1]} host=${BASH_REMATCH[2]} port=${BASH_REMATCH[4]}
  files=compose.yaml
  if [ "$scheme" = https ]; then
    [ -z "$port" ] || die "https는 443 포트만 됩니다"
    files=compose.yaml:compose.https.yaml site=$host http=80
  else
    site=:80 http=${port:-80}
    [ "$http" != 80 ] || url=http://$host # 브라우저는 기본 포트를 빼고 보낸다. 남겨 두면 주소가 달라 보여 로그인이 막힌다
    case $host in localhost | 127.0.0.1) http=127.0.0.1:$http ;; esac
  fi
  zone=$(readlink /etc/localtime 2> /dev/null | sed -n 's#.*/zoneinfo/##p') || zone= # 링크가 아닌 리눅스도 있다
  [ -n "$zone" ] || zone=$(cat /etc/timezone 2> /dev/null || true)
  secret() { openssl rand -hex 32; }
  cat > .env.new << EOF
# setup.sh 가 만들었다. 비밀값이 들어 있으니 남에게 보이거나 git에 올리지 않는다.
# 이 파일을 잃으면 DB와 저장한 AI 키를 열 수 없다. 백업에 꼭 넣는다.
COMPOSE_FILE=$files
FOLIO_PUBLIC_URL=$url
FOLIO_SITE_ADDRESS=$site
FOLIO_HTTP_PORT=$http
# 화면의 시각과 하루의 경계
FOLIO_TIMEZONE=${zone:-UTC}
# 기억을 쓰는 말 (예: English). 화면은 아직 한국어뿐이다
FOLIO_LANGUAGE=한국어
# 에이전트가 주인을 부르는 이름
FOLIO_OWNER_NAME=사용자님

# 첫 관리자를 만들 때 한 번 묻는 코드
FOLIO_SETUP_CODE=$(secret)
POSTGRES_PASSWORD=$(secret)
SERVER_DB_PASSWORD=$(secret)
MEMORY_DB_PASSWORD=$(secret)
MEMORY_SERVICE_KEY=$(secret)
# 설정 화면에서 넣은 AI 키를 잠그는 열쇠. 바꾸면 키를 다시 넣어야 한다
MEMORY_SECRET_KEY=$(secret)

# Google로 로그인하려면 세 줄을 모두 채운다 (비우면 아이디·비밀번호)
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
FOLIO_ALLOWED_EMAILS=
EOF
  mv .env.new .env
fi

echo "이미지를 만들고 띄웁니다. 처음에는 몇 분 걸립니다."
docker compose up -d --build --remove-orphans --wait || {
  docker compose ps -a
  die "뜨지 않은 서비스가 있습니다. 기록: (cd selfhost && docker compose logs --tail 50)"
}

url=$(value FOLIO_PUBLIC_URL)
echo
echo "Folio가 떴습니다: $url"
if docker compose exec -T server python -c "import json,sys,urllib.request as u; sys.exit(0 if json.load(u.urlopen('http://127.0.0.1:8000/api/auth/methods'))['setup_required'] else 1)"; then
  echo "설치 코드: $(value FOLIO_SETUP_CODE)"
  echo "주소를 열어 이 코드로 관리자 계정을 만드세요. 그다음 관리 > 설정에서 AI 키를 넣습니다."
fi

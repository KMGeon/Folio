# 보안 정책

## 지원하는 버전

가장 최근 릴리스만 고칩니다. 먼저 [업데이트](selfhost/README.md#업데이트)해 주세요.

## 취약점 알리기

공개 이슈에 쓰지 말고 GitHub 의 **Security → Report a vulnerability**(비공개 제보)를 써 주세요.
받은 뒤 7일 안에 답합니다.

## 이 저장소가 지키는 것

| 항목 | 방법 |
|---|---|
| 비밀값 | 저장소에는 없다. `selfhost/setup.sh`가 설치할 때 무작위로 만들어 그 컴퓨터의 `.env`(권한 600)에만 둔다. AI 키는 암호화해 DB에 둔다 |
| 공개 저장소 검사 | 커밋 훅과 CI 의 `scripts/check_public.py`(IP·이메일·비밀값 모양)와 gitleaks(훅은 커밋할 내용, CI 는 기록 전체), GitHub 비밀값 검사 + push 차단 |
| CI | 비밀값을 쓰지 않는다. 릴리스는 `v*` 태그에서 GitHub가 그때만 주는 토큰으로 이미지를 올린다. 외부 액션은 커밋 SHA 로 고정 |
| 바깥 문 | 공개되는 것은 Caddy 하나. server 만 바깥 요청을 받고 memory·DB 는 내부망에만 있다 |
| 인증 | 사람은 아이디·비밀번호(Argon2id)나 Google 로그인(PKCE, 쿠키 HttpOnly·SameSite=Lax, https면 Secure, 상태 변경은 Origin 확인), 에이전트는 토큰(해시만 저장), server→memory 는 서비스 키 |
| DB | 서비스마다 DB 계정·스키마를 나누고 서로의 스키마에는 권한이 없다 |

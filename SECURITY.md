# 보안 정책

## 취약점 알리기

공개 이슈에 쓰지 말고 GitHub 의 **Security → Report a vulnerability**(비공개 제보)를 써 주세요.
받은 뒤 7일 안에 답합니다.

## 이 저장소가 지키는 것

| 항목 | 방법 |
|---|---|
| 비밀값 | 저장소에는 1Password 참조(`env/prod/*.env.op`)만. 실제 값은 배포 때만 채워 서버에 권한 600 으로 둔다 |
| 공개 저장소 검사 | 커밋 훅과 CI 의 `scripts/check_public.py`(IP·이메일·비밀값 모양), CI 의 gitleaks(기록 전체), GitHub 비밀값 검사 + push 차단 |
| CI | 시험 단계에는 비밀값이 없다. 배포는 GitHub Environment `production`(main 만)에서만, 외부 액션은 커밋 SHA 로 고정 |
| 바깥 문 | 공개되는 것은 Caddy 443 하나. server 만 바깥 요청을 받고 memory·DB 는 내부망에만 있다 |
| 인증 | 사람은 Google 로그인(PKCE, 쿠키 HttpOnly·Secure·SameSite=Lax, 상태 변경은 Origin 확인), 에이전트는 토큰(해시만 저장), server→memory 는 서비스 키 |
| DB | 서비스마다 DB 계정·스키마를 나누고 서로의 스키마에는 권한이 없다 |

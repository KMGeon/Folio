# folio-server 이미지. 빌드 맥락은 저장소 루트다 (memory/sdk 를 경로 의존으로 쓴다):
#   docker build -f server/Dockerfile .
# 빌드 인자·비밀값은 없다. 값은 실행할 때 환경 변수로만 받는다.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/app/.venv PATH=/app/.venv/bin:$PATH
# server/pyproject.toml 의 경로 의존 ../memory/sdk 가 그대로 풀리게 저장소 모양을 따른다.
WORKDIR /src/server
COPY memory/sdk /src/memory/sdk
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --frozen --no-dev --no-editable --no-install-project
COPY server/src ./src
COPY server/scripts ./scripts
RUN uv sync --frozen --no-dev --no-editable \
 && useradd --system --uid 10001 --no-create-home folio
USER folio
WORKDIR /app
EXPOSE 8000
# 배포는 copy를 바꾸기 전에 `folio-server migrate`를 한 번 돌린다 (같은 이미지, 일회용 컨테이너).
CMD ["uvicorn", "folio_server.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]

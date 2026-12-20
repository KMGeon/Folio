# folio-memory 서버 이미지 (memory/ 폴더가 빌드 맥락)
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY sdk sdk
COPY pyproject.toml ./
COPY src src
RUN uv pip install --system --no-cache ./sdk . \
 && useradd --system --uid 10002 folio
USER folio
EXPOSE 8000
CMD ["uvicorn", "folio_memory_server.api.app:app", "--host", "0.0.0.0", "--port", "8000"]

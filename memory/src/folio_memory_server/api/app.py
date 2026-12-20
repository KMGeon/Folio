"""예전 경로 호환: uvicorn folio_memory_server.api.app:app (Dockerfile·compose가 쓴다)."""

from folio_memory_server.main import app, create_app

__all__ = ["app", "create_app"]

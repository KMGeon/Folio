"""전에 설치한 서버가 이 경로로 뜬다. 새 설치는 folio_memory_server.main:app을 쓴다."""

from folio_memory_server.main import app, create_app

__all__ = ["app", "create_app"]

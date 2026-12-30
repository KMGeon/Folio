"""folio-memory 클라이언트. 표준 라이브러리만 쓴다.

from folio_memory import MemoryClient, InboxClient
mem = MemoryClient()                      # FOLIO_MEMORY_URL / FOLIO_MEMORY_API_KEY / FOLIO_MEMORY_AGENT 또는 설정 파일
mem.remember("배포는 docker compose로 한다", repo="folio-ai")
for hit in mem.recall("배포 방법", repo="folio-ai"):
    print(hit.score, hit.text)
box = InboxClient()                       # FOLIO_MEMORY_SERVER_URL 또는 설정 파일의 server_url
for letter in box.unread().messages:
    print(letter["from_agent"], letter["body"])
"""

from ._version import __version__
from .client import FolioMemoryError, Hit, MemoryClient
from .config import Config, load_config
from .inbox import InboxClient, InboxNotConfigured

__all__ = ["MemoryClient", "InboxClient", "InboxNotConfigured", "Hit", "FolioMemoryError", "Config", "load_config", "__version__"]

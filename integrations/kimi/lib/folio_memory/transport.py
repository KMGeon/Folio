"""HTTP 한 층 (urllib). memory 주소와 server 주소가 같은 방식으로 부른다."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from ._version import __version__

USER_AGENT = f"folio-memory-sdk/{__version__}"
MAX_DETAIL_CHARS = 500


class FolioMemoryError(RuntimeError):
    """서버가 거절했거나(status = HTTP 코드) 닿지 않았다(status = 0)."""

    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message


def call_json(
    base_url: str,
    method: str,
    path: str,
    *,
    api_key: str | None,
    timeout: float,
    body: dict | None = None,
    query: dict | None = None,
) -> Any:
    url = base_url + path
    if query:
        q = {k: v for k, v in query.items() if v is not None}
        if q:
            url += "?" + urllib.parse.urlencode(q)
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": USER_AGENT}
    if api_key:
        headers["X-API-Key"] = api_key
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(detail).get("detail", detail)
        except (ValueError, AttributeError):
            pass
        detail = str(detail)
        raise FolioMemoryError(e.code, detail[:MAX_DETAIL_CHARS] + (" …" if len(detail) > MAX_DETAIL_CHARS else "")) from None
    except urllib.error.URLError as e:
        raise FolioMemoryError(0, f"cannot reach {base_url}: {e.reason}") from None
    except (TimeoutError, OSError) as e:  # 읽는 중 시간 초과·연결 끊김
        raise FolioMemoryError(0, f"no answer from {base_url}: {type(e).__name__}") from None
    except ValueError:
        raise FolioMemoryError(0, f"answer from {base_url} is not JSON") from None

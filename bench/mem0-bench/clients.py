"""--backend 이름으로 연결부를 고른다."""

from benchmarks.common.folio_client import FolioClient
from benchmarks.common.mem0_oss_client import Mem0OssClient

CLIENTS = {"folio": FolioClient, "mem0-oss": Mem0OssClient}

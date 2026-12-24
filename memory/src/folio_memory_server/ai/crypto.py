"""AI 회사 키 암호화 (AES-256-GCM). 열쇠(MEMORY_SECRET_KEY)는 DB가 아니라 서버 환경 변수에만 있다."""

from __future__ import annotations

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

VERSION = "v1"


class CannotOpen(ValueError):
    """열쇠가 바뀌었거나 저장된 값이 상했다."""


def _cipher(secret: str) -> AESGCM:
    return AESGCM(HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"folio-memory ai keys v1").derive(secret.encode()))


def seal(secret: str, provider: str, key: str) -> str:
    nonce = os.urandom(12)
    # 회사 이름을 함께 묶는다: DB에서 줄을 바꿔치기해 한 회사의 키를 다른 회사로 보내게 할 수 없다
    return f"{VERSION}:" + base64.b64encode(nonce + _cipher(secret).encrypt(nonce, key.encode(), provider.encode())).decode()


def open_(secret: str, provider: str, sealed: str) -> str:
    version, _, data = sealed.partition(":")
    if version != VERSION:
        raise CannotOpen(f"unknown version {version!r}")
    try:
        raw = base64.b64decode(data, validate=True)
        return _cipher(secret).decrypt(raw[:12], raw[12:], provider.encode()).decode()
    except (InvalidTag, ValueError) as e:
        raise CannotOpen("cannot decrypt") from e

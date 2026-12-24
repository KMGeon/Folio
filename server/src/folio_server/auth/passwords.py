"""Password hashing: Argon2id, one way. The database never holds anything a password can be read back from."""

from __future__ import annotations

import asyncio

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

MIN_LENGTH = 12
MAX_LENGTH = 256
# Above OWASP's floor for Argon2id (19 MiB, 2 passes). One lane keeps a sign-in to one core.
_hasher = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=1)
_AT_ONCE = 2  # each check holds 64 MiB, so a burst of sign-ins queues instead of eating the machine


class Passwords:
    def __init__(self) -> None:
        self._slots = asyncio.Semaphore(_AT_ONCE)
        self._nobody: str | None = None

    async def hash(self, password: str) -> str:
        async with self._slots:
            return await asyncio.to_thread(_hasher.hash, password)

    async def verify(self, stored: str | None, password: str) -> bool:
        """False for a wrong password. An unknown account takes as long as a known one, so names cannot be guessed by time."""
        if stored is None:
            if self._nobody is None:
                self._nobody = await self.hash("no account has this password")
            await self._check(self._nobody, password)
            return False
        return await self._check(stored, password)

    async def _check(self, stored: str, password: str) -> bool:
        async with self._slots:
            try:
                return await asyncio.to_thread(_hasher.verify, stored, password)
            except (Argon2Error, InvalidHashError):
                return False

    @staticmethod
    def outdated(stored: str) -> bool:
        return _hasher.check_needs_rehash(stored)

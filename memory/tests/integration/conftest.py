"""통합 테스트: docker compose 스택(가짜 모델)을 실제로 띄워 SDK·CLI·플러그인·저장을 확인한다.

uv run pytest tests/integration      (docker 필요, 약 2분)
"""

from __future__ import annotations

import os
import secrets
import socket
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROJECT = os.environ.get("FM_IT_PROJECT", "fm-it")


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Stack:
    def __init__(self, env_file: Path, port: int, admin_key: str):
        self.env_file, self.port, self.admin_key = env_file, port, admin_key
        self.url = f"http://127.0.0.1:{port}"

    def compose(self, *args, check=True, env=None) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["docker", "compose", "--env-file", str(self.env_file), "-p", PROJECT, "-f", str(ROOT / "docker-compose.yml"), *args],
            capture_output=True,
            text=True,
            check=check,
            env={**os.environ, **(env or {})},
            cwd=ROOT,
        )

    def sql(self, q: str) -> str:
        return subprocess.run(
            [
                "docker",
                "exec",
                "-e",
                "PGOPTIONS=-c search_path=memory,public",
                f"{PROJECT}-postgres-1",
                "psql",
                "-U",
                "folio_memory",
                "-d",
                "folio_memory",
                "-At",
                "-F",
                "|",
                "-c",
                q,
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    def server(self, *args) -> subprocess.CompletedProcess:
        return subprocess.run(["docker", "exec", f"{PROJECT}-server-1", *args], capture_output=True, text=True)

    def wait_healthy(self, timeout=120):
        import urllib.request

        t = time.time()
        while time.time() - t < timeout:
            try:
                with urllib.request.urlopen(self.url + "/health", timeout=2) as r:
                    if r.status == 200:
                        return
            except OSError:
                time.sleep(1)
        raise TimeoutError("server not healthy")

    def wait_jobs(self, timeout=60):
        t = time.time()
        while time.time() - t < timeout:
            if self.sql("select count(*) from memory_jobs where status in ('queued','running')") == "0":
                return
            time.sleep(1)
        raise TimeoutError(self.sql("select kind, status, last_error from memory_jobs where status <> 'done'"))


@pytest.fixture(scope="session")
def stack(tmp_path_factory):
    d = tmp_path_factory.mktemp("stack")
    port, admin = _free_port(), secrets.token_hex(24)
    env_file = d / "stack.env"
    env_file.write_text(
        "\n".join(
            [
                f"MEMORY_DB_PASSWORD={secrets.token_hex(16)}",
                f"MEMORY_ADMIN_KEY={admin}",
                f"MEMORY_PORT={port}",
                "MEMORY_FAKE_MODELS=1",
                "MEMORY_EXTRACT_QUIET_SECONDS=1",
                "MEMORY_DREAM_DELAY_SECONDS=1",
                "MEMORY_DREAM_NOTES_DELAY_SECONDS=1",
                "MEMORY_DEFAULT_ACCOUNT=it",
            ]
        )
        + "\n"
    )
    env_file.chmod(0o600)
    s = Stack(env_file, port, admin)
    s.compose("down", "-v", check=False)
    up = s.compose("up", "-d", "--build", check=False)
    assert up.returncode == 0, up.stderr[-3000:]
    s.wait_healthy()
    yield s
    if not os.environ.get("FM_IT_KEEP"):
        s.compose("down", "-v", check=False)


@pytest.fixture
def client(stack):
    from folio_memory import MemoryClient

    return MemoryClient(url=stack.url, api_key=stack.admin_key)  # allow-secret


@pytest.fixture
def cli_env(stack, tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}  # 진짜 유저 CLAUDE.md를 보지 않게
    return {
        **env,
        "HOME": str(tmp_path / "home"),
        "FOLIO_MEMORY_URL": stack.url,
        "FOLIO_MEMORY_API_KEY": stack.admin_key,
        "FOLIO_MEMORY_STATE_DIR": str(tmp_path / "state"),
        "FOLIO_MEMORY_CONFIG": str(tmp_path / "cfg.json"),
    }

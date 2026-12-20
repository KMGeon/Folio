"""Webhook delivery for the agent inbox: Standard Webhooks signatures and a guard on where we post.

A delivery is `POST <url>` with `{"type": "folio.inbox.message", "message": {...}}` and the
headers `webhook-id`, `webhook-timestamp`, `webhook-signature: v1,<base64 HMAC-SHA256>` over
`"<id>.<timestamp>.<body>"`, keyed by the base64 part of the agent's `whsec_` secret
(https://www.standardwebhooks.com). Hermes' webhook adapter checks exactly this.
"""

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import socket
import time
from dataclasses import asdict, dataclass
from urllib.parse import urlsplit

import httpx

from folio_server.inbox.repo import Message, Webhook

logger = logging.getLogger(__name__)

TIMEOUT = 5.0
EVENT_TYPE = "folio.inbox.message"
TEST_TYPE = "folio.inbox.test"

# Tailscale hands out addresses from the shared range; agents at home (Hermes on the Mac mini)
# are reached there, so that range is allowed even though it is not public.
_TAILNET = ipaddress.ip_network("100.64.0.0/10")


class BadWebhookUrl(ValueError):
    """The address is not one folio will post to. The message is for the user, in Korean."""


@dataclass(frozen=True)
class Delivery:
    ok: bool
    status: int | None
    detail: str


def new_secret() -> str:
    return "whsec_" + base64.b64encode(secrets.token_bytes(32)).decode()


def sign(secret: str, msg_id: str, timestamp: str, body: bytes) -> str:
    key = base64.b64decode(secret.removeprefix("whsec_"))
    mac = hmac.new(key, f"{msg_id}.{timestamp}.".encode() + body, hashlib.sha256).digest()
    return "v1," + base64.b64encode(mac).decode()


_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_V4_COMPAT = ipaddress.ip_network("::/96")


def _embedded_v4(ip: ipaddress.IPv6Address) -> list[ipaddress.IPv4Address]:
    """IPv4 addresses an IPv6 address carries inside it (mapped, 6to4, Teredo, NAT64, compatible)."""
    out = [v for v in (ip.ipv4_mapped, ip.sixtofour) if v is not None]
    if ip.teredo is not None:
        out.append(ip.teredo[1])
    if ip in _NAT64 or ip in _V4_COMPAT:
        out.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return out


def _allowed_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address, allow_tailnet: bool) -> bool:
    if ip.version == 6:
        inner = _embedded_v4(ip)
        if inner:
            return all(_allowed_ip(v, allow_tailnet) for v in inner)
    if ip.version == 4 and ip in _TAILNET:
        return allow_tailnet
    return ip.is_global


def check_url_shape(url: str) -> str:
    """The address, if it could be one: http(s), a host, no user name or password. The scheme is lowercased."""
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or not parts.hostname:
        raise BadWebhookUrl("http:// 또는 https:// 로 시작하는 주소를 넣어 주세요")
    if parts.username or parts.password:
        raise BadWebhookUrl("주소에 아이디나 비밀번호를 넣지 말아 주세요")
    url = parts._replace(scheme=scheme).geturl()
    if len(url) > 500:
        raise BadWebhookUrl("주소가 너무 깁니다")
    return url


async def resolve_target(url: str, allow_tailnet: bool) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """The one address folio will connect to, after refusing any that leads inside folio's own server.

    Runs before every post, not only when the address is saved, and the post then goes to this
    very address: a name that points elsewhere between the check and the connection cannot
    redirect it. Tailscale addresses reach the owner's home machines, so only admins get them.
    """
    host = urlsplit(url).hostname or ""
    try:
        ips = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except socket.gaierror:
            raise BadWebhookUrl("주소의 이름을 찾을 수 없습니다") from None
        ips = [ipaddress.ip_address(str(info[4][0]).split("%")[0]) for info in infos]
    if not ips or not all(_allowed_ip(ip, allow_tailnet) for ip in ips):
        hint = "공개 주소나 Tailscale 주소(100.x)를" if allow_tailnet else "공개 주소를"
        raise BadWebhookUrl(f"서버 내부 주소로는 보낼 수 없습니다. {hint} 넣어 주세요")
    return ips[0]


async def check_url_target(url: str, allow_tailnet: bool) -> None:
    await resolve_target(url, allow_tailnet)


def _pinned(url: str, ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> tuple[str, dict, dict]:
    """The address rewritten to connect to `ip`, with the Host header and TLS name of the original."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    literal = f"[{ip}]" if ip.version == 6 else str(ip)
    netloc = literal + (f":{parts.port}" if parts.port else "")
    host_header = parts.netloc.rpartition("@")[2]
    extensions = {"sni_hostname": host} if parts.scheme == "https" else {}
    return parts._replace(netloc=netloc).geturl(), {"host": host_header}, extensions


def _message_json(message: Message) -> dict:
    return asdict(message)


async def post(http: httpx.AsyncClient, hook: Webhook, kind: str, data: dict, delivery_id: str, allow_tailnet: bool) -> Delivery:
    try:
        ip = await resolve_target(hook.url, allow_tailnet)
    except BadWebhookUrl as e:
        return Delivery(False, None, str(e))
    target, host_header, extensions = _pinned(hook.url, ip)
    body = json.dumps({"type": kind, **data}, ensure_ascii=False, separators=(",", ":")).encode()
    timestamp = str(int(time.time()))
    headers = {
        "content-type": "application/json",
        "user-agent": "folio-inbox/1",
        "webhook-id": delivery_id,
        "webhook-timestamp": timestamp,
        "webhook-signature": sign(hook.secret, delivery_id, timestamp, body),
        **host_header,
    }
    try:
        resp = await http.post(target, content=body, headers=headers, timeout=TIMEOUT, follow_redirects=False, extensions=extensions)
    except httpx.TimeoutException:
        return Delivery(False, None, "받는 쪽이 5초 안에 답하지 않았습니다")
    except httpx.RequestError as e:
        return Delivery(False, None, f"받는 쪽에 연결할 수 없습니다 ({type(e).__name__})")
    if 200 <= resp.status_code < 300:
        return Delivery(True, resp.status_code, "받는 쪽이 받았습니다")
    return Delivery(False, resp.status_code, f"받는 쪽이 {resp.status_code}로 답했습니다")


async def deliver(http: httpx.AsyncClient, store, account_id: str, message: Message, allow_tailnet: bool) -> Delivery | None:
    """Pushes one letter to its receiver's webhook, if it has one. Delivered means read.

    Never raises: the letter is already in the inbox, so a failed push only leaves it unread,
    and the receiver still gets it by pulling or by the search badge.
    """
    try:
        hook = await store.webhook(account_id, message.to_agent)
        if hook is None:
            return None
        result = await post(
            http,
            hook,
            EVENT_TYPE,
            {"message": _message_json(message)},
            f"folio-msg-{message.id}",
            allow_tailnet,
        )
        if result.ok:
            await store.mark_one_read(account_id, message.id, "webhook")
        await store.record_delivery(account_id, message.to_agent, result.status)
        if not result.ok:
            logger.warning("inbox_webhook_failed agent=%s status=%s", message.to_agent, result.status)
        return result
    except Exception:  # noqa: BLE001 - see docstring
        logger.exception("inbox_webhook_error")
        return None


async def send_test(http: httpx.AsyncClient, hook: Webhook, allow_tailnet: bool) -> Delivery:
    return await post(
        http,
        hook,
        TEST_TYPE,
        {"message": {"from_agent": "me", "to_agent": hook.agent, "body": "folio 우편함 시험 편지입니다."}},
        f"folio-test-{secrets.token_hex(8)}",
        allow_tailnet,
    )

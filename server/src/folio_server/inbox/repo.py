"""app.inbox_* tables behind the agent inbox: letters, each agent's webhook and its directory line."""

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.dialects.postgresql import insert as pg_insert

from folio_server.agents import service as agents
from folio_server.auth import service as auth
from folio_server.auth.tokens import SCOPE_MEMORY
from folio_server.db.engine import Database
from folio_server.db.models import InboxAgentProfile, InboxMessage, InboxRelease, InboxWebhook
from folio_server.shared.rows import obj_dict

UNREAD_CAP = 100  # the search badge counts up to here; more reads as "100+"


@dataclass(frozen=True)
class Message:
    id: int
    from_agent: str
    to_agent: str
    body: str
    payload: dict
    created_at: str
    read_at: str | None
    read_via: str | None


@dataclass(frozen=True)
class Webhook:
    agent: str
    url: str
    created_at: str
    last_status: int | None
    last_delivered_at: str | None
    secret: str = field(default="", repr=False)


@dataclass(frozen=True)
class AgentName:
    """A row of the account's agent table, with the live tokens pinned to its name."""

    name: str
    retired: bool
    tool: str | None
    last_seen_at: str | None
    last_token: str | None
    token_count: int
    last_used_at: str | None


@dataclass(frozen=True)
class Profile:
    """An agent's line in the directory: what to hand it, and how it said it receives letters."""

    agent: str
    role: str
    receives: str | None
    updated_at: str
    updated_by: str
    version: str | None = None
    handoff_version: int | None = None
    checked_at: str | None = None
    check_ok: bool | None = None
    check_detail: str | None = None


@dataclass(frozen=True)
class Release:
    """The versions every agent of the account should run (one row per account)."""

    plugin_version: str
    handoff_version: int
    released_at: str
    released_by: str


def _message(m: InboxMessage) -> Message:
    row = obj_dict(m)
    return Message(
        id=int(row["id"]),
        from_agent=row["from_agent"],
        to_agent=row["to_agent"],
        body=row["body"],
        payload=row.get("payload") or {},
        created_at=row["created_at"],
        read_at=row.get("read_at"),
        read_via=row.get("read_via"),
    )


def _webhook(h: InboxWebhook, with_secret: bool = False) -> Webhook:
    row = obj_dict(h)
    return Webhook(
        agent=row["agent"],
        url=row["url"],
        created_at=row["created_at"],
        last_status=row.get("last_status"),
        last_delivered_at=row.get("last_delivered_at"),
        secret=row["secret"] if with_secret else "",
    )


def _profile(pr: InboxAgentProfile) -> Profile:
    row = obj_dict(pr)
    return Profile(
        agent=row["agent"],
        role=row.get("role") or "",
        receives=row.get("receives"),
        updated_at=row["updated_at"],
        updated_by=row["updated_by"],
        version=row.get("version"),
        handoff_version=row.get("handoff_version"),
        checked_at=row.get("checked_at"),
        check_ok=row.get("check_ok"),
        check_detail=row.get("check_detail"),
    )


def _release(r: InboxRelease) -> Release:
    row = obj_dict(r)
    return Release(
        plugin_version=row["plugin_version"],
        handoff_version=row["handoff_version"],
        released_at=row["released_at"],
        released_by=row["released_by"],
    )


class InboxStore:
    def __init__(self, db: Database):
        self._db = db

    # ---------- who can be written to ----------

    async def agents(self, account_id: str) -> list[AgentName]:
        """Every agent of the account by name, switched off ones too."""
        rows, tokens = await asyncio.gather(agents.list_agents(self._db, account_id), auth.agent_tokens(self._db, account_id))
        names = await auth.token_names(self._db, account_id, {a.last_token_id for a in rows if a.last_token_id})
        pinned: dict[str, list[str | None]] = {}
        for t in tokens:
            if SCOPE_MEMORY in t.scopes:
                pinned.setdefault((t.agent or "").strip(), []).append(t.last_used_at)
        return sorted(
            (
                AgentName(
                    name=a.name,
                    retired=a.retired,
                    tool=a.tool,
                    last_seen_at=a.last_seen_at,
                    last_token=names.get(a.last_token_id or ""),
                    token_count=len(pinned.get(a.name, [])),
                    last_used_at=a.last_seen_at or max(filter(None, pinned.get(a.name, [])), default=None),
                )
                for a in rows
            ),
            key=lambda a: a.name,
        )

    async def agent_names(self, account_id: str) -> list[AgentName]:
        """The address book: the agents that can be written to."""
        return [a for a in await self.agents(account_id) if not a.retired]

    # ---------- letters ----------

    async def send(self, account_id: str, from_agent: str, to_agent: str, body: str, payload: dict) -> Message:
        async with self._db.tx() as s:
            m = InboxMessage(account_id=uuid.UUID(account_id), from_agent=from_agent, to_agent=to_agent, body=body, payload=payload)
            s.add(m)
            await s.flush()
            await s.refresh(m)
            return _message(m)

    async def unread(self, account_id: str, agent: str, limit: int) -> list[Message]:
        """Unread letters to `agent`, oldest first. Asks for `limit` rows; pass one more to learn if more wait."""
        async with self._db.tx() as s:
            rows = await s.scalars(select(InboxMessage).where(*_unread(account_id, agent)).order_by(InboxMessage.id).limit(limit))
            return [_message(m) for m in rows]

    async def unread_count(self, account_id: str, agent: str) -> int:
        """Up to UNREAD_CAP: the badge only has to tell none, some, and many apart."""
        async with self._db.tx() as s:
            capped = select(InboxMessage.id).where(*_unread(account_id, agent)).limit(UNREAD_CAP).subquery()
            return int(await s.scalar(select(func.count()).select_from(capped)) or 0)

    async def signal_summary(self, account_id: str, agent: str) -> dict:
        """The inbox signal: unread count (up to UNREAD_CAP) and the newest unread letter's id,
        sender and time. Bodies are never selected, so this path cannot leak letter contents."""
        count = await self.unread_count(account_id, agent)
        async with self._db.tx() as s:
            latest = (
                await s.execute(
                    select(InboxMessage.id, InboxMessage.from_agent, InboxMessage.created_at)
                    .where(*_unread(account_id, agent))
                    .order_by(InboxMessage.id.desc())
                    .limit(1)
                )
            ).first()
        return {
            "count": count,
            "latest_id": int(latest.id) if latest else None,
            "sender": latest.from_agent if latest else None,
            "time": latest.created_at.isoformat() if latest else None,
        }

    async def mark_read(self, account_id: str, agent: str, up_to: int, via: str) -> int:
        """Marks `agent`'s unread letters up to and including `up_to`; returns how many changed."""
        async with self._db.tx() as s:
            rows = await s.execute(
                update(InboxMessage)
                .where(*_unread(account_id, agent), InboxMessage.id <= up_to)
                .values(read_at=func.now(), read_via=via)
                .returning(InboxMessage.id)
            )
            return len(rows.all())

    async def mark_one_read(self, account_id: str, message_id: int, via: str) -> Message | None:
        """One letter of the account, read now unless it already was. None when it is not the account's."""
        mine = and_(InboxMessage.account_id == uuid.UUID(account_id), InboxMessage.id == message_id)
        async with self._db.tx() as s:
            m = await s.scalar(
                update(InboxMessage)
                .where(mine, InboxMessage.read_at.is_(None))
                .values(read_at=func.now(), read_via=via)
                .returning(InboxMessage)
            )
            if m is None:
                m = await s.scalar(select(InboxMessage).where(mine))
            return _message(m) if m else None

    async def recent(self, account_id: str, agent: str | None, before: int | None, limit: int) -> list[Message]:
        """Newest first. `agent` keeps letters from or to it; `before` pages back by number."""
        q = select(InboxMessage).where(InboxMessage.account_id == uuid.UUID(account_id))
        if agent is not None:
            q = q.where(or_(InboxMessage.from_agent == agent, InboxMessage.to_agent == agent))
        if before is not None:
            q = q.where(InboxMessage.id < before)
        async with self._db.tx() as s:
            rows = await s.scalars(q.order_by(InboxMessage.id.desc()).limit(limit))
            return [_message(m) for m in rows]

    async def links(self, account_id: str) -> list[dict]:
        """Who wrote to whom, how often, and when last."""
        async with self._db.tx() as s:
            rows = await s.execute(
                select(
                    InboxMessage.from_agent,
                    InboxMessage.to_agent,
                    func.count().label("n"),
                    func.max(InboxMessage.created_at).label("last_at"),
                )
                .where(InboxMessage.account_id == uuid.UUID(account_id))
                .group_by(InboxMessage.from_agent, InboxMessage.to_agent)
                .order_by(InboxMessage.from_agent, InboxMessage.to_agent)
            )
            return [{"from_agent": r.from_agent, "to_agent": r.to_agent, "count": int(r.n), "last_at": r.last_at.isoformat()} for r in rows]

    async def letters_by_day(self, account_id: str, since: datetime, zone: str) -> list[tuple[str, str, str, int]]:
        """(from, to, day, letters) for each day in `zone` since `since`. Bodies are never read."""
        day = func.to_char(func.timezone(zone, InboxMessage.created_at), "YYYY-MM-DD").label("day")
        async with self._db.tx() as s:
            rows = await s.execute(
                select(InboxMessage.from_agent, InboxMessage.to_agent, day, func.count())
                .where(InboxMessage.account_id == uuid.UUID(account_id), InboxMessage.created_at >= since)
                .group_by(InboxMessage.from_agent, InboxMessage.to_agent, day)
                .order_by(InboxMessage.from_agent, InboxMessage.to_agent, day)
            )
            return [(sender, to, d, int(n)) for sender, to, d, n in rows]

    async def unread_counts(self, account_id: str) -> dict[str, int]:
        async with self._db.tx() as s:
            rows = await s.execute(
                select(InboxMessage.to_agent, func.count())
                .where(InboxMessage.account_id == uuid.UUID(account_id), InboxMessage.read_at.is_(None))
                .group_by(InboxMessage.to_agent)
            )
            return {agent: int(n) for agent, n in rows}

    async def last_read_via(self, account_id: str) -> dict[str, str]:
        """How each agent read its latest read letter: pull, webhook or web."""
        async with self._db.tx() as s:
            rows = await s.execute(
                select(InboxMessage.to_agent, InboxMessage.read_via)
                .ext(distinct_on(InboxMessage.to_agent))
                .where(InboxMessage.account_id == uuid.UUID(account_id), InboxMessage.read_at.is_not(None))
                .order_by(InboxMessage.to_agent, InboxMessage.read_at.desc())
            )
            return {agent: via for agent, via in rows if via}

    # ---------- directory ----------

    async def profiles(self, account_id: str) -> dict[str, Profile]:
        async with self._db.tx() as s:
            rows = await s.scalars(select(InboxAgentProfile).where(InboxAgentProfile.account_id == uuid.UUID(account_id)))
            return {r.agent: _profile(r) for r in rows}

    async def put_profile(self, account_id: str, agent: str, fields: dict, updated_by: str) -> Profile:
        """Sets the given fields (role, receives, and the report fields) of the agent's line; the others stay as they were."""
        values = {"account_id": uuid.UUID(account_id), "agent": agent, **fields, "updated_at": func.now(), "updated_by": updated_by}
        stmt = pg_insert(InboxAgentProfile).values(**values)
        stmt = stmt.on_conflict_do_update(
            index_elements=[InboxAgentProfile.account_id, InboxAgentProfile.agent],
            set_={k: stmt.excluded[k] for k in (*fields, "updated_at", "updated_by")},
        ).returning(InboxAgentProfile)
        async with self._db.tx() as s:
            row = await s.scalar(stmt)
            assert row is not None
            return _profile(row)

    # ---------- release ----------

    async def release(self, account_id: str) -> Release | None:
        async with self._db.tx() as s:
            row = await s.get(InboxRelease, uuid.UUID(account_id))
            return None if row is None else _release(row)

    async def put_release(self, account_id: str, plugin_version: str, handoff_version: int, released_by: str) -> Release:
        """Sets the account's one release row; every press is a new released_at."""
        values = {
            "account_id": uuid.UUID(account_id),
            "plugin_version": plugin_version,
            "handoff_version": handoff_version,
            "released_at": func.now(),
            "released_by": released_by,
        }
        stmt = pg_insert(InboxRelease).values(**values)
        stmt = stmt.on_conflict_do_update(
            index_elements=[InboxRelease.account_id],
            set_={k: stmt.excluded[k] for k in ("plugin_version", "handoff_version", "released_at", "released_by")},
        ).returning(InboxRelease)
        async with self._db.tx() as s:
            row = await s.scalar(stmt)
            assert row is not None
            return _release(row)

    # ---------- webhooks ----------

    async def webhooks(self, account_id: str) -> list[Webhook]:
        """Without their secrets: for showing."""
        async with self._db.tx() as s:
            rows = await s.scalars(
                select(InboxWebhook).where(InboxWebhook.account_id == uuid.UUID(account_id)).order_by(InboxWebhook.agent)
            )
            return [_webhook(h) for h in rows]

    async def webhook(self, account_id: str, agent: str) -> Webhook | None:
        """With its secret: for signing a delivery."""
        async with self._db.tx() as s:
            h = await s.get(InboxWebhook, (uuid.UUID(account_id), agent))
            return _webhook(h, with_secret=True) if h else None

    async def put_webhook(self, account_id: str, agent: str, url: str, secret: str) -> Webhook:
        """Sets the agent's address and a new secret; the old secret stops working."""
        values = {
            "account_id": uuid.UUID(account_id),
            "agent": agent,
            "url": url,
            "secret": secret,
            "created_at": func.now(),
            "last_status": None,
            "last_delivered_at": None,
        }
        stmt = pg_insert(InboxWebhook).values(**values)
        stmt = stmt.on_conflict_do_update(
            index_elements=[InboxWebhook.account_id, InboxWebhook.agent],
            set_={k: stmt.excluded[k] for k in ("url", "secret", "created_at", "last_status", "last_delivered_at")},
        ).returning(InboxWebhook)
        async with self._db.tx() as s:
            row = await s.scalar(stmt)
            assert row is not None
            return _webhook(row)

    async def delete_webhook(self, account_id: str, agent: str) -> bool:
        async with self._db.tx() as s:
            gone = await s.scalar(
                delete(InboxWebhook)
                .where(InboxWebhook.account_id == uuid.UUID(account_id), InboxWebhook.agent == agent)
                .returning(InboxWebhook.agent)
            )
            return gone is not None

    async def record_delivery(self, account_id: str, agent: str, status: int | None) -> None:
        async with self._db.tx() as s:
            await s.execute(
                update(InboxWebhook)
                .where(InboxWebhook.account_id == uuid.UUID(account_id), InboxWebhook.agent == agent)
                .values(last_status=status, last_delivered_at=func.now())
            )


def _unread(account_id: str, agent: str):
    return (InboxMessage.account_id == uuid.UUID(account_id), InboxMessage.to_agent == agent, InboxMessage.read_at.is_(None))

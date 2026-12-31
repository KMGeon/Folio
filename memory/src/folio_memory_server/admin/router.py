"""상태·사용량·통계 (CONTRACTS §3 /stats · /profiles)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from folio_memory_server.admin import checks as checkmod
from folio_memory_server.admin import stats as statmod
from folio_memory_server.admin import usage as usagemod
from folio_memory_server.shared.auth import Principal
from folio_memory_server.shared.deps import admin, principal
from folio_memory_server.shared.state import A

router = APIRouter()


@router.get("/health")
def health():
    n = statmod.chunk_count(A())
    return {"ok": True, "chunks": n, "fake_models": A().settings.fake_models, "llm": A().can_think, "embed": A().can_embed}


@router.get("/api/memory/checks")
def checks(_: Principal = Depends(admin)):
    return checkmod.checks(A())


@router.get("/api/memory/usage")
def usage(days: int = 30, p: Principal = Depends(principal)):
    return usagemod.usage(A(), p.account, days, p.profile)


@router.get("/api/memory/usage/agents")
def usage_agents(days: int = Query(30, ge=1, le=366), p: Principal = Depends(principal)):
    return usagemod.agents(A(), p.account, days, p.profile)


@router.get("/api/memory/stats")
def stats(p: Principal = Depends(principal)):
    return statmod.stats(A(), p.account, p.profile)


@router.get("/api/memory/profiles")
def profiles(p: Principal = Depends(principal)):
    return {"profiles": statmod.profiles(A(), p.account, p.profile)}

"use client";

import { Button } from "@astryxdesign/core/Button";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import type { ReactNode } from "react";

import { apiFetch, isSignedOut } from "@/lib/api/client";
import { CARD } from "@/components/landing/parts";
import { cn } from "@/lib/utils";

const EVERY_MS = 30_000;

type Light = "ok" | "bad" | "unknown";
const DOT: Record<Light, string> = { ok: "bg-olive", bad: "bg-danger", unknown: "bg-fg-faint" };

const clock = new Intl.DateTimeFormat("ko-KR", { hour: "numeric", minute: "2-digit", second: "2-digit" });

/**
 * Whether this very server answers right now, asked from the visitor's browser every
 * 30 seconds. No past record is kept anywhere, so none is shown. The memory engine only
 * answers signed-in visitors, so for others its state is not known.
 */
export function StatusView() {
  const server = useQuery({
    queryKey: ["status", "server"],
    queryFn: () => apiFetch<{ version: string }>("/api/health"),
    refetchInterval: EVERY_MS,
    retry: false,
  });
  const memory = useQuery({
    queryKey: ["status", "memory"],
    queryFn: () => apiFetch<{ ok: boolean }>("/memory/health"),
    // Signed out stays signed out: no need to keep asking.
    refetchInterval: (query) => (isSignedOut(query.state.error) ? false : EVERY_MS),
    retry: false,
  });

  const serverLight: Light = server.isPending ? "unknown" : server.isError ? "bad" : "ok";
  const signedOut = isSignedOut(memory.error);
  const memoryLight: Light =
    memory.isPending || signedOut || serverLight === "bad" ? "unknown" : memory.isError || !memory.data?.ok ? "bad" : "ok";

  const anyBad = serverLight === "bad" || memoryLight === "bad";
  const headline =
    server.isPending || memory.isPending
      ? "확인하고 있습니다"
      : anyBad
        ? "답하지 않는 곳이 있습니다"
        : signedOut
          ? "서버가 정상으로 답합니다"
          : "모두 정상입니다";
  const checkedAt = Math.max(server.dataUpdatedAt, server.errorUpdatedAt);

  return (
    <>
      <div className={cn(CARD, "flex flex-wrap items-center gap-3 p-5")}>
        <Dot light={anyBad ? "bad" : serverLight} />
        <p role="status" className="font-pixel text-[24px] leading-7 font-bold">
          {headline}
        </p>
        <div className="ml-auto flex items-center gap-3">
          {checkedAt ? (
            <span className="text-sm text-fg-muted tabular-nums">{clock.format(checkedAt)}에 확인</span>
          ) : null}
          <Button
            size="sm"
            label="다시 확인"
            icon={<RefreshCw aria-hidden />}
            isDisabled={server.isFetching || memory.isFetching}
            onClick={() => {
              void server.refetch();
              void memory.refetch();
            }}
          />
        </div>
      </div>
      <ul className={cn(CARD, "mt-5")}>
        <Row light={serverLight} name="서버" about="로그인, 토큰, 우편함을 맡습니다">
          {server.isPending ? "확인 중" : server.isError ? "답하지 않습니다" : `정상 · 버전 ${server.data.version}`}
        </Row>
        <Row light={memoryLight} name="기억 엔진" about="기억을 저장하고 찾고 정리합니다">
          {memory.isPending
            ? "확인 중"
            : signedOut
              ? "로그인하면 볼 수 있습니다"
              : serverLight === "bad"
                ? "서버가 답하지 않아 알 수 없습니다"
                : memoryLight === "bad"
                  ? "답하지 않습니다"
                  : "정상"}
        </Row>
      </ul>
    </>
  );
}

function Dot({ light }: { light: Light }) {
  return <span aria-hidden className={cn("size-3 shrink-0 shadow-[0_0_0_2px_#141416]", DOT[light])} />;
}

function Row({ light, name, about, children }: { light: Light; name: string; about: string; children: ReactNode }) {
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1 border-line px-5 py-4 not-first:border-t-2">
      <Dot light={light} />
      <span className="text-lg font-bold">{name}</span>
      <span className="text-base text-fg-muted">{about}</span>
      <span className="ml-auto text-base">{children}</span>
    </li>
  );
}

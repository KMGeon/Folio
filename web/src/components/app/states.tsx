"use client";

import { RefreshCw } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import { PixelPicture } from "./pixel-picture";

const UNKNOWN_ERROR = "알 수 없는 문제가 생겼습니다. 잠시 뒤 다시 시도해 주세요";

/** The message to show for any thrown value; folio-api's `detail` as is, and a sentence already written as it is. */
export function errorMessage(error: unknown): string {
  if (typeof error === "string") return error;
  return error instanceof ApiError ? error.detail : UNKNOWN_ERROR;
}

export function LoadingState({ label = "불러오는 중입니다" }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="flex flex-col gap-2.5 py-2">
      <span className="sr-only">{label}</span>
      {/* Only when it takes a while: a squirrel that flashes by is noise. */}
      <PixelPicture name="loading" className="h-12 w-20 animate-in fade-in-0 delay-300 duration-300 fill-mode-backwards" />
      <Skeleton className="h-9" />
      <Skeleton className="h-9" />
      <Skeleton className="h-9 w-2/3" />
    </div>
  );
}

/** A card with one message in the middle, where there is nothing else to show. */
export function MessageCard({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <Empty className={cn("rounded-lg border border-line bg-surface px-6 py-10", className)}>
      <EmptyHeader>
        <EmptyMedia className="mb-0 [&_svg]:size-6">{icon}</EmptyMedia>
        <EmptyTitle className="max-w-full font-semibold wrap-anywhere">{title}</EmptyTitle>
        {description ? <EmptyDescription>{description}</EmptyDescription> : null}
      </EmptyHeader>
      {action ? <EmptyContent>{action}</EmptyContent> : null}
    </Empty>
  );
}

export function EmptyState({ title, description }: { title: string; description?: string }) {
  return (
    <MessageCard className="border-dashed" icon={<PixelPicture name="empty" className="h-12 w-24" />} title={title} description={description} />
  );
}

export function ErrorState({
  error,
  onRetry,
  title = "불러오지 못했습니다",
  retryLabel = "다시 시도",
}: {
  error: unknown;
  onRetry: () => void;
  title?: string;
  retryLabel?: string;
}) {
  return (
    <div role="alert">
      <MessageCard
        icon={<PixelPicture name="trouble" className="h-12 w-32" />}
        title={title}
        description={errorMessage(error)}
        action={
          <Button variant="outline" size="sm" onClick={onRetry}>
            <RefreshCw aria-hidden />
            {retryLabel}
          </Button>
        }
      />
    </div>
  );
}

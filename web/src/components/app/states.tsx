"use client";

import { Button } from "@astryxdesign/core/Button";
import { EmptyState as AstryxEmptyState } from "@astryxdesign/core/EmptyState";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { CircleAlert, Inbox, RefreshCw } from "lucide-react";

import { ApiError } from "@/lib/api/client";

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
      <Skeleton height={36} index={0} />
      <Skeleton height={36} index={1} />
      <Skeleton height={36} width="66%" index={2} />
    </div>
  );
}

export function EmptyState({ title, description }: { title: string; description?: string }) {
  return (
    <div className="rounded-lg border border-dashed border-line bg-surface px-6 py-10">
      <AstryxEmptyState
        isCompact
        title={title}
        description={description}
        icon={<Inbox className="size-6 text-fg-faint" />}
      />
    </div>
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
    <div role="alert" className="rounded-lg border border-line bg-surface px-6 py-10">
      <AstryxEmptyState
        isCompact
        title={title}
        description={errorMessage(error)}
        icon={<CircleAlert className="size-6 text-danger" />}
        actions={
          <Button label={retryLabel} size="sm" icon={<RefreshCw aria-hidden />} onClick={onRetry} />
        }
      />
    </div>
  );
}

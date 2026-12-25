"use client";

import { Button } from "@/components/ui/button";

import { Notice } from "./notice";
import { errorMessage } from "./states";

/** Shown above data that is still on screen after a refresh failed. */
export function StaleNotice({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    <div className="mb-3">
      <Notice
        isAlert
        tone="destructive"
        title={errorMessage(error)}
        description="마지막으로 성공한 자료를 보여 주고 있습니다"
        action={
          <Button variant="outline" size="sm" onClick={onRetry}>
            다시 시도
          </Button>
        }
      />
    </div>
  );
}

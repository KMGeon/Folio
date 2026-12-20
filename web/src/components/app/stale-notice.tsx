"use client";

import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";

import { errorMessage } from "./states";

/** Shown above data that is still on screen after a refresh failed. */
export function StaleNotice({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    // The whole notice is the alert (Banner's own alert role would leave the retry button out).
    <div role="alert" className="mb-4">
      <Banner
        status="error"
        title={errorMessage(error)}
        description="마지막으로 성공한 자료를 보여 주고 있습니다"
        endContent={<Button label="다시 시도" size="sm" onClick={onRetry} />}
      />
    </div>
  );
}

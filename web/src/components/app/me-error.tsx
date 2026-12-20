"use client";

import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";

import { isSignedOut } from "@/lib/api/client";
import { useMeQuery } from "@/lib/api/me";

import { errorMessage } from "./states";

/**
 * Shown in the shell footer when the signed-in account (`/api/me`) failed to
 * load, so admin menus do not just vanish without a word. Renders nothing otherwise.
 */
export function MeError() {
  const me = useMeQuery();
  // A 401 is not an error here: the shell shows the sign-in panel instead.
  if (!me.isError || isSignedOut(me.error)) return null;
  return (
    // The whole notice is the alert (Banner's own alert role would leave the retry button out).
    <div role="alert">
      <Banner
        status="error"
        title="계정 정보를 불러오지 못했습니다"
        description={errorMessage(me.error)}
        endContent={<Button label="다시 시도" size="sm" onClick={() => void me.refetch()} />}
      />
    </div>
  );
}

"use client";

import { Button } from "@/components/ui/button";
import { isSignedOut } from "@/lib/api/client";
import { useMeQuery } from "@/lib/api/me";

import { Notice } from "./notice";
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
    <div className="mb-3">
      <Notice
        isAlert
        tone="destructive"
        title="계정 정보를 불러오지 못했습니다"
        description={errorMessage(me.error)}
        action={
          <Button variant="outline" size="sm" onClick={() => void me.refetch()}>
            다시 시도
          </Button>
        }
      />
    </div>
  );
}

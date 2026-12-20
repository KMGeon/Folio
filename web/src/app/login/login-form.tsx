"use client";

import { Button } from "@astryxdesign/core/Button";
import { useState, useSyncExternalStore } from "react";

import { googleStartPath, safeNextPath } from "@/lib/auth-routes";

const subscribe = () => () => {};
const search = () => window.location.search;

const FAILED = "Google 로그인에 실패했습니다. 다시 시도해 주세요";

/**
 * The Google sign-in button. It only navigates: the server
 * (`/api/auth/google/start`) talks to Google, sets the session cookie and comes
 * back to `next`. The server comes back with `?error=` when sign-in failed.
 * `nextPath` overrides `?next=` (the app shell's sign-in panel passes the page on show).
 */
export function LoginForm({ nextPath }: { nextPath?: string }) {
  const query = useSyncExternalStore(subscribe, search, () => "");
  const params = new URLSearchParams(query);
  const next = safeNextPath(nextPath ?? params.get("next"));
  const [pending, setPending] = useState(false);

  function signIn() {
    setPending(true);
    window.location.assign(googleStartPath(next));
  }

  return (
    <div className="flex flex-col gap-4">
      {params.has("error") && !pending ? (
        <p role="alert" className="text-sm text-danger">
          {FAILED}
        </p>
      ) : null}
      <Button
        type="button"
        variant="primary"
        size="lg"
        width="100%"
        label={pending ? "Google로 이동하는 중입니다" : "Google로 로그인"}
        isDisabled={pending}
        onClick={signIn}
      />
    </div>
  );
}

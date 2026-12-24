"use client";

import { Button } from "@astryxdesign/core/Button";
import { useState, useSyncExternalStore } from "react";

import { ErrorState, LoadingState } from "@/components/app/states";
import { useLoginMethods } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { googleStartPath, safeNextPath } from "@/lib/auth-routes";

import { PasswordForm } from "./password-form";
import { SetupForm } from "./setup-form";

const subscribe = () => () => {};
const search = () => window.location.search;

/** `?error=` the server comes back with. Anything else gets the general line, never the raw text. */
const FAILED: Record<string, string> = {
  not_allowed: "이 Google 계정은 등록되어 있지 않습니다. 관리자에게 문의하세요",
  cancelled: "Google 로그인을 취소했습니다",
  state: "로그인을 이어가지 못했습니다. 주소창의 주소가 서버에 설정한 주소와 같은지 확인하고 다시 시도해 주세요",
  expired: "로그인 시간이 지났습니다. 다시 시도해 주세요",
};
const FAILED_OTHER = "Google 로그인에 실패했습니다. 다시 시도해 주세요";

/**
 * The sign-in this server has: the Google button, a name and a password when it has no
 * Google keys, or the form for the first account of a fresh server.
 * `nextPath` overrides `?next=` (the app shell's sign-in panel passes the page on show).
 */
export function LoginForm({ nextPath }: { nextPath?: string }) {
  const query = useSyncExternalStore(subscribe, search, () => "");
  const params = new URLSearchParams(query);
  const next = safeNextPath(nextPath ?? params.get("next"));
  const methods = useLoginMethods();

  if (methods.isPending) return <LoadingState />;
  // The server is a version older than this screen (one of them was just rolled back): it has Google only.
  if (methods.error instanceof ApiError && methods.error.status === 404) return <GoogleButton next={next} error={params.get("error")} />;
  if (methods.isError) return <ErrorState error={methods.error} onRetry={() => void methods.refetch()} />;
  if (methods.data.setup_required) return <SetupForm next={next} />;
  if (methods.data.password) return <PasswordForm next={next} />;
  return <GoogleButton next={next} error={params.get("error")} />;
}

/** It only navigates: the server talks to Google, sets the session cookie and comes back to `next`. */
function GoogleButton({ next, error }: { next: string; error: string | null }) {
  const [pending, setPending] = useState(false);

  function signIn() {
    setPending(true);
    window.location.assign(googleStartPath(next));
  }

  return (
    <div className="flex flex-col gap-4">
      {error !== null && !pending ? (
        <p role="alert" className="text-sm text-danger">
          {(Object.hasOwn(FAILED, error) && FAILED[error]) || FAILED_OTHER}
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

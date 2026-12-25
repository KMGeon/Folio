"use client";

import { Button } from "@astryxdesign/core/Button";
import { useState, useSyncExternalStore } from "react";

import { ErrorState, LoadingState } from "@/components/app/states";
import { useLoginMethods } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { googleStartPath, safeNextPath } from "@/lib/auth-routes";
import { useLocale } from "@/lib/i18n/locale-context";
import { signInText } from "@/lib/i18n/sign-in";

import { GoogleMark } from "./google-mark";
import { PasswordForm } from "./password-form";
import { SetupForm } from "./setup-form";
import { signInError } from "./sign-in-error";

const subscribe = () => () => {};
const search = () => window.location.search;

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
  const text = signInText(useLocale());

  if (methods.isPending) return <LoadingState label={text.loading} />;
  // The server is a version older than this screen (one of them was just rolled back): it has Google only.
  if (methods.error instanceof ApiError && methods.error.status === 404) return <GoogleButton next={next} error={params.get("error")} />;
  if (methods.isError) {
    return (
      <ErrorState
        title={text.failedToLoad}
        error={signInError(methods.error, text)}
        retryLabel={text.retry}
        onRetry={() => void methods.refetch()}
      />
    );
  }
  if (methods.data.setup_required) return <SetupForm next={next} />;
  if (methods.data.password) return <PasswordForm next={next} />;
  return <GoogleButton next={next} error={params.get("error")} />;
}

/** It only navigates: the server talks to Google, sets the session cookie and comes back to `next`. */
function GoogleButton({ next, error }: { next: string; error: string | null }) {
  const [pending, setPending] = useState(false);
  const text = signInText(useLocale());
  const known: Record<string, string> = text.googleErrors;

  function signIn() {
    setPending(true);
    window.location.assign(googleStartPath(next));
  }

  return (
    <div className="flex flex-col gap-4">
      {error !== null && !pending ? (
        <p role="alert" className="text-sm text-danger">
          {/* Never the raw code: it comes from the address. */}
          {Object.hasOwn(known, error) ? known[error] : text.googleFailed}
        </p>
      ) : null}
      <Button
        type="button"
        variant="primary"
        size="lg"
        width="100%"
        label={pending ? text.googlePending : text.google}
        icon={<GoogleMark />}
        isDisabled={pending}
        onClick={signIn}
      />
    </div>
  );
}

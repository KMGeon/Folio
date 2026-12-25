"use client";

import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import { LayerProvider } from "@astryxdesign/core/Layer";
import { LinkProvider } from "@astryxdesign/core/Link";
import koKR from "@astryxdesign/core/locales/ko-KR.generated.js";
import { Theme } from "@astryxdesign/core/theme";
import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Toaster } from "@/components/ui/sonner";
import { ApiError, isSignedOut } from "@/lib/api/client";
import { meQueryKey } from "@/lib/api/me";
import { useThemeMode } from "@/lib/theme-mode";
import { folioTheme } from "@/themes/folio/built/folio";

/** Retry once, except for answers that will not change on retry (4xx). */
function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) {
    return false;
  }
  return failureCount < 1;
}

/**
 * Any 401 means the session cookie is gone or expired. Asking `/api/me` again lets the
 * app shell see the 401 there and show the sign-in panel. A 401 from `/api/me` itself
 * is already that answer, so it does not ask again (that would loop).
 */
export function onSignedOut(client: () => QueryClient) {
  return (error: unknown, query?: { queryKey: readonly unknown[] }) => {
    if (!isSignedOut(error) || query?.queryKey[0] === meQueryKey[0]) return;
    void client().invalidateQueries({ queryKey: meQueryKey, exact: true });
  };
}

function makeQueryClient() {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError: (error, query) => onSignedOut(() => client)(error, query) }),
    mutationCache: new MutationCache({ onError: (error) => onSignedOut(() => client)(error) }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        retry: shouldRetry,
        refetchOnWindowFocus: false,
      },
      mutations: { retry: false },
    },
  });
  return client;
}

const MESSAGES = { "ko-KR": koKR };

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(makeQueryClient);
  const mode = useThemeMode();
  return (
    <Theme theme={folioTheme} mode={mode}>
      <InternationalizationProvider locale="ko-KR" messages={MESSAGES}>
        <LinkProvider component={Link}>
          <LayerProvider>
            <QueryClientProvider client={queryClient}>
              {children}
              <Toaster position="bottom-right" containerAriaLabel="알림" toastOptions={{ closeButtonAriaLabel: "알림 닫기" }} />
            </QueryClientProvider>
          </LayerProvider>
        </LinkProvider>
      </InternationalizationProvider>
    </Theme>
  );
}

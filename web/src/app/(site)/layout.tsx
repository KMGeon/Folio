import { SiteFooter } from "@/components/site/site-footer";
import { SiteHeader } from "@/components/site/site-header";

/**
 * The public pages anyone can read without signing in: docs, use cases, status.
 * 로그인 goes to /home: the proxy sends visitors without a session on to the sign-in screen.
 */
export default function SiteLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="flex min-h-dvh flex-col bg-body">
      <a
        href="#site-main"
        className="sr-only z-50 rounded-md bg-surface px-3 py-2 text-sm text-fg focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:ring-2 focus:ring-fg"
      >
        본문으로 건너뛰기
      </a>
      <div className="sticky top-0 z-20 border-b border-line bg-body">
        <div className="mx-auto max-w-[1200px] px-4 md:px-6">
          <SiteHeader signInHref="/home" />
        </div>
      </div>
      <main id="site-main" tabIndex={-1} className="mx-auto w-full max-w-[1200px] flex-1 px-4 pb-20 outline-none md:px-6">
        {children}
      </main>
      <SiteFooter />
    </div>
  );
}

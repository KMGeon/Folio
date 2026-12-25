import { ShieldCheck } from "lucide-react";
import Link from "next/link";

import { LoginForm } from "@/app/login/login-form";
import { Wordmark } from "@/components/app/brand";
import { landingText } from "@/lib/i18n/landing";
import type { Locale } from "@/lib/i18n/locale";
import { cn } from "@/lib/utils";

import { LanguageButton } from "./language-button";
import { WRAP } from "./parts";
import { PixelScene } from "./pixel-scene";

/** The sign-in card in front of the evening forest, dark in either theme. */
export function SignInScreen({ locale }: { locale: Locale }) {
  const { signIn } = landingText(locale);
  return (
    <div className="on-forest relative isolate flex min-h-svh flex-col overflow-hidden bg-forest text-paper">
      <PixelScene name="hero" scale={5} phoneScale={4} className="absolute inset-0 -z-10 size-full" />
      <header className={cn(WRAP, "flex h-[76px] items-center justify-between text-[15px]")}>
        <Link href="/" aria-label={signIn.back} className="pixel-focus">
          <Wordmark />
        </Link>
        <LanguageButton locale={locale} />
      </header>
      <main className={cn(WRAP, "flex flex-1 items-start pt-4 pb-10 md:items-center md:pt-0")}>
        <div className="w-full max-w-[400px] bg-[#0f2a30f2] p-7 shadow-[6px_6px_0_#0b1f2499]">
          <h1 className="font-pixel text-[28px] leading-[1.3] font-bold">{signIn.title}</h1>
          <p className="mt-2 text-lg text-fg-muted">{signIn.lead}</p>
          <div className="mt-6">
            <LoginForm />
          </div>
          <p className="mt-5 flex items-start gap-2 text-sm text-fg-muted">
            <ShieldCheck aria-hidden className="mt-px size-4 shrink-0 text-brand" />
            <span>{signIn.privacy}</span>
          </p>
          <p className="mt-5 border-t border-line pt-4 text-sm text-fg-muted">
            {signIn.closed}
          </p>
        </div>
      </main>
    </div>
  );
}

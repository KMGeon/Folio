"use client";

import { Menu, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";

import { Wordmark } from "@/components/app/brand";
import { LanguageButton } from "@/components/landing/language-button";
import { PixelLink } from "@/components/landing/parts";
import { landingText } from "@/lib/i18n/landing";
import type { Locale } from "@/lib/i18n/locale";
import { HERO_ACTION, SITE_MENU } from "@/lib/site/menu";
import { cn } from "@/lib/utils";

const LINK = "pixel-focus py-2 text-lg whitespace-nowrap underline-offset-4 hover:underline";
const PHONE_ITEM = "pixel-focus block px-3 py-2.5 text-lg font-semibold hover:bg-[#dcf3b8]";

/**
 * The menu above every public page. A phone shows the name, the install button and one menu that
 * holds the rest. The landing page adds the language button: the other pages are only in Korean.
 */
export function SiteHeader({
  locale = "ko",
  signInHref,
  installHref,
  onLanding = false,
}: {
  locale?: Locale;
  signInHref: string;
  installHref: string;
  onLanding?: boolean;
}) {
  const text = landingText(locale).nav;
  const pastHero = usePassed(onLanding ? HERO_ACTION : null);
  return (
    <header className="relative flex h-14 w-full md:h-16 items-center gap-4 md:gap-6">
      {/* Both sides take the same width, so the menu sits in the middle of the page. */}
      <div className="flex flex-1">
        <Link href="/" aria-label={text.home} className="pixel-focus">
          <Wordmark />
        </Link>
      </div>
      <nav aria-label={text.label} className="hidden md:block">
        <ul className="flex items-center gap-7">
          {SITE_MENU.map(({ label, href }) => (
            <li key={href}>
              <Link href={href} className={LINK}>
                {label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>

      <div className="flex flex-1 items-center justify-end gap-2 md:gap-6">
        {onLanding ? <LanguageButton locale={locale} className="text-lg max-md:hidden" /> : null}
        <a href={signInHref} className={cn(LINK, "max-md:hidden")}>
          {text.signIn}
        </a>
        <PixelLink href={installHref} small className={cn(!pastHero && "max-md:hidden")}>
          {text.install}
        </PixelLink>
        <PhoneMenu text={text} signInHref={signInHref} language={onLanding ? locale : null} />
      </div>
    </header>
  );
}

/** Whether the element with this id has scrolled off the top. Without an id there is nothing to wait for. */
function usePassed(id: string | null): boolean {
  const [passed, setPassed] = useState(id === null);
  useEffect(() => {
    const target = id && document.getElementById(id);
    if (!target || typeof IntersectionObserver === "undefined") return;
    const seen = new IntersectionObserver(([entry]) => setPassed(!entry.isIntersecting && entry.boundingClientRect.top < 0));
    seen.observe(target);
    return () => seen.disconnect();
  }, [id]);
  return passed;
}

/** Escape, a press elsewhere, tabbing out or picking a link closes it. */
function PhoneMenu({ text, signInHref, language }: { text: { all: string; open: string; close: string; signIn: string }; signInHref: string; language: Locale | null }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const close = () => setOpen(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      // Focus inside the closing list would be lost: hand it back to the button.
      if (root.current?.contains(document.activeElement)) button.current?.focus();
      setOpen(false);
    };
    const onPress = (event: Event) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPress);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPress);
    };
  }, [open]);

  const Icon = open ? X : Menu;
  return (
    <div
      ref={root}
      className="md:hidden"
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) close();
      }}
    >
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={id}
        aria-label={open ? text.close : text.open}
        onClick={() => setOpen(!open)}
        className="pixel-focus -mr-2.5 flex size-11 cursor-pointer items-center justify-center"
      >
        <Icon aria-hidden className="size-6" />
      </button>
      <nav
        id={id}
        aria-label={text.all}
        hidden={!open}
        className="absolute inset-x-0 top-full z-30 bg-paper p-2.5 text-ink shadow-[inset_0_0_0_2px_#17302a,6px_6px_0_#17302a40]"
      >
        {SITE_MENU.map(({ label, href }) => (
          <Link
            key={href}
            href={href}
            onClick={close}
            className={PHONE_ITEM}
          >
            {label}
          </Link>
        ))}
        <div className="mt-2 flex items-center justify-between border-t-2 border-[#17302a33] pt-2">
          <a href={signInHref} className={cn(PHONE_ITEM, "flex-1")}>
            {text.signIn}
          </a>
          {language ? <LanguageButton locale={language} className={cn(PHONE_ITEM, "inline-flex")} /> : null}
        </div>
      </nav>
    </div>
  );
}

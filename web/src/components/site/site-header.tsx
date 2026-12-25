"use client";

import { ChevronDown, Menu, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState, type PointerEvent } from "react";

import { Wordmark } from "@/components/app/brand";
import { LanguageButton } from "@/components/landing/language-button";
import { PixelLink } from "@/components/landing/parts";
import { landingText } from "@/lib/i18n/landing";
import type { Locale } from "@/lib/i18n/locale";
import type { DocLink } from "@/lib/site/docs";
import { siteMenus, type SiteMenu } from "@/lib/site/menu";
import { cn } from "@/lib/utils";

const LINK = "pixel-focus py-2 text-lg whitespace-nowrap underline-offset-4 hover:underline";
/** An opened menu: paper with an ink edge and a hard shadow, over the evening sky or the day alike. */
const PANEL = "bg-paper text-ink shadow-[inset_0_0_0_2px_#17302a,6px_6px_0_#17302a40]";
const ENTRY = "pixel-focus block px-3 py-2.5 hover:bg-[#dcf3b8]";

/** `pointer`: opened by hovering, so leaving closes it. `press`: opened by a click or a key. */
type Open = { key: string; by: "pointer" | "press" } | null;

/** The landing page's own sections, named as its headlines name them. */
function tour(locale: Locale): SiteMenu {
  const text = landingText(locale);
  const sections = ["paths", "inbox", "benchmark", "install"] as const;
  return {
    label: text.nav.tour,
    items: sections.map((id) => ({ href: `#${id}`, label: text.nav[id], description: text[id].title.join(" ") })),
  };
}

/**
 * The menu above every public page. From 1024px (1280px on the landing page, which has more in it)
 * each menu drops down on hover, click or
 * Enter; below that one button opens them all in a single list. Escape, a click elsewhere or
 * tabbing out closes it. The landing page adds a menu of its own sections and the language button:
 * the other pages are only in Korean.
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
  const menus = onLanding ? [tour(locale), ...siteMenus(locale)] : siteMenus(locale);
  const [open, setOpen] = useState<Open>(null);
  const root = useRef<HTMLElement>(null);
  const close = () => setOpen(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      // Focus inside the closing list would be lost: hand it back to the button that opened it.
      if (root.current?.contains(document.activeElement)) {
        root.current.querySelector<HTMLElement>('[aria-expanded="true"]')?.focus();
      }
      setOpen(null);
    };
    const onPress = (event: Event) => {
      if (!root.current?.contains(event.target as Node)) setOpen(null);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPress);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPress);
    };
  }, [open]);

  const press = (key: string) =>
    setOpen((now) => (now?.key === key && now.by === "press" ? null : { key, by: "press" }));

  return (
    <header
      ref={root}
      className={cn("relative flex w-full items-center gap-4 md:gap-6", onLanding ? "h-[76px]" : "h-16")}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) close();
      }}
    >
      <Link href="/" aria-label={text.home} className={cn("pixel-focus mr-auto", onLanding ? "xl:mr-3" : "lg:mr-3")}>
        <Wordmark />
      </Link>

      <nav aria-label={text.label} className={cn("mr-auto hidden", onLanding ? "xl:block" : "lg:block")}>
        <ul className="flex items-center gap-6 xl:gap-7">
          {menus.map((menu) =>
            "href" in menu ? (
              <li key={menu.label}>
                <Link
                  href={menu.href}
                  className={LINK}
                >
                  {menu.label}
                </Link>
              </li>
            ) : (
              <DropMenu
                key={menu.label}
                label={menu.label}
                items={menu.items}
                open={open?.key === menu.label}
                onPress={() => press(menu.label)}
                onHover={() => setOpen((now) => (now?.key === menu.label ? now : { key: menu.label, by: "pointer" }))}
                onLeave={() => setOpen((now) => (now?.key === menu.label && now.by === "pointer" ? null : now))}
                onPick={close}
              />
            ),
          )}
        </ul>
      </nav>

      {onLanding ? <LanguageButton locale={locale} className="text-lg" /> : null}
      <a href={signInHref} className={LINK}>
        {text.signIn}
      </a>
      <PixelLink href={installHref} small className="max-md:hidden">
        {text.install}
      </PixelLink>

      <PhoneMenu className={onLanding ? "xl:hidden" : "lg:hidden"} menus={menus} text={text} open={open?.key === "phone"} onPress={() => press("phone")} onPick={close} />
    </header>
  );
}

function DropMenu({
  label,
  items,
  open,
  onPress,
  onHover,
  onLeave,
  onPick,
}: {
  label: string;
  items: DocLink[];
  open: boolean;
  onPress: () => void;
  onHover: () => void;
  onLeave: () => void;
  onPick: () => void;
}) {
  const id = useId();
  // A finger "hovers" for a moment before its tap; only a real mouse opens by hovering.
  const mouse = (then: () => void) => (event: PointerEvent) => {
    if (event.pointerType === "mouse") then();
  };
  return (
    <li className="relative" onPointerEnter={mouse(onHover)} onPointerLeave={mouse(onLeave)}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={onPress}
        className={cn(LINK, "flex cursor-pointer items-center gap-1", open && "underline")}
      >
        {label}
        <ChevronDown aria-hidden className={cn("size-3.5 transition-transform", open && "rotate-180")} />
      </button>
      {/* The padding above the box bridges the gap, so the mouse never leaves the menu on its way down. */}
      <div id={id} hidden={!open} className="absolute top-full -left-3 z-30 pt-2">
        <ul className={cn("w-[320px] p-2.5", PANEL)}>
          {items.map((item) => (
            <li key={item.href}>
              <MenuLink item={item} onPick={onPick} />
            </li>
          ))}
        </ul>
      </div>
    </li>
  );
}

function MenuLink({ item, onPick }: { item: DocLink; onPick: () => void }) {
  return (
    <Link
      href={item.href}
      onClick={onPick}
      className={ENTRY}
    >
      <span className="block text-lg font-semibold">{item.label}</span>
      <span className="mt-0.5 block text-sm text-[#30463c]">{item.description}</span>
    </Link>
  );
}

function PhoneMenu({
  className,
  menus,
  text,
  open,
  onPress,
  onPick,
}: {
  className: string;
  menus: SiteMenu[];
  text: { all: string; open: string; close: string };
  open: boolean;
  onPress: () => void;
  onPick: () => void;
}) {
  const id = useId();
  const Icon = open ? X : Menu;
  return (
    <div className={className}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        aria-label={open ? text.close : text.open}
        onClick={onPress}
        className="pixel-focus -mr-2.5 flex size-10 cursor-pointer items-center justify-center"
      >
        <Icon aria-hidden className="size-6" />
      </button>
      <nav
        id={id}
        aria-label={text.all}
        hidden={!open}
        className={cn(
          "absolute inset-x-0 top-full z-30 max-h-[calc(100svh-96px)] overflow-y-auto overscroll-contain p-4",
          PANEL,
        )}
      >
        {menus.map((menu) =>
          "href" in menu ? (
            <Link
              key={menu.label}
              href={menu.href}
              onClick={onPick}
              className="pixel-focus block py-2.5 text-lg font-semibold"
            >
              {menu.label}
            </Link>
          ) : (
            <section key={menu.label} className="border-[#d8ca98] not-first:border-t-2 not-first:pt-3 not-last:pb-3">
              <p className="pb-1 text-sm text-[#30463c]">{menu.label}</p>
              <ul>
                {menu.items.map((item) => (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      onClick={onPick}
                      className="pixel-focus block py-2.5 text-lg font-semibold"
                    >
                      {item.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ),
        )}
      </nav>
    </div>
  );
}

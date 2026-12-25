"use client";

import { ChevronDown, Menu, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState, type PointerEvent } from "react";

import { Brand } from "@/components/app/brand";
import { ThemeButton } from "@/components/app/theme-button";
import type { DocLink } from "@/lib/site/docs";
import { SITE_MENUS } from "@/lib/site/menu";
import { cn } from "@/lib/utils";

const FOCUS = "outline-none focus-visible:ring-2 focus-visible:ring-fg";
/** The drop shadow of every opened menu (docs/design-system.md). */
const PANEL = "border border-line shadow-[0_8px_24px_rgba(0,0,0,.1)]";

type Tone = "paper" | "night";
/** The landing's own surface colour is see-through, so an opened menu there takes the night sky. */
const PANEL_FILL: Record<Tone, string> = { paper: "bg-surface", night: "bg-space" };

/** `pointer`: opened by hovering, so leaving closes it. `press`: opened by a click or a key. */
type Open = { key: string; by: "pointer" | "press" } | null;

/**
 * The public site's menu: on the landing screen (`tone="night"`) and above the docs,
 * use cases and status. From 768px each menu drops down on hover, click or Enter;
 * on a phone one button opens them all in a single list. Escape, a click elsewhere or
 * tabbing out closes it. `signInHref` is where 로그인 goes.
 */
export function SiteHeader({
  tone = "paper",
  signInHref,
}: {
  tone?: Tone;
  signInHref: string;
}) {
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
      className="relative flex h-14 w-full items-center gap-2"
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) close();
      }}
    >
      <Link href="/" aria-label="folio 첫 화면" className={cn("mr-auto flex items-center gap-2.5 rounded-md", FOCUS)}>
        <Brand decorative className="size-6" />
        <span aria-hidden className="font-serif text-xl leading-none italic">
          folio
        </span>
      </Link>

      <nav aria-label="사이트 메뉴" className="hidden md:block">
        <ul className="flex items-center lg:gap-2">
          {SITE_MENUS.map((menu) =>
            "href" in menu ? (
              <li key={menu.label}>
                <Link
                  href={menu.href}
                  className={cn("block rounded-md px-3 py-2 text-base text-fg-muted transition-colors hover:text-fg", FOCUS)}
                >
                  {menu.label}
                </Link>
              </li>
            ) : (
              <DropMenu
                key={menu.label}
                label={menu.label}
                items={menu.items}
                tone={tone}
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

      {/* The landing sky is dark in either mode: a switch there would seem to do nothing. */}
      {tone === "paper" ? <ThemeButton /> : null}

      <a
        href={signInHref}
        className={cn(
          "ml-2 rounded-md border border-line-strong px-4 py-1.5 text-sm transition-colors hover:border-fg-muted",
          FOCUS,
        )}
      >
        로그인
      </a>

      <PhoneMenu tone={tone} open={open?.key === "phone"} onPress={() => press("phone")} onPick={close} />
    </header>
  );
}

function DropMenu({
  label,
  items,
  tone,
  open,
  onPress,
  onHover,
  onLeave,
  onPick,
}: {
  label: string;
  items: DocLink[];
  tone: Tone;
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
        className={cn(
          "flex items-center gap-1 rounded-md px-3 py-2 text-base transition-colors hover:text-fg",
          open ? "text-fg" : "text-fg-muted",
          FOCUS,
        )}
      >
        {label}
        <ChevronDown aria-hidden className={cn("size-3.5 transition-transform", open && "rotate-180")} />
      </button>
      {/* The padding above the box bridges the gap, so the mouse never leaves the menu on its way down. */}
      <div id={id} hidden={!open} className="absolute top-full right-0 z-30 pt-2">
        <ul className={cn("w-[320px] p-2", PANEL, PANEL_FILL[tone])}>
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
      className={cn("block rounded-md px-3 py-2.5 transition-colors hover:bg-fg/5", FOCUS)}
    >
      <span className="block text-base font-medium text-fg">{item.label}</span>
      <span className="mt-0.5 block text-sm text-fg-muted">{item.description}</span>
    </Link>
  );
}

function PhoneMenu({
  tone,
  open,
  onPress,
  onPick,
}: {
  tone: Tone;
  open: boolean;
  onPress: () => void;
  onPick: () => void;
}) {
  const id = useId();
  const Icon = open ? X : Menu;
  return (
    <div className="md:hidden">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        aria-label={open ? "메뉴 닫기" : "메뉴 열기"}
        onClick={onPress}
        className={cn("flex size-10 items-center justify-center rounded-md", FOCUS)}
      >
        <Icon aria-hidden className="size-5" />
      </button>
      <nav
        id={id}
        aria-label="전체 메뉴"
        hidden={!open}
        className={cn(
          "absolute inset-x-0 top-full z-30 max-h-[calc(100svh-96px)] overflow-y-auto overscroll-contain p-4",
          PANEL,
          PANEL_FILL[tone],
        )}
      >
        {SITE_MENUS.map((menu) =>
          "href" in menu ? (
            <Link
              key={menu.label}
              href={menu.href}
              onClick={onPick}
              className={cn("block rounded-md py-2.5 text-base font-medium", FOCUS)}
            >
              {menu.label}
            </Link>
          ) : (
            <section key={menu.label} className="border-line not-first:border-t not-first:pt-3 not-last:pb-3">
              <p className="pb-1 text-xs text-fg-muted">{menu.label}</p>
              <ul>
                {menu.items.map((item) => (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      onClick={onPick}
                      className={cn("block rounded-md py-2.5 text-base font-medium", FOCUS)}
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

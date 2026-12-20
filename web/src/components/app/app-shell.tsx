"use client";

import { DropdownMenu } from "@astryxdesign/core/DropdownMenu";
import { IconButton } from "@astryxdesign/core/IconButton";
import { useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, LogOut, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";

import { LoginForm } from "@/app/login/login-form";
import { isSignedOut } from "@/lib/api/client";
import { useInboxUnread } from "@/lib/api/inbox";
import { useLibraryCounts, type LibraryCounts } from "@/lib/api/library";
import { logout as endSession, useMeQuery, type Me } from "@/lib/api/me";
import { useMemoryStats } from "@/lib/api/memory";
import { HOME_PATH } from "@/lib/auth-routes";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { Brand } from "./brand";
import { MeError } from "./me-error";
import {
  areaFor,
  areaHref,
  hasPanel,
  isActivePath,
  locate,
  visibleAreas,
  type NavArea,
  type NavItem,
} from "./nav-items";
import { notify } from "./notify";

const ROLE_LABEL = { master: "마스터", admin: "관리자", member: "구성원" } as const;
const LOGOUT_FAILED = "로그아웃하지 못했습니다. 다시 시도해 주세요";

type Logout = { leaving: boolean; logout: () => Promise<void> };

/** Ends the session on the server and goes to the login screen; on failure says so and allows a retry. */
function useLogout(): Logout {
  const queryClient = useQueryClient();
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);

  async function logout() {
    setLeaving(true);
    try {
      await endSession();
    } catch (error) {
      // Already signed out is what we wanted.
      if (!isSignedOut(error)) {
        notify.error(LOGOUT_FAILED);
        setLeaving(false);
        return;
      }
    }
    queryClient.clear();
    router.replace("/login");
    router.refresh();
  }

  return { leaving, logout };
}

/**
 * The signed-in frame (docs/superpowers/specs/2026-12-07-folio-rail-nav-design.md):
 *
 * - a rail of areas on the left: 홈, 에이전트, 우편함, 배움, and 관리 at the foot;
 * - beside it a panel with the screens of the area on show (none for an area with one screen);
 * - a see-through top bar: the area's icon with where you are, unread letters, and the account menu;
 * - the screen, using the full remaining width.
 *
 * On a phone (below 768px) the rail is a bar at the foot of the screen and the panel a
 * scrolling row under the top bar. Which of the two panels shows is left to CSS, so the
 * first paint from the server is already right on a phone.
 */
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const meQuery = useMeQuery();
  if (isSignedOut(meQuery.error)) {
    return <SignedOut pathname={pathname} />;
  }
  return <Frame pathname={pathname} me={meQuery.data}>{children}</Frame>;
}

/**
 * The server said 401 on `/api/me`: no session, or it expired. The sign-in button
 * shows here, in place of the screen, and comes back to this page afterwards.
 * (No redirect: /login with an expired cookie would only send the visitor back.)
 */
function SignedOut({ pathname }: { pathname: string }) {
  return (
    <main id="app-main" className="flex min-h-dvh items-center justify-center bg-body px-4">
      <div className="flex w-full max-w-sm flex-col gap-5 rounded-xl border border-line bg-surface p-6">
        <Brand size="sm" decorative />
        <div className="flex flex-col gap-1">
          <h1 className="text-lg font-semibold">로그인이 필요합니다</h1>
          <p className="text-sm text-fg-muted">세션이 없거나 만료되었습니다. 다시 로그인하면 이 화면으로 돌아옵니다.</p>
        </div>
        <LoginForm nextPath={pathname} />
      </div>
    </main>
  );
}

function Frame({ pathname, me, children }: { pathname: string; me: Me | undefined; children: ReactNode }) {
  const exit = useLogout();
  const [panelHidden, setPanelHidden] = useState(false);

  const areas = visibleAreas(me?.role);
  // The area is found in the full menu, so an admin screen opened before the account has
  // loaded still lights its area and opens its panel (with the rows this account can see).
  const areaKey = areaFor(pathname)?.key;
  const current = areas.find((a) => a.key === areaKey) ?? null;
  const panel = current && hasPanel(current) ? current : null;

  return (
    <div className="flex min-h-dvh bg-body">
      <a
        href="#app-main"
        className="sr-only z-50 rounded-md bg-surface px-3 py-2 text-sm text-fg focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:ring-2 focus:ring-brand"
      >
        본문으로 건너뛰기
      </a>
      <Rail areas={areas} current={current} pathname={pathname} />
      {panel && !panelHidden ? <Panel area={panel} pathname={pathname} role={me?.role} /> : null}
      <div className="flex min-w-0 flex-1 flex-col pb-16 md:pb-0">
        <TopBar
          pathname={pathname}
          me={me}
          exit={exit}
          panelToggle={panel ? { hidden: panelHidden, toggle: () => setPanelHidden((v) => !v) } : null}
        />
        {panel ? <PanelRow area={panel} pathname={pathname} role={me?.role} /> : null}
        {/*
          Below 1024px a screen wider than the window (a wide table) scrolls sideways inside
          the content, not the whole page with the bars. From 1024px the content stays
          visible so the page scroll drives sticky columns (the doc view's side column).
          `relative` keeps screen-reader-only text (absolutely placed) inside that scroll.
        */}
        <main
          id="app-main"
          tabIndex={-1}
          data-app-content
          className="relative w-full min-w-0 flex-1 overflow-x-auto px-3 pt-5 pb-12 outline-none md:px-6 lg:overflow-x-visible"
        >
          <MeError />
          {children}
        </main>
      </div>
    </div>
  );
}

/**
 * The five areas. A column on the left from 768px, a bar at the foot of a phone screen.
 * Each button goes to the first screen of its area and is marked while any of its screens is on show.
 */
function Rail({ areas, current, pathname }: { areas: NavArea[]; current: NavArea | null; pathname: string }) {
  const main = areas.filter((a) => !a.foot);
  const foot = areas.filter((a) => a.foot);
  return (
    <nav
      aria-label="주 메뉴"
      className={cn(
        "fixed inset-x-0 bottom-0 z-30 flex h-16 items-center justify-around border-t border-line bg-body px-1",
        "md:sticky md:top-0 md:h-dvh md:w-16 md:shrink-0 md:flex-col md:justify-start md:gap-1.5 md:border-t-0 md:border-r md:px-0 md:py-3",
      )}
    >
      <Link
        href={HOME_PATH}
        aria-label="folio 홈"
        className="mb-3 hidden rounded-md p-1 outline-none focus-visible:ring-2 focus-visible:ring-brand md:block"
      >
        <Brand size="sm" decorative />
      </Link>
      {main.map((area) => (
        <RailButton key={area.key} area={area} active={current?.key === area.key} pathname={pathname} />
      ))}
      <div aria-hidden className="hidden flex-1 md:block" />
      {foot.map((area) => (
        <RailButton key={area.key} area={area} active={current?.key === area.key} pathname={pathname} />
      ))}
    </nav>
  );
}

function RailButton({ area, active, pathname }: { area: NavArea; active: boolean; pathname: string }) {
  const Icon = area.icon;
  const href = areaHref(area);
  return (
    <Link
      href={href}
      // "page" only when the button's own address is on show; elsewhere in the area it is
      // "true", so the panel row is the one page a screen reader calls current.
      aria-current={active ? (pathname === href ? "page" : "true") : undefined}
      className={cn(
        "group relative flex w-14 flex-col items-center gap-1 rounded-lg py-1.5 text-[11px] leading-none outline-none transition-colors",
        "focus-visible:ring-2 focus-visible:ring-brand md:w-[52px]",
        active ? "bg-raised text-fg" : "text-fg-muted hover:bg-surface hover:text-fg",
      )}
    >
      {active ? (
        <span
          aria-hidden
          className={cn(
            "absolute top-0 left-3 right-3 h-[3px] rounded-b md:top-2 md:bottom-2 md:left-[-6px] md:right-auto md:h-auto md:w-[3px] md:rounded-r md:rounded-b-none",
            area.tone.solid,
          )}
        />
      ) : null}
      <Icon aria-hidden className={cn("size-[18px]", active && area.tone.text)} />
      <span>{area.label}</span>
      {area.key === "inbox" ? <UnreadBadge /> : null}
    </Link>
  );
}

/** Letters not read yet, on the 우편함 button. Nothing while there are none or the count is not known. */
function UnreadBadge() {
  const { data } = useInboxUnread();
  if (!data) return null;
  return (
    <span className="absolute top-0 right-1.5 min-w-4 rounded-full bg-notice px-1 text-center text-[10px] leading-4 font-semibold text-body tabular-nums">
      <span aria-hidden>{data > 99 ? "99+" : formatNumber(data)}</span>
      <span className="sr-only">, 안 읽은 편지 {formatNumber(data)}통</span>
    </span>
  );
}

/** The screens of the area on show, under the area's name and whose it is. */
function Panel({ area, pathname, role }: { area: NavArea; pathname: string; role: Me["role"] | undefined }) {
  return (
    <nav
      aria-label={`${area.label} 메뉴`}
      className="sticky top-0 hidden h-dvh w-[196px] shrink-0 flex-col gap-0.5 overflow-y-auto border-r border-line bg-surface px-2.5 py-4 md:flex"
    >
      <div className="mb-3 px-2">
        <p className="text-[15px] leading-tight font-semibold">{area.label}</p>
        <p className="mt-0.5 text-[12px] text-fg-faint">{area.blurb}</p>
      </div>
      {area.groups.map((group, i) => (
        <div key={group.title ?? i} className={cn("flex flex-col gap-0.5", i > 0 && "mt-3")}>
          {group.title ? (
            <p className="px-2 pb-0.5 text-[11px] font-medium text-fg-muted">{group.title}</p>
          ) : null}
          <ul aria-label={group.title} className="flex flex-col gap-0.5">
            {group.items.map((item) => (
              <li key={item.href}>
                <PanelLink item={item} area={area} active={isActivePath(pathname, item.href)} role={role} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function PanelLink({
  item,
  area,
  active,
  role,
}: {
  item: NavItem;
  area: NavArea;
  active: boolean;
  role: Me["role"] | undefined;
}) {
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-2.5 rounded-md px-2 py-1.5 text-[13px] outline-none transition-colors focus-visible:ring-2 focus-visible:ring-brand",
        active ? "bg-raised text-fg" : "text-fg-muted hover:bg-raised/60 hover:text-fg",
      )}
    >
      <Icon aria-hidden className={cn("size-[15px] shrink-0", active ? area.tone.text : "text-fg-faint")} />
      <span className="truncate">{item.label}</span>
      <span className="ml-auto">
        <ItemCount item={item} role={role} />
      </span>
    </Link>
  );
}

/** The panel on a phone: the same screens as a row that scrolls sideways under the top bar. Hidden from 768px. */
function PanelRow({ area, pathname, role }: { area: NavArea; pathname: string; role: Me["role"] | undefined }) {
  const items = area.groups.flatMap((g) => g.items);
  return (
    <nav aria-label={`${area.label} 화면`} className="sticky top-14 z-10 border-b border-line bg-body md:hidden">
      <ul className="relative flex gap-1 overflow-x-auto px-3 py-2">
        {items.map((item) => {
          const active = isActivePath(pathname, item.href);
          return (
            <li key={item.href} className="shrink-0">
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-1.5 rounded-full border px-3 py-1 text-[13px]",
                  active ? "border-line-strong bg-raised text-fg" : "border-line text-fg-muted",
                )}
              >
                {item.label}
                <ItemCount item={item} role={role} />
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** The number at the end of a menu row. Read aloud as "스킬, 5개"; nothing until it has loaded. */
function Count({ value }: { value: number | null | undefined }) {
  if (value == null) return null;
  return (
    <span className="text-[12px] tabular-nums text-fg-faint">
      <span aria-hidden>{formatNumber(value)}</span>
      {/* The comma keeps the row's name and its number apart for screen readers. */}
      <span className="sr-only">, {formatNumber(value)}개</span>
    </span>
  );
}

/** All memory episodes of this account. */
function MemoryCount() {
  const { data } = useMemoryStats();
  return <Count value={data?.episodes} />;
}

function ShelfCount({ kind }: { kind: keyof LibraryCounts }) {
  const counts = useLibraryCounts().data;
  return <Count value={counts?.[kind]} />;
}

function ItemCount({ item }: { item: NavItem; role?: Me["role"] }) {
  if (!item.count) return null;
  if (item.count === "memories") return <MemoryCount />;
  return <ShelfCount kind={item.count} />;
}

function TopBar({
  pathname,
  me,
  exit,
  panelToggle,
}: {
  pathname: string;
  me: Me | undefined;
  exit: Logout;
  panelToggle: { hidden: boolean; toggle: () => void } | null;
}) {
  const where = locate(pathname);
  const area = areaFor(pathname);
  const AreaIcon = area?.icon;
  return (
    <div className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2 border-b border-line/70 bg-gradient-to-b from-raised/85 to-body/60 px-3 backdrop-blur-md backdrop-saturate-150 md:px-6">
      {panelToggle ? (
        <span className="hidden md:inline-flex">
          <IconButton
            label={panelToggle.hidden ? "옆 메뉴 펼치기" : "옆 메뉴 접기"}
            tooltip={panelToggle.hidden ? "옆 메뉴 펼치기" : "옆 메뉴 접기"}
            variant="ghost"
            size="sm"
            icon={panelToggle.hidden ? <PanelLeftOpen aria-hidden /> : <PanelLeftClose aria-hidden />}
            onClick={panelToggle.toggle}
          />
        </span>
      ) : null}
      <div role="group" aria-label="현재 위치" className="flex min-w-0 items-center gap-2">
        {area && AreaIcon ? (
          <span
            aria-hidden
            className={cn("inline-flex size-7 shrink-0 items-center justify-center rounded-lg", area.tone.soft, area.tone.text)}
          >
            <AreaIcon className="size-4" />
          </span>
        ) : null}
        {where.section ? (
          <>
            <span className="hidden shrink-0 text-sm text-fg-muted sm:inline">{where.section}</span>
            <ChevronRight aria-hidden className="hidden size-3.5 shrink-0 text-fg-faint sm:inline" />
          </>
        ) : null}
        <span className="truncate text-sm font-semibold text-fg">{where.title}</span>
      </div>
      <div className="ml-auto flex items-center gap-2">
        <UnreadPill />
        <DropdownMenu
          alignment="end"
          renderTrigger={(props) => (
            <button
              type="button"
              {...props}
              aria-label={me ? `계정 ${me.handle}` : "계정"}
              className="inline-flex h-9 cursor-pointer items-center gap-2 rounded-full border border-line py-1 pr-2.5 pl-1 text-left outline-none transition-colors hover:border-line-strong hover:bg-raised/60 focus-visible:ring-2 focus-visible:ring-brand aria-expanded:border-line-strong aria-expanded:bg-raised"
            >
              <Avatar handle={me?.handle} />
              <span className="hidden flex-col leading-tight sm:flex">
                <span className="max-w-32 truncate text-[13px] font-medium text-fg">{me?.handle ?? "계정"}</span>
                {me ? <span className="text-[11px] text-fg-faint">{ROLE_LABEL[me.role]}</span> : null}
              </span>
              <ChevronDown aria-hidden className="size-3.5 text-fg-faint" />
            </button>
          )}
          items={[
            ...(me ? [{ label: `${me.handle} · ${ROLE_LABEL[me.role]}`, isDisabled: true }] : []),
            { type: "divider" as const },
            {
              label: "로그아웃",
              icon: <LogOut aria-hidden />,
              isDisabled: exit.leaving,
              onClick: () => void exit.logout(),
            },
          ]}
        />
      </div>
    </div>
  );
}

/** The first letter of the account on a green-to-blue wash. Decorative: the name is beside it or in the label. */
function Avatar({ handle }: { handle: string | undefined }) {
  return (
    <span
      aria-hidden
      className="inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand to-notice text-xs font-bold text-body uppercase"
    >
      {handle ? [...handle][0] : "?"}
    </span>
  );
}

/** "안 읽은 편지 N" in the top bar, a way to the inbox. Hidden when nothing is unread, and on phones (the rail badge says it). */
function UnreadPill() {
  const { data } = useInboxUnread();
  if (!data) return null;
  return (
    <Link
      href="/inbox"
      className="hidden h-7 items-center gap-1.5 rounded-full bg-raised px-3 text-xs text-fg-muted outline-none transition-colors hover:text-fg focus-visible:ring-2 focus-visible:ring-brand sm:inline-flex"
    >
      <span aria-hidden className="size-1.5 rounded-full bg-notice" />
      안 읽은 편지 <span className="font-semibold text-fg tabular-nums">{formatNumber(data)}</span>
    </Link>
  );
}

"use client";

import { useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, KeyRound, LogOut, Search } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Fragment, Suspense, useState, type FormEvent, type ReactNode } from "react";

import { LoginForm } from "@/app/login/login-form";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { isSignedOut } from "@/lib/api/client";
import { useInboxUnread } from "@/lib/api/inbox";
import { useLoginMethods } from "@/lib/api/auth";
import { logout as endSession, useMeQuery, type Me } from "@/lib/api/me";
import { QUESTION_MAX, SHARED_SCOPE, briefLimit, useBriefs, useMemoryStats } from "@/lib/api/memory";
import { HOME_PATH } from "@/lib/auth-routes";
import { formatNumber, formatRelative } from "@/lib/format";
import { carryProfile, hasProfileParam } from "@/lib/profile-param";
import { DEFAULT_TIMEZONE } from "@/lib/time-zone";
import { useHydrated } from "@/lib/use-hydrated";
import { cn } from "@/lib/utils";

import { Brand, Wordmark } from "./brand";
import { MeError } from "./me-error";
import {
  areaFor,
  areaHref,
  areaItems,
  hasPanel,
  isActivePath,
  locate,
  visibleAreas,
  type NavArea,
  type NavItem,
} from "./nav-items";
import { ChangePasswordDialog } from "./change-password-dialog";
import { notify } from "./notify";
import { PixelIcon } from "./pixel-icon";
import { PixelPicture } from "./pixel-picture";
import { ProfilePicker } from "./profile-picker";
import { ThemeButton } from "./theme-button";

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
 * The signed-in frame (docs/design-system.md):
 *
 * - from 768px, one side menu on the left with every area (홈, 우편함, 에이전트, and
 *   관리 at the foot); it is the only menu there, so it always shows;
 * - a 44px top bar: the area's icon with where you are, and the account menu;
 * - the screen, using the full remaining width.
 *
 * On a phone (below 768px) the areas are a bar at the foot of the screen and the screens
 * of the area on show a scrolling row under the top bar. Which menu shows is left to CSS,
 * so the first paint from the server is already right on a phone.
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
        <Brand decorative />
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
        className="sr-only z-50 rounded-md bg-surface px-3 py-2 text-sm text-fg focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:ring-2 focus:ring-fg"
      >
        본문으로 건너뛰기
      </a>
      <Rail areas={areas} current={current} pathname={pathname} />
      <Sidebar areas={areas} pathname={pathname} role={me?.role} />
      <div className="flex min-w-0 flex-1 flex-col pb-16 md:pb-0">
        <TopBar
          pathname={pathname}
          me={me}
          exit={exit}
        />
        {panel ? <PanelRow area={panel} pathname={pathname} role={me?.role} /> : null}
        {/*
          Below 1024px a screen wider than the window (a wide table) scrolls sideways inside
          the content, not the whole page with the bars. From 1024px the content stays
          visible so the page scroll drives sticky columns.
          `relative` keeps screen-reader-only text (absolutely placed) inside that scroll.
        */}
        <main
          id="app-main"
          tabIndex={-1}
          data-app-content
          className="relative w-full min-w-0 flex-1 overflow-x-auto px-4 pt-4 pb-10 outline-none md:px-5 lg:overflow-x-visible"
        >
          <MeError />
          {/* Times drawn before the server's zone was known are drawn again once. */}
          <Fragment key={me?.site?.timezone ?? DEFAULT_TIMEZONE}>{children}</Fragment>
        </main>
      </div>
    </div>
  );
}

/**
 * The five areas as a bar at the foot of a phone screen (below 768px; from there up the
 * side menu holds every area). Each button goes to the first screen of its area and is
 * marked while any of its screens is on show.
 */
function Rail({ areas, current, pathname }: { areas: NavArea[]; current: NavArea | null; pathname: string }) {
  const main = areas.filter((a) => !a.foot);
  const foot = areas.filter((a) => a.foot);
  return (
    <nav
      aria-label="주 메뉴"
      className={cn(
        "fixed inset-x-0 bottom-0 z-30 flex h-16 items-center justify-around border-t border-line bg-body px-1 md:hidden",
      )}
    >
      {main.map((area) => (
        <RailButton key={area.key} area={area} active={current?.key === area.key} pathname={pathname} />
      ))}
      {foot.map((area) => (
        <RailButton key={area.key} area={area} active={current?.key === area.key} pathname={pathname} />
      ))}
    </nav>
  );
}

function RailButton({ area, active, pathname }: { area: NavArea; active: boolean; pathname: string }) {
  const href = areaHref(area);
  return (
    <Link
      href={href}
      // "page" only when the button's own address is on show; elsewhere in the area it is
      // "true", so the panel row is the one page a screen reader calls current.
      aria-current={active ? (pathname === href ? "page" : "true") : undefined}
      className={cn(
        "group relative flex w-14 flex-col items-center gap-1 rounded-md py-2 font-pixel text-[12px] leading-none font-bold outline-none transition-colors",
        "focus-visible:ring-2 focus-visible:ring-fg",
        active ? "bg-raised text-fg" : "text-fg-muted hover:text-fg active:text-fg",
      )}
    >
      {active ? (
        <span
          aria-hidden
          className={cn(
            "absolute top-0 left-3 right-3 h-[3px]",
            "bg-olive",
          )}
        />
      ) : null}
      <PixelIcon name={area.icon} />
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
    <span className="absolute top-0.5 right-1.5 min-w-4 rounded-full bg-olive px-1 text-center text-[11px] leading-4 font-bold tracking-normal text-on-olive tabular-nums">
      <span aria-hidden>{data > 99 ? "99+" : formatNumber(data)}</span>
      <span className="sr-only">, 안 읽은 편지 {formatNumber(data)}통</span>
    </span>
  );
}

/**
 * The side menu from 768px: one column (176px) with every area, 32px a row. A 44px logo row whose line
 * runs level with the top bar; then the one-screen areas (홈, 우편함) as rows; then the others
 * under small headings; the state of the memory at the foot.
 */
function Sidebar({ areas, pathname, role }: { areas: NavArea[]; pathname: string; role: Me["role"] | undefined }) {
  const single = areas.filter((a) => !hasPanel(a) && !a.foot);
  const multi = areas.filter((a) => hasPanel(a) && !a.foot);
  const foot = areas.filter((a) => a.foot);
  return (
    <aside className="sticky top-0 hidden h-dvh w-44 shrink-0 flex-col overflow-y-auto border-r border-line bg-surface md:flex">
      <div className="flex h-11 shrink-0 items-center border-b border-line px-3">
        <Link
          href={HOME_PATH}
          aria-label="folio 홈"
          className="inline-flex items-center gap-2 rounded-md px-1 py-0.5 outline-none focus-visible:ring-2 focus-visible:ring-fg"
        >
          <Wordmark />
        </Link>
      </div>
      <nav aria-label="바로 가기" className="mx-2 pt-2">
        <ul className="flex flex-col">
          {single.map((area) => {
            const item = areaItems(area)[0];
            return (
              <li key={area.key}>
                <PanelLink item={item} active={isActivePath(pathname, item.href)} role={role} />
              </li>
            );
          })}
        </ul>
      </nav>
      {multi.map((area) => (
        <AreaSection key={area.key} area={area} pathname={pathname} role={role} />
      ))}
      {foot.map((area) => (
        <AreaSection key={area.key} area={area} pathname={pathname} role={role} />
      ))}
      <div aria-hidden className="flex-1" />
      <MemoryStatus />
    </aside>
  );
}

/** One block to a tenth of the brief. */
const BLOCKS = Array.from({ length: 10 }, (_, i) => i);

/** Under the grass at the foot of the side menu, in the same earth in both themes: how full the shared brief is and when the dream last ran. */
function MemoryStatus() {
  const briefs = useBriefs().data;
  const stats = useMemoryStats().data;
  // The cache may hold both before this part hydrates; the server render never does.
  const hydrated = useHydrated();
  if (!hydrated || (!briefs && !stats)) return null;
  const shared = briefs?.scopes.find((s) => s.scope === SHARED_SCOPE);
  const used = shared?.body.length ?? 0;
  const limit = briefLimit(briefs, shared);
  return (
    <div className="shrink-0">
      {/* As tall as the window leaves room for: at 640px nothing scrolls. */}
      <PixelPicture name="grove" className="h-[clamp(2.5rem,calc(100dvh-38rem),10rem)] w-full" />
      <dl aria-label="기억 상태" className="bg-[#0b1a18] px-4 pt-1 pb-3 text-[12px] text-paper">
        {briefs ? (
          <div className="mb-2">
            <div className="flex justify-between gap-2">
              <dt className="text-paper/75">공용 브리프</dt>
              <dd className="tabular-nums">{Math.round((100 * used) / limit)}%</dd>
            </div>
            <dd aria-hidden className="mt-1.5 flex gap-0.5">
              {BLOCKS.map((i) => (
                <span key={i} className={cn("h-2 flex-1", used > (i * limit) / BLOCKS.length ? "bg-olive" : "bg-paper/15")} />
              ))}
            </dd>
          </div>
        ) : null}
        {stats ? (
          <div className="flex justify-between gap-2">
            <dt className="text-paper/75">마지막 드림</dt>
            <dd>{formatRelative(stats.last_dream_at)}</dd>
          </div>
        ) : null}
      </dl>
    </div>
  );
}

/** One area in the side menu: its name, then its screens (in titled groups when it has more than one). */
function AreaSection({ area, pathname, role }: { area: NavArea; pathname: string; role: Me["role"] | undefined }) {
  return (
    <nav aria-label={`${area.label} 메뉴`} className="mx-2 mt-3 flex flex-col">
      {/* An area split into groups shows the groups' names; its own name is then on the nav only. */}
      {area.groups.some((g) => g.title) ? null : (
        <p className="px-2 font-pixel text-[12px] leading-4 font-bold tracking-normal text-fg-faint">{area.label}</p>
      )}
      <p className="sr-only">{area.blurb}</p>
      {area.groups.map((group, i) => (
        <div key={group.title ?? i} className={cn("flex flex-col", i > 0 && "mt-3")}>
          {group.title ? (
            <p className="px-2 font-pixel text-[12px] leading-4 font-bold tracking-normal text-fg-faint">{group.title}</p>
          ) : null}
          <ul aria-label={group.title} className="flex flex-col">
            {group.items.map((item) => (
              <li key={item.href}>
                <PanelLink item={item} active={isActivePath(pathname, item.href)} role={role} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}

type PanelLinkProps = { item: NavItem; active: boolean; role: Me["role"] | undefined };

function PanelLink(props: PanelLinkProps) {
  if (!hasProfileParam(props.item.href)) return <PanelRowLink {...props} href={props.item.href} />;
  // The address's query is known only in the browser; until then the plain link stands in.
  return (
    <Suspense fallback={<PanelRowLink {...props} href={props.item.href} />}>
      <ProfileLink {...props} />
    </Suspense>
  );
}

/** A link to a screen about one profile, keeping the profile picked on the screen on show. */
function ProfileLink(props: PanelLinkProps) {
  const href = carryProfile(props.item.href, usePathname(), useSearchParams().toString());
  return <PanelRowLink {...props} href={href} />;
}

function PanelRowLink({ item, active, role, href }: PanelLinkProps & { href: string }) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "group relative flex h-8 items-center gap-2 rounded-md px-2 font-pixel text-[12px] font-bold tracking-normal outline-none focus-visible:ring-2 focus-visible:ring-fg",
        active ? "bg-brand-muted text-fg" : "text-fg-muted hover:bg-raised hover:text-fg",
      )}
    >
      {active ? <span aria-hidden className="absolute inset-y-1 left-0 w-1 bg-olive" /> : null}
      {/* One dot up under the mouse, in one step: pixel art does not glide. */}
      <PixelIcon name={item.icon} className="group-hover:-translate-y-0.5" />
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
    <nav aria-label={`${area.label} 화면`} className="sticky top-11 z-10 border-b border-line bg-body md:hidden">
      <ul className="relative flex gap-1 overflow-x-auto px-3 py-2">
        {items.map((item) => {
          const active = isActivePath(pathname, item.href);
          return (
            <li key={item.href} className="shrink-0">
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex h-7 items-center gap-1.5 rounded-2xl px-3 text-[13px] font-bold tracking-normal",
                  active ? "bg-current-fill text-on-current [&_span]:text-on-current" : "text-fg-faint",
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

/** The number at the end of a menu row. Read aloud as "기억, 5개"; nothing until it has loaded. */
function Count({ value }: { value: number | null | undefined }) {
  if (value == null) return null;
  return (
    <span className="text-[12px] tabular-nums text-fg-faint group-aria-[current=page]:text-fg">
      <span aria-hidden>{formatNumber(value)}</span>
      {/* The comma keeps the row's name and its number apart for screen readers. */}
      <span className="sr-only">, {formatNumber(value)}개</span>
    </span>
  );
}

/** Letters not read yet, beside 우편함 in the side menu. Nothing while there are none. */
function UnreadCount() {
  const { data } = useInboxUnread();
  if (!data) return null;
  return (
    <span className="inline-block min-w-[18px] rounded-full bg-olive px-1.5 text-center text-[11px] leading-[18px] font-bold tracking-normal text-on-olive tabular-nums">
      <span aria-hidden>{data > 99 ? "99+" : formatNumber(data)}</span>
      <span className="sr-only">, 안 읽은 편지 {formatNumber(data)}통</span>
    </span>
  );
}

/** All memory episodes of this account. */
function MemoryCount() {
  const { data } = useMemoryStats();
  return <Count value={data?.episodes} />;
}

function ItemCount({ item }: { item: NavItem; role?: Me["role"] }) {
  if (item.href === "/inbox") return <UnreadCount />;
  return item.count === "memories" ? <MemoryCount /> : null;
}

function TopBar({
  pathname,
  me,
  exit,
}: {
  pathname: string;
  me: Me | undefined;
  exit: Logout;
}) {
  const where = locate(pathname);
  const area = areaFor(pathname);
  const hasPassword = useLoginMethods().data?.password === true;
  const [changing, setChanging] = useState(false);
  return (
    <div className="sticky top-0 z-20 flex h-11 shrink-0 items-center gap-2 border-b border-line bg-body px-3 md:px-5">
      <div role="group" aria-label="현재 위치" className="flex min-w-0 items-center gap-2">
        {area ? <PixelIcon name={area.icon} /> : null}
        {where.section ? (
          <>
            <span className="hidden shrink-0 text-[13px] text-fg-muted sm:inline">{where.section}</span>
            <ChevronRight aria-hidden className="hidden size-3.5 shrink-0 text-fg-faint sm:inline" />
          </>
        ) : null}
        <span className="truncate font-pixel text-[18px] font-bold tracking-normal text-fg">{where.title}</span>
      </div>
      <Suspense>
        <ProfilePicker />
      </Suspense>
      <div className="ml-auto flex items-center gap-2">
        {/* The memory screen asks in its own, larger field. */}
        {pathname === "/memories" ? null : <MemoryAsk />}
        <UnreadPill />
        <ThemeButton />
        <DropdownMenu>
          <DropdownMenuTrigger
            aria-label={me ? `계정 ${me.handle}` : "계정"}
            className="inline-flex h-8 cursor-pointer items-center gap-2 rounded-md py-0.5 pr-2 pl-0.5 text-left outline-none transition-colors hover:bg-raised focus-visible:ring-2 focus-visible:ring-fg aria-expanded:bg-raised"
          >
            <Avatar handle={me?.handle} picture={me?.picture_url} />
            <span className="hidden flex-col leading-tight sm:flex">
              <span className="max-w-32 truncate text-[12px] font-bold text-fg">{me?.handle ?? "계정"}</span>
              {me ? <span className="text-[11px] text-fg-muted">{ROLE_LABEL[me.role]}</span> : null}
            </span>
            <ChevronDown aria-hidden className="size-3.5 text-fg-faint" />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="min-w-44">
            {me ? (
              <>
                <DropdownMenuItem disabled>{`${me.handle} · ${ROLE_LABEL[me.role]}`}</DropdownMenuItem>
                <DropdownMenuSeparator />
              </>
            ) : null}
            {me && hasPassword ? (
              <DropdownMenuItem onSelect={() => setChanging(true)}>
                <KeyRound aria-hidden />
                비밀번호 바꾸기
              </DropdownMenuItem>
            ) : null}
            <DropdownMenuItem disabled={exit.leaving} onSelect={() => void exit.logout()}>
              <LogOut aria-hidden />
              로그아웃
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        {changing ? <ChangePasswordDialog onClose={() => setChanging(false)} /> : null}
      </div>
    </div>
  );
}

/** Asks the memories a question from any screen (from 768px; on a phone the memory screen has it). */
function MemoryAsk() {
  const router = useRouter();
  const pathname = usePathname();
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const q = String(new FormData(e.currentTarget).get("q") ?? "").trim();
    if (!q) return;
    const base = carryProfile("/memories", pathname, window.location.search);
    router.push(`${base}${base.includes("?") ? "&" : "?"}q=${encodeURIComponent(q)}`);
  };
  return (
    <form role="search" onSubmit={submit} className="relative hidden md:block">
      <Search aria-hidden className="pointer-events-none absolute top-2 left-2.5 size-4 text-fg-faint" />
      <input
        type="search"
        name="q"
        aria-label="기억에 물어보기"
        placeholder="기억에 물어보기"
        maxLength={QUESTION_MAX}
        className="h-8 w-56 rounded-md bg-raised pr-2 pl-8 text-[13px] text-fg outline-none placeholder:text-fg-faint focus-visible:ring-2 focus-visible:ring-fg lg:w-72"
      />
    </form>
  );
}

/**
 * The Google photo of the account; without one, or when it does not load, the first letter on the olive fill.
 * Decorative: the name is beside it or in the label.
 */
function Avatar({ handle, picture }: { handle: string | undefined; picture?: string | null }) {
  const [broken, setBroken] = useState<string | null>(null);
  if (picture && broken !== picture) {
    return (
      // A plain <img>: the photo lives at Google, next/image would fetch it through this server.
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={picture}
        alt=""
        aria-hidden
        referrerPolicy="no-referrer"
        onError={() => setBroken(picture)}
        className="size-[26px] shrink-0 rounded-sm object-cover"
      />
    );
  }
  return (
    <span
      aria-hidden
      className="inline-flex size-[26px] shrink-0 items-center justify-center rounded-sm bg-olive text-xs font-bold tracking-normal text-on-olive uppercase"
    >
      {handle ? [...handle][0] : "?"}
    </span>
  );
}

/**
 * "안 읽은 편지 N" in the top bar, a way to the inbox. Hidden when nothing is unread, on
 * phones (the foot bar's badge says it) and from 768px (the side menu's 우편함 row says it).
 */
function UnreadPill() {
  const { data } = useInboxUnread();
  if (!data) return null;
  return (
    <Link
      href="/inbox"
      className="hidden h-7 items-center gap-1.5 rounded-md border border-line-strong px-2.5 text-[12px] text-fg outline-none transition-colors hover:text-danger focus-visible:ring-2 focus-visible:ring-fg sm:inline-flex md:hidden"
    >
      <span aria-hidden className="size-1.5 rounded-full bg-danger" />
      안 읽은 편지 <span className="font-semibold text-fg tabular-nums">{formatNumber(data)}</span>
    </Link>
  );
}

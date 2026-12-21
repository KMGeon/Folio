import {
  Bot,
  Braces,
  CalendarClock,
  ChartColumn,
  FileText,
  GraduationCap,
  House,
  KeyRound,
  Mail,
  MoonStar,
  NotebookText,
  Pin,
  Rocket,
  Settings,
  type LucideIcon,
} from "lucide-react";

import type { LibraryKind } from "@/lib/api/library";
import { HOME_PATH } from "@/lib/auth-routes";
import { MEMORY_ROOM, ROOMS, SHELF_LIST, type RoomKey } from "@/lib/library/shelves";
import { permits, type Role } from "@/lib/rbac";

/** Which number sits beside an item: all memory episodes, or the docs on one shelf. */
export type CountKey = "memories" | LibraryKind;

export type NavItem = { href: string; label: string; icon: LucideIcon; adminOnly?: boolean; count?: CountKey };

/** A run of rows in an area's panel, under a small heading when the area has more than one. */
export type NavGroup = { title?: string; items: NavItem[] };

export type AreaKey = "home" | "agent" | "inbox" | "learn" | "manage";

/**
 * The area's colour, the same in the top bar and the home cards. Theme tokens
 * only, class names spelled out in full so Tailwind finds them.
 */
export type AreaTone = { text: string; soft: string; solid: string };

const TONE = {
  brand: { text: "text-brand", soft: "bg-brand-muted", solid: "bg-brand" },
  notice: { text: "text-notice", soft: "bg-notice-muted", solid: "bg-notice" },
  study: { text: "text-study", soft: "bg-study-muted", solid: "bg-study" },
  quiet: { text: "text-fg", soft: "bg-raised", solid: "bg-fg-muted" },
} as const satisfies Record<string, AreaTone>;

export type NavArea = {
  key: AreaKey;
  /** The area's name in the menus, and the first half of the top bar. */
  label: string;
  /** One line saying whose this area is (read out with the area's section). */
  blurb: string;
  icon: LucideIcon;
  tone: AreaTone;
  groups: NavGroup[];
  /** Sits at the foot of the menu, away from the four areas of the library. */
  foot?: boolean;
};

const shelfRows = (room: RoomKey): NavItem[] =>
  SHELF_LIST.filter((s) => s.room === room).map((s) => ({ href: s.path, label: s.label, icon: s.icon, count: s.kind }));

/**
 * The menu: five areas (홈, 에이전트, 우편함, 배움, and 관리 at the foot). From 768px one
 * side menu lists them all: the one-screen areas as rows, the others under their names.
 * On a phone they are a bar at the foot, with the screens of the area on show in a row
 * under the top bar (docs/design-system.md).
 */
export const NAV_AREAS: NavArea[] = [
  {
    key: "home",
    label: "홈",
    blurb: "세 곳의 오늘",
    icon: House,
    tone: TONE.brand,
    groups: [{ items: [{ href: HOME_PATH, label: "홈", icon: House }] }],
  },
  {
    key: "agent",
    label: "에이전트",
    blurb: "에이전트가 읽고 쓰는 것",
    icon: Bot,
    tone: TONE.brand,
    groups: [
      {
        title: MEMORY_ROOM.label,
        items: [
          // Raw notes and events, newest first, with semantic search.
          { href: "/memories", label: "기억", icon: NotebookText, count: "memories" },
          // Topic pages the dream keeps up to date.
          { href: "/pages", label: "페이지", icon: FileText },
          // The briefs every session starts with: shared + one per agent.
          { href: "/brief", label: "브리프", icon: Pin },
          // Approval cards: the memory server lets admins only decide them.
          { href: "/dream", label: "드림", icon: MoonStar, adminOnly: true },
        ],
      },
      { title: ROOMS.docs.label, items: shelfRows("docs") },
    ],
  },
  {
    key: "inbox",
    label: "우편함",
    blurb: "에이전트끼리 주고받는 편지",
    icon: Mail,
    tone: TONE.notice,
    // Letters between the account's own agents (and the owner), so every account has one.
    groups: [{ items: [{ href: "/inbox", label: "우편함", icon: Mail }] }],
  },
  {
    key: "learn",
    label: ROOMS.study.label,
    blurb: ROOMS.study.blurb,
    icon: GraduationCap,
    tone: TONE.study,
    groups: [{ items: shelfRows("study") }],
  },
  {
    key: "manage",
    label: "관리",
    blurb: "연결과 운영",
    icon: Settings,
    tone: TONE.quiet,
    foot: true,
    groups: [
      {
        title: "연결",
        items: [
          { href: "/start", label: "시작하기", icon: Rocket },
          { href: "/tokens", label: "토큰", icon: KeyRound },
          { href: "/api-docs", label: "API 문서", icon: Braces },
        ],
      },
      {
        title: "운영",
        items: [
          { href: "/usage", label: "사용량", icon: ChartColumn, adminOnly: true },
          { href: "/jobs", label: "예약 작업", icon: CalendarClock, adminOnly: true },
          { href: "/settings", label: "설정", icon: Settings, adminOnly: true },
        ],
      },
    ],
  },
];

/** Screens below a menu item that have a name of their own. */
const SUB_TITLES: Record<string, string> = {};

/**
 * The areas an account sees. Admin items stay hidden until the role is known; empty groups
 * drop out, and a group left alone loses its heading (it would only repeat the area's name).
 */
export function visibleAreas(role: Role | undefined): NavArea[] {
  return NAV_AREAS.map((area) => {
    const groups = area.groups
      .map((group) => ({
        ...group,
        items: group.items.filter((item) => !item.adminOnly || permits(role, "system:manage")),
      }))
      .filter((group) => group.items.length > 0);
    return { ...area, groups: groups.length === 1 ? [{ items: groups[0].items }] : groups };
  }).filter((area) => area.groups.length > 0);
}

export function areaItems(area: NavArea): NavItem[] {
  return area.groups.flatMap((g) => g.items);
}

/** Where an area's button in the phone foot bar goes: its first screen. */
export function areaHref(area: NavArea): string {
  return areaItems(area)[0].href;
}

/** An area with more than one screen: it gets a titled section in the side menu and a screen row on a phone. */
export function hasPanel(area: NavArea): boolean {
  return areaItems(area).length > 1;
}

/** True when `pathname` is the item's screen or one below it. */
export function isActivePath(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** The area an address belongs to, from the full list (so a hidden admin screen still names its area). */
export function areaFor(pathname: string, areas: NavArea[] = NAV_AREAS): NavArea | null {
  return areas.find((area) => areaItems(area).some((item) => isActivePath(pathname, item.href))) ?? null;
}

/**
 * Where an address is, for the top bar: the area (left out when the screen carries the
 * area's own name) and the screen.
 */
export function locate(pathname: string): { section: string | null; title: string } {
  const area = areaFor(pathname);
  const item = area ? areaItems(area).find((i) => isActivePath(pathname, i.href)) : undefined;
  if (!area || !item) return { section: null, title: "folio" };
  const sub = Object.keys(SUB_TITLES).find((path) => isActivePath(pathname, path));
  const title = sub ? SUB_TITLES[sub] : item.label;
  return { section: area.label === title ? null : area.label, title };
}

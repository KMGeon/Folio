import { HOME_PATH } from "./auth-routes";

/** The screens whose numbers and lists are about one profile at a time: `?profile=` in the address picks it. */
const PROFILE_SCREENS = [HOME_PATH, "/done", "/memories", "/pages"];

export const PROFILE_PARAM = "profile";

export function hasProfileParam(pathname: string): boolean {
  return PROFILE_SCREENS.includes(pathname);
}

/** `href` with the profile of the screen on show, so moving between these screens keeps the choice. */
export function carryProfile(href: string, pathname: string, search: string): string {
  if (!hasProfileParam(href) || !hasProfileParam(pathname)) return href;
  const profile = new URLSearchParams(search).get(PROFILE_PARAM);
  return profile ? `${href}?${PROFILE_PARAM}=${encodeURIComponent(profile)}` : href;
}

/** The query after another profile is picked. A memory opened beside the list, or work opened in it, belongs to the old one, so it closes. */
export function searchWithProfile(search: string, profile: string): string {
  const next = new URLSearchParams(search);
  next.delete("id");
  next.delete("open");
  if (profile) next.set(PROFILE_PARAM, profile);
  else next.delete(PROFILE_PARAM);
  const s = next.toString();
  return s ? `?${s}` : "";
}

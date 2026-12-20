import { Badge } from "@astryxdesign/core/Badge";

import { domainLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * One colour per 영역, the same on every screen (memory badges, quick-filter chips,
 * entity bars and cards). Theme tokens only: company = information blue,
 * personal dev = main green, study = violet, life = warning amber, unclassified = neutral.
 * Class names are spelled out in full so Tailwind finds them.
 */
type Tone = {
  /** Text in the domain colour. */
  text: string;
  /** Quiet tinted fill for badges and active chips. */
  soft: string;
  /** Solid fill for dots and bars. */
  solid: string;
};

const TONES: Record<string, Tone> = {
  company: { text: "text-notice", soft: "bg-notice-muted", solid: "bg-notice" },
  "personal-dev": { text: "text-brand", soft: "bg-brand-muted", solid: "bg-brand" },
  study: { text: "text-study", soft: "bg-study-muted", solid: "bg-study" },
  life: { text: "text-caution", soft: "bg-caution-muted", solid: "bg-caution" },
};
const NEUTRAL: Tone = { text: "text-fg-muted", soft: "bg-raised", solid: "bg-fg-faint" };

export function domainTone(domain: string | null | undefined): Tone {
  const key = domain || "unknown";
  return Object.hasOwn(TONES, key) ? TONES[key] : NEUTRAL;
}

/** A small round mark in the domain colour. Decorative: the name is always written beside it. */
export function DomainDot({ domain, className }: { domain: string; className?: string }) {
  return <span aria-hidden className={cn("inline-block size-2 shrink-0 rounded-full", domainTone(domain).solid, className)} />;
}

export function DomainBadge({ domain }: { domain?: string | null }) {
  const key = domain || "unknown";
  const tone = domainTone(key);
  return <Badge variant="neutral" className={cn(tone.soft, tone.text)} label={domainLabel(key)} data-domain={key} />;
}

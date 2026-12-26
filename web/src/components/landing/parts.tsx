import Link from "next/link";
import { Fragment, type ReactNode } from "react";

import { cn } from "@/lib/utils";

export const WRAP = "mx-auto w-[min(1200px,100%-40px)] md:w-[min(1200px,100%-48px)]";

/** On a phone the main actions share the width, side by side if their words fit, and are easy to hit with a thumb. */
export const PHONE_WIDE = "max-md:flex-1 max-md:text-center max-md:whitespace-nowrap";
/** What a section says about itself: a size up on a phone, where it is read at arm's length. */
export const LEAD = "mt-5 font-pixel text-[18px] leading-[1.6] md:mt-4 md:font-[inherit] md:text-[15px] md:leading-[1.7]";
/** The one shape of a picture that stands in a card. */
export const PICTURE = "aspect-[32/23] w-full";
/** On a phone a row of steps goes sideways, 280px each, with the edge of the next one in sight. */
export const PHONE_ROW = "max-lg:-mx-5 max-lg:flex max-lg:snap-x max-lg:snap-mandatory max-lg:scroll-px-5 max-lg:gap-4 max-lg:overflow-x-auto max-lg:px-5 max-lg:[scrollbar-width:none] max-lg:*:w-[280px] max-lg:*:shrink-0 max-lg:*:snap-start";
/** The second action: a text link that becomes a plated button on a phone. */
export const PHONE_PLATE = `${PHONE_WIDE} max-md:border-0 max-md:bg-[#0f2a30e6] max-md:px-4 max-md:py-3.5 max-md:shadow-[inset_0_0_0_2px_#35624f]`;

/** A card of the evening wood. As a link it lights up under the pointer. */
export const CARD = "bg-[#12343a] shadow-[inset_0_0_0_2px_#35624f]";
export const CARD_LINK = `${CARD} pixel-focus transition-transform hover:-translate-y-0.5 hover:bg-moss hover:shadow-[inset_0_0_0_2px_#82dc28,0_4px_0_#82dc28] motion-reduce:transform-none`;

/** Pixel headlines break where the copy says. The breaks read as spaces. */
export function Lines({ of }: { of: readonly string[] }) {
  return of.map((line, i) => (
    <Fragment key={line}>
      {i > 0 ? (
        <>
          {" "}
          <br />
        </>
      ) : null}
      {line}
    </Fragment>
  ));
}

export function Heading({ lines, className }: { lines: readonly string[]; className?: string }) {
  return (
    <h2 className={cn("font-pixel text-[30px] leading-[1.24] font-bold min-[380px]:text-[36px] md:text-[48px] md:leading-[1.3]", className)}>
      <Lines of={lines} />
    </h2>
  );
}

const BUTTON =
  "bg-olive text-ink shadow-[inset_0_-4px_#4b9a1c] hover:bg-[#9be84a]";

export function PixelLink({
  href,
  small = false,
  className,
  children,
}: {
  href: string;
  small?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      className={cn(
        "pixel-corners pixel-focus inline-block font-pixel font-bold whitespace-nowrap",
        small ? "px-4 pt-2.5 pb-3 text-[18px] leading-none max-md:pt-[13px] max-md:pb-[13px]" : "px-5 pt-[17px] pb-[19px] text-[18px] leading-none max-md:px-4 max-md:pb-[17px]",
        BUTTON,
        className,
      )}
    >
      {children}
    </Link>
  );
}

export function TextLink({ href, className, children }: { href: string; className?: string; children: ReactNode }) {
  return (
    <Link href={href} className={cn("pixel-focus border-b-2 border-current pb-0.5 leading-6", className)}>
      {children}
    </Link>
  );
}

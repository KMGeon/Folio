import Link from "next/link";
import { Fragment, type ReactNode } from "react";

import { cn } from "@/lib/utils";

export const WRAP = "mx-auto w-[min(1200px,100%-48px)]";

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
    <h2 className={cn("font-pixel text-[28px] leading-[1.32] font-bold md:text-[48px] md:leading-[1.3]", className)}>
      <Lines of={lines} />
    </h2>
  );
}

const BUTTON = {
  olive: "bg-olive text-ink shadow-[inset_0_-4px_#4b9a1c] hover:bg-[#9be84a]",
  ink: "bg-ink text-paper shadow-[inset_0_-4px_#0b1a18] hover:bg-[#24453c]",
};

export function PixelLink({
  href,
  tone = "olive",
  small = false,
  className,
  children,
}: {
  href: string;
  tone?: keyof typeof BUTTON;
  small?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      className={cn(
        "pixel-corners pixel-focus inline-block font-pixel font-bold whitespace-nowrap",
        small ? "px-4 pt-3 pb-3.5 text-sm leading-none" : "px-5 pt-[17px] pb-[19px] text-[18px] leading-none",
        BUTTON[tone],
        className,
      )}
    >
      {children}
    </Link>
  );
}

export function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="pixel-focus border-b-2 border-current pb-0.5 text-[16px] leading-6">
      {children}
    </Link>
  );
}

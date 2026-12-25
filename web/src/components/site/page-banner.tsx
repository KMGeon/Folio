import type { ReactNode } from "react";

import { Lines, WRAP } from "@/components/landing/parts";
import { PixelScene } from "@/components/landing/pixel-scene";
import { cn } from "@/lib/utils";

/** The top of a public page: its headline under the evening sky, over a scene of its own. */
export function PageBanner({
  title,
  lead,
  scene,
  picture,
  children,
}: {
  title: readonly string[];
  lead: string;
  scene: "docs" | "mail" | "status" | "pricing";
  /** What the scene shows. */
  picture?: string;
  children?: ReactNode;
}) {
  return (
    <section className="relative isolate">
      <div className={cn(WRAP, "pt-12 pb-[250px] md:pt-16")}>
        <h1 className="font-pixel text-[36px] leading-[1.3] font-bold md:text-[48px]">
          <Lines of={title} />
        </h1>
        <p className="mt-4 max-w-[36em] text-[15px] leading-[1.7]">{lead}</p>
        {children ? <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-4">{children}</div> : null}
      </div>
      <PixelScene name={scene} scale={3} label={picture} className="absolute inset-0 -z-10 size-full" />
    </section>
  );
}

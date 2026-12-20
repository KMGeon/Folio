import type { Metadata } from "next";
import { Suspense } from "react";

import { LoadingState } from "@/components/app/states";
import { PageFromAddress } from "@/components/memory/page-view";

// The app shell reads the pathname, which a [type]/[slug] address only has at request time.
export const instant = false;

export const metadata: Metadata = { title: "페이지" };

/** One topic page; `?profile=` picks the profile when the same slug lives in two. */
export default function TopicPage({ params }: PageProps<"/pages/[type]/[slug]">) {
  return (
    <Suspense fallback={<LoadingState />}>
      <Topic params={params} />
    </Suspense>
  );
}

async function Topic({ params }: Pick<PageProps<"/pages/[type]/[slug]">, "params">) {
  const { type, slug } = await params;
  return <PageFromAddress type={decode(type)} slug={decode(slug)} />;
}

/** Segments may arrive percent-encoded (Korean slugs); a stray % stays as it is. */
function decode(segment: string): string {
  try {
    return decodeURIComponent(segment);
  } catch {
    return segment;
  }
}

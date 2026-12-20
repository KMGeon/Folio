import type { Metadata } from "next";
import { Suspense } from "react";

import { LoadingState } from "@/components/app/states";
import { OldDocLink } from "@/components/library/old-links";

// The app shell reads the pathname, which a [id] address only has at request time.
export const instant = false;

export const metadata: Metadata = { title: "folio" };

/** An old 서재 link (`/library/{id}`): passed on to the doc's place on its shelf. */
export default function OldDocPage({ params }: PageProps<"/library/[id]">) {
  return (
    <Suspense fallback={<LoadingState />}>
      <Doc params={params} />
    </Suspense>
  );
}

async function Doc({ params }: Pick<PageProps<"/library/[id]">, "params">) {
  const { id } = await params;
  return <OldDocLink id={id} />;
}

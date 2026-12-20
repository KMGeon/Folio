import type { Metadata } from "next";
import { Suspense } from "react";

import { LoadingState } from "@/components/app/states";
import { OldDocLink } from "@/components/library/old-links";

// The app shell reads the pathname, which a [id] address only has at request time.
export const instant = false;

export const metadata: Metadata = { title: "folio" };

/** An old 서재 edit link (`/library/{id}/edit`): passed on to the editor of the doc's shelf. */
export default function OldEditDocPage({ params }: PageProps<"/library/[id]/edit">) {
  return (
    <Suspense fallback={<LoadingState />}>
      <Edit params={params} />
    </Suspense>
  );
}

async function Edit({ params }: Pick<PageProps<"/library/[id]/edit">, "params">) {
  const { id } = await params;
  return <OldDocLink id={id} edit />;
}

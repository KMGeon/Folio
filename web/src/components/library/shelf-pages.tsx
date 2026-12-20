import { Suspense } from "react";

import { PageHeader } from "@/components/app/page-header";
import { LoadingState } from "@/components/app/states";
import type { LibraryKind } from "@/lib/api/library";
import { SHELVES } from "@/lib/library/shelves";

import { DocEditor, EditDoc } from "./doc-editor";
import { DocView } from "./doc-view";
import { ShelfView } from "./shelf-view";

/**
 * The four screens every shelf has (list, new, read, edit), as the page files under
 * `app/(app)/{skills,guides,notes,books,principles}` use them. Each page file only
 * names its shelf, so the shelves cannot drift apart.
 */

type IdParams = { params: Promise<{ id: string }> };

/** The list reads its search and filters from the address, so it renders under Suspense. */
export function ShelfListPage({ kind }: { kind: LibraryKind }) {
  return (
    <Suspense
      fallback={
        <>
          <PageHeader title={SHELVES[kind].label} />
          <LoadingState />
        </>
      }
    >
      <ShelfView kind={kind} />
    </Suspense>
  );
}

/** The editor reads `?source=` from the address (a principle started from a book). */
export function ShelfNewPage({ kind }: { kind: LibraryKind }) {
  return (
    <Suspense fallback={<LoadingState />}>
      <DocEditor kind={kind} />
    </Suspense>
  );
}

export function ShelfDocPage({ kind, params }: { kind: LibraryKind } & IdParams) {
  return (
    <Suspense fallback={<LoadingState />}>
      <Doc kind={kind} params={params} />
    </Suspense>
  );
}

async function Doc({ kind, params }: { kind: LibraryKind } & IdParams) {
  const { id } = await params;
  return <DocView id={id} kind={kind} />;
}

export function ShelfEditPage({ kind, params }: { kind: LibraryKind } & IdParams) {
  return (
    <Suspense fallback={<LoadingState />}>
      <Edit kind={kind} params={params} />
    </Suspense>
  );
}

async function Edit({ kind, params }: { kind: LibraryKind } & IdParams) {
  const { id } = await params;
  return <EditDoc id={id} kind={kind} />;
}

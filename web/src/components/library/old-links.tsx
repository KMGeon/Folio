"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { ErrorState, LoadingState } from "@/components/app/states";
import { useLibraryDoc } from "@/lib/api/library";
import { docPath, editPath } from "@/lib/library/shelves";

/**
 * Docs used to live at `/library/{id}`, whatever their kind. Such a link is passed
 * on to the doc's place on its shelf (`/skills/{id}`, `/books/{id}` …) once the doc
 * says what kind it is.
 */
export function OldDocLink({ id, edit = false }: { id: string; edit?: boolean }) {
  const doc = useLibraryDoc(id);
  const router = useRouter();
  const target = doc.data ? (edit ? editPath(doc.data) : docPath(doc.data)) : null;
  useEffect(() => {
    if (target) router.replace(target);
  }, [target, router]);

  if (doc.isError) return <ErrorState error={doc.error} onRetry={() => void doc.refetch()} />;
  return <LoadingState />;
}

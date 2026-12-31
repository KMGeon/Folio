"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pin, PinOff } from "lucide-react";

import { notify } from "@/components/app/notify";
import { errorMessage } from "@/components/app/states";
import { Button } from "@/components/ui/button";
import { memoryKeys, setPagePinned, type Page } from "@/lib/api/memory";

/** Pin keeps the dream and its cards off this page. Admin only on the server. */
export function PinButton({ page }: { page: Pick<Page, "id" | "pinned"> }) {
  const queryClient = useQueryClient();
  const toggle = useMutation({
    mutationFn: () => setPagePinned(page.id, !page.pinned),
    onSuccess: async (r) => {
      notify.success(r.pinned ? "고정했습니다. 드림이 이 페이지를 고치지 않습니다" : "고정을 풀었습니다");
      await queryClient.invalidateQueries({ queryKey: memoryKeys.all });
    },
    onError: (e) => notify.error(errorMessage(e)),
  });
  return (
    <Button
      variant="outline"
      size="sm"
      disabled={toggle.isPending}
      onClick={() => toggle.mutate()}
    >
      {page.pinned ? <PinOff aria-hidden /> : <Pin aria-hidden />}
      {page.pinned ? "고정 풀기" : "고정"}
    </Button>
  );
}

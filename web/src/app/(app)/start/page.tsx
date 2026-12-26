import type { Metadata } from "next";

import { AiMissingNotice } from "@/components/settings/ai-missing-notice";
import { StartView } from "@/components/start/start-view";

export const metadata: Metadata = { title: "시작하기" };

export default function StartPage() {
  // Wide enough for text and code side by side, left-aligned.
  return (
    <div className="max-w-[1120px]">
      <AiMissingNotice />
      <StartView />
    </div>
  );
}

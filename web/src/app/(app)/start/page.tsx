import type { Metadata } from "next";

import { StartView } from "@/components/start/start-view";

export const metadata: Metadata = { title: "시작하기" };

export default function StartPage() {
  // Wide enough for text and code side by side, left-aligned.
  return (
    <div className="max-w-[1120px]">
      <StartView />
    </div>
  );
}

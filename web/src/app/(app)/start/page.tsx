import type { Metadata } from "next";

import { StartView } from "@/components/start/start-view";

export const metadata: Metadata = { title: "시작하기" };

export default function StartPage() {
  // Text and snippets keep a readable width, left-aligned.
  return (
    <div className="max-w-[960px]">
      <StartView />
    </div>
  );
}

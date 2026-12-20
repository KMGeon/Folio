import type { Metadata } from "next";

import { ApiDocsView } from "@/components/api-docs/api-docs-view";

export const metadata: Metadata = { title: "API 문서" };

export default function ApiDocsPage() {
  return (
    <div className="max-w-[960px]">
      <ApiDocsView />
    </div>
  );
}

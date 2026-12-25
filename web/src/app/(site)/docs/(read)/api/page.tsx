import type { Metadata } from "next";

import { ApiOverview } from "@/components/site/api-pages";
import { docLink } from "@/lib/site/docs";

export const metadata: Metadata = { title: "API 문서", description: docLink("api").description };

export default function PublicApiDocsPage() {
  return <ApiOverview />;
}

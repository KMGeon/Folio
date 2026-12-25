import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { ApiSectionPage } from "@/components/site/api-pages";
import { API_SECTIONS } from "@/lib/api-docs";

const find = (id: string) => API_SECTIONS.find((s) => s.id === id);

export function generateStaticParams() {
  return API_SECTIONS.map(({ id }) => ({ section: id }));
}

export async function generateMetadata({ params }: PageProps<"/docs/api/[section]">): Promise<Metadata> {
  const section = find((await params).section);
  return section ? { title: `${section.title} API`, description: section.summary } : {};
}

export default async function ApiSectionRoute({ params }: PageProps<"/docs/api/[section]">) {
  const section = find((await params).section);
  if (!section) notFound();
  return <ApiSectionPage id={section.id} />;
}

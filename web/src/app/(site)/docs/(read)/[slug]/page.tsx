import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { DocArticle } from "@/components/site/doc-article";
import { DOC_PAGES } from "@/content/docs.gen";
import { docLink } from "@/lib/site/docs";
import { GITHUB_URL } from "@/lib/site/menu";

type Slug = keyof typeof DOC_PAGES;

const isSlug = (slug: string): slug is Slug => Object.hasOwn(DOC_PAGES, slug);

export function generateStaticParams() {
  return Object.keys(DOC_PAGES).map((slug) => ({ slug }));
}

export async function generateMetadata({ params }: PageProps<"/docs/[slug]">): Promise<Metadata> {
  const { slug } = await params;
  if (!isSlug(slug)) return {};
  return { title: DOC_PAGES[slug].title, description: docLink(slug).description };
}

export default async function DocPage({ params }: PageProps<"/docs/[slug]">) {
  const { slug } = await params;
  if (!isSlug(slug)) notFound();
  const { title, body, source } = DOC_PAGES[slug];
  return <DocArticle href={`/docs/${slug}`} title={title} body={body} sourceUrl={`${GITHUB_URL}/blob/main/${source}`} />;
}

"use client";

import { Heading } from "@astryxdesign/core/Heading";
import { Markdown, type MarkdownComponents } from "@astryxdesign/core/Markdown";
import { createMarkdownHeadingLinks } from "@astryxdesign/core/Markdown/plugins";
import { Outline, useOutlineFromMarkdown } from "@astryxdesign/core/Outline";

import { CodeBlock } from "@/components/app/code-block";
import { parseSequence } from "@/lib/site/sequence";

import { SequenceDiagram } from "./sequence-diagram";

/** One plugin entry shared by Markdown and the outline, so heading ids agree. */
const HEADING_LINKS = [createMarkdownHeadingLinks()];

const COMPONENTS: Partial<MarkdownComponents> = {
  code: function DocCode({ code, language }) {
    const sequence = language === "mermaid" ? parseSequence(code) : null;
    return sequence ? <SequenceDiagram sequence={sequence} /> : <CodeBlock code={code} language={language} />;
  },
};

/** One public doc: its text, and beside it (from 1280px) the list of its headings. */
export function DocArticle({ title, body, sourceUrl }: { title: string; body: string; sourceUrl: string }) {
  const outline = useOutlineFromMarkdown(body, { plugins: HEADING_LINKS });
  return (
    <div className="grid grid-cols-1 gap-10 xl:grid-cols-[minmax(0,1fr)_200px]">
      <article className="min-w-0">
        <div className="mb-6">
          <Heading level={1}>{title}</Heading>
        </div>
        <Markdown plugins={HEADING_LINKS} components={COMPONENTS} contentWidth={760} autolink="gfm">
          {body}
        </Markdown>
        <p className="mt-12 border-t border-line pt-4 text-sm text-fg-muted">
          <a href={sourceUrl} className="underline underline-offset-2 hover:text-fg">
            GitHub에서 이 문서 고치기
          </a>
        </p>
      </article>
      <aside className="hidden xl:block">
        {outline.length > 1 ? (
          <div className="sticky top-24">
            <Outline items={outline} label="이 글의 목차" density="compact" />
          </div>
        ) : null}
      </aside>
    </div>
  );
}

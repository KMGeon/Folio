"use client";

import { Markdown, type MarkdownComponents } from "@astryxdesign/core/Markdown";
import { createMarkdownHeadingLinks } from "@astryxdesign/core/Markdown/plugins";
import { useOutlineFromMarkdown } from "@astryxdesign/core/Outline";
import { Info } from "lucide-react";

import { CodeBlock } from "@/components/app/code-block";
import { parseBenchmark } from "@/lib/site/benchmark";
import { parseSequence } from "@/lib/site/sequence";
import { useSiteOrigin } from "@/lib/site-origin";

import { BenchmarkChart } from "./benchmark-chart";
import { DocFrame } from "./doc-frame";
import { SequenceDiagram } from "./sequence-diagram";

/** One plugin entry shared by Markdown and the outline, so heading ids agree. */
const HEADING_LINKS = [createMarkdownHeadingLinks()];

const COMPONENTS: Partial<MarkdownComponents> = {
  code: function DocCode({ code, language }) {
    const benchmark = language === "benchmark" ? parseBenchmark(code) : null;
    if (benchmark) return <BenchmarkChart benchmark={benchmark} />;
    const sequence = language === "mermaid" ? parseSequence(code) : null;
    return sequence ? <SequenceDiagram sequence={sequence} /> : <CodeBlock code={code} language={language} />;
  },
  // The docs quote nobody: a quote block is always a notice (> [!IMPORTANT] in the source).
  blockquote: function DocNotice({ children }) {
    return (
      <div role="note" className="flex gap-3 bg-[#173f43] px-4 py-3 shadow-[inset_4px_0_0_#8fb7a5]">
        <Info aria-hidden className="mt-1 size-4 shrink-0 text-[#8fb7a5]" />
        <div className="min-w-0 flex-1">{children}</div>
      </div>
    );
  },
};

/** One public doc written in markdown. */
export function DocArticle({
  href,
  title,
  body,
  sourceUrl,
}: {
  href: string;
  title: string;
  body: string;
  sourceUrl: string;
}) {
  const outline = useOutlineFromMarkdown(body, { plugins: HEADING_LINKS });
  const origin = useSiteOrigin() ?? "";
  // Pasted elsewhere (into an agent, say), a link must still lead back to this site.
  const copyText = `# ${title}\n\n${body.replace(/\]\(\//g, `](${origin}/`)}`;
  return (
    <DocFrame href={href} title={title} copyText={copyText} outline={outline} sourceUrl={sourceUrl}>
      <Markdown
        plugins={HEADING_LINKS}
        components={COMPONENTS}
        contentWidth={760}
        autolink="gfm"
        className="doc-text"
      >
        {body}
      </Markdown>
    </DocFrame>
  );
}

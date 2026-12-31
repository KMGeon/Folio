import type { ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { cn } from "@/lib/utils";

/** Korean uses a lone ~ in plain sentences ("~하지 마"): only ~~two~~ strike a text out. */
const PLUGINS = [[remarkGfm, { singleTilde: false }]] satisfies Parameters<typeof ReactMarkdown>[0]["remarkPlugins"];

const TEXT = "text-[15px] leading-[26px]";
const TITLE = "mt-8 mb-2.5 text-[18px] leading-[26px] font-bold";
const SUBTITLE = "mt-6 mb-2 font-bold";
const LIST = "my-3 pl-5 marker:text-brand";

const link = (href: string | undefined, children: ReactNode) => (
  <a href={href} target="_blank" rel="noreferrer" className="rounded-sm text-brand underline underline-offset-4 outline-none focus-visible:ring-2 focus-visible:ring-fg">
    {children}
  </a>
);

/** The text's headings come under the card's own h2, so they start at h3. */
const COMPONENTS: Components = {
  h1: ({ children }) => <h3 className={TITLE}>{children}</h3>,
  h2: ({ children }) => <h3 className={TITLE}>{children}</h3>,
  h3: ({ children }) => <h4 className={SUBTITLE}>{children}</h4>,
  h4: ({ children }) => <h5 className={SUBTITLE}>{children}</h5>,
  h5: ({ children }) => <h6 className={SUBTITLE}>{children}</h6>,
  h6: ({ children }) => <h6 className={SUBTITLE}>{children}</h6>,
  // A single line break stays one, as in the box the text was written in. The app sets its own size on every <p>.
  p: ({ children }) => <p className={cn(TEXT, "my-3 whitespace-pre-line first:mt-0 last:mb-0")}>{children}</p>,
  ul: ({ children }) => <ul className={cn(LIST, "list-disc")}>{children}</ul>,
  ol: ({ children, start }) => (
    <ol start={start} className={cn(LIST, "list-decimal tabular-nums marker:font-bold")}>
      {children}
    </ol>
  ),
  li: ({ children }) => <li className="my-2 pl-1">{children}</li>,
  a: ({ href, children }) => link(href, children),
  // An agent wrote this text: a picture would call another server as soon as the text is opened.
  img: ({ src, alt }) => link(typeof src === "string" ? src : undefined, alt || src?.toString()),
  code: ({ children }) => <code className="rounded-sm bg-raised px-1.5 py-0.5 font-mono text-[13px] text-brand">{children}</code>,
  pre: ({ children }) => (
    <pre className="my-3 overflow-x-auto rounded-md bg-raised px-3.5 py-2.5 leading-5 [&>code]:bg-transparent [&>code]:p-0 [&>code]:text-fg">{children}</pre>
  ),
  blockquote: ({ children }) => <blockquote className="my-3 border-l-2 border-line-strong pl-4 text-fg-muted">{children}</blockquote>,
  hr: () => <hr className="my-6 border-line" />,
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto">
      <table className="text-sm">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border border-line bg-raised px-3 py-2 text-left font-semibold">{children}</th>,
  td: ({ children }) => <td className="border border-line px-3 py-2 align-top">{children}</td>,
};

/** A text written in markdown, drawn for reading. Tags in it are shown as the text they are. */
export function Markdown({ children, className }: { children: string; className?: string }) {
  return (
    <div className={cn(TEXT, "wrap-anywhere [&>:first-child]:mt-0 [&>:last-child]:mb-0", className)}>
      <ReactMarkdown remarkPlugins={PLUGINS} components={COMPONENTS}>
        {children}
      </ReactMarkdown>
    </div>
  );
}

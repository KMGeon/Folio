"use client";

import Link from "next/link";

import { ApiAuth, ApiEndpoints, ApiErrors } from "@/components/api-docs/api-docs-view";
import { API_SECTIONS, ERROR_CODES, authRules, sectionLines } from "@/lib/api-docs";
import { useSiteOrigin } from "@/lib/site-origin";

import { DocFrame } from "./doc-frame";

/** Shown until the browser says which site this is, so the page is whole from the first byte. */
const EXAMPLE_ORIGIN = "https://folio.example.com";

const OVERVIEW_OUTLINE = [
  { id: "auth", label: "인증", level: 2 },
  { id: "addresses", label: "주소 전체", level: 2 },
  { id: "errors", label: "오류", level: 2 },
];

/** /docs/api: how to sign a request, every address in one list, and what the errors mean. */
export function ApiOverview() {
  const origin = useSiteOrigin() ?? EXAMPLE_ORIGIN;
  const copyText = [
    "# API 문서",
    "",
    ...authRules(origin).map((rule) => `- ${rule}`),
    "",
    ...API_SECTIONS.flatMap((s) => sectionLines(s, origin)),
    "## 오류",
    ...ERROR_CODES.map((e) => `- ${e.status}: ${e.meaning}`),
  ].join("\n");
  return (
    <DocFrame href="/docs/api" title="API 문서" copyText={copyText} outline={OVERVIEW_OUTLINE}>
      <ApiAuth origin={origin} />
      <section id="addresses" className="mb-10 scroll-mt-28">
        <h2 className="font-pixel text-[24px] leading-[34px] font-bold">주소 전체</h2>
        {API_SECTIONS.map((section) => (
          <div key={section.id} className="mt-5">
            <h3 className="text-[15px] leading-6 font-bold">
              <Link href={`/docs/api/${section.id}`} className="underline-offset-2 hover:underline">
                {section.title}
              </Link>
            </h3>
            <ul className="mt-2 border-t-2 border-line">
              {section.endpoints.map((ep) => (
                <li key={ep.id} className="border-b-2 border-line">
                  <Link
                    href={`/docs/api/${section.id}#${ep.id}`}
                    className="group grid gap-x-4 gap-y-0.5 py-3 hover:bg-moss md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]"
                  >
                    <span className="flex min-w-0 gap-2 font-mono text-sm leading-5">
                      <span className="w-12 shrink-0 text-fg-muted">{ep.method}</span>
                      <span className="break-all underline-offset-2 group-hover:underline">{ep.path}</span>
                    </span>
                    <span className="text-base text-fg-muted">{ep.summary}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>
      <ApiErrors />
    </DocFrame>
  );
}

/** /docs/api/<section>: each address with its fields and a line to run. */
export function ApiSectionPage({ id }: { id: string }) {
  const origin = useSiteOrigin() ?? EXAMPLE_ORIGIN;
  const section = API_SECTIONS.find((s) => s.id === id);
  if (!section) return null;
  return (
    <DocFrame
      href={`/docs/api/${id}`}
      title={section.title}
      copyText={sectionLines(section, origin).join("\n")}
      outline={section.endpoints.map((ep) => ({
        id: ep.id,
        // The last words of the address tell its neighbours apart; the front is the same on all.
        label: `${ep.method} ${ep.path.replace(/^\/memory\/api(\/memory)?/, "")}`,
        level: 2,
      }))}
    >
      <div className="flex flex-col gap-4">
        <ApiEndpoints section={section} origin={origin} />
      </div>
    </DocFrame>
  );
}

"use client";

import Link from "next/link";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CodeBlock } from "@/components/app/code-block";
import {
  ERROR_CODES,
  authRules,
  curlFor,
  type ApiEndpoint,
  type ApiParam,
  type ApiSection,
  type HttpMethod,
} from "@/lib/api-docs";
import { API_RESPONSES } from "@/lib/api-responses";

/* The pieces of the public API docs (/docs/api, /docs/api/<section>). */

const METHOD_VARIANT: Record<HttpMethod, BadgeVariant> = {
  GET: "info",
  POST: "success",
  PUT: "warning",
  PATCH: "warning",
  DELETE: "destructive",
};

/** `code` spans inside a rule: text between backticks. */
function RuleText({ text }: { text: string }) {
  return (
    <>
      {text.split("`").map((part, i) =>
        i % 2 ? (
          <code key={i} className="rounded bg-raised px-1 py-0.5 font-mono text-[12px] text-fg">
            {part}
          </code>
        ) : (
          part
        ),
      )}
    </>
  );
}

function ParamTable({ title, params }: { title: string; params?: ApiParam[] }) {
  if (!params?.length) return null;
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium tracking-wide text-fg-muted">{title}</span>
      <div className="overflow-x-auto rounded-md border border-line">
        <table className="w-full text-left text-sm">
          <tbody>
            {params.map((p) => (
              <tr key={p.name} className="border-b border-line last:border-b-0">
                <td className="py-2 pr-3 pl-3 align-top whitespace-nowrap">
                  <code className="font-mono text-fg">{p.name}</code>
                  {p.required ? <span className="ml-1 text-xs text-brand">필수</span> : null}
                </td>
                <td className="py-2 pr-3 align-top font-mono text-xs whitespace-nowrap text-fg-muted">
                  {p.type}
                </td>
                <td className="py-2 pr-3 align-top text-fg-muted">{p.description}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function EndpointCard({ endpoint, origin }: { endpoint: ApiEndpoint; origin: string }) {
  // No curl for an address that takes no token.
  const detailed = !endpoint.webOnly && Boolean(endpoint.query || endpoint.body || endpoint.example);
  return (
    <article
      id={endpoint.id}
      className="flex scroll-mt-28 flex-col gap-3 rounded-lg border border-line bg-surface px-4 py-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant={METHOD_VARIANT[endpoint.method]}>{endpoint.method}</Badge>
        <code className="font-mono text-sm break-all text-fg">{endpoint.path}</code>
        {endpoint.adminOnly ? <Badge>관리자 전용</Badge> : null}
        {endpoint.webOnly ? <Badge>웹 전용</Badge> : null}
      </div>
      <p className="text-sm text-fg">{endpoint.summary}</p>
      {endpoint.description ? <p className="text-sm text-fg-muted">{endpoint.description}</p> : null}
      <ParamTable title="쿼리" params={endpoint.query} />
      <ParamTable title="본문 (JSON)" params={endpoint.body} />
      {detailed ? <CodeBlock code={curlFor(endpoint, origin)} language="bash" /> : null}
      <details>
        <summary className="cursor-pointer text-sm font-medium">응답 예시</summary>
        <div className="mt-2">
          <CodeBlock code={API_RESPONSES[endpoint.id]} language="json" />
        </div>
      </details>
    </article>
  );
}

function StatusTable({ rows }: { rows: { status: number; meaning: string }[] }) {
  return (
    <div className="overflow-x-auto rounded-md border border-line">
      <table className="w-full text-left text-sm">
        <tbody>
          {rows.map((row) => (
            <tr key={row.status} className="border-b border-line last:border-b-0">
              <td className="w-16 py-2 pl-3 font-mono text-fg">{row.status}</td>
              <td className="py-2 pr-3 text-fg-muted">{row.meaning}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ApiAuth({ origin }: { origin: string }) {
  return (
    <section id="auth" className="mb-10 flex scroll-mt-28 flex-col gap-3">
      <h2 className="doc-heading text-base font-semibold">인증</h2>
      <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm text-fg-muted">
        {authRules(origin).map((rule) => (
          <li key={rule}>
            <RuleText text={rule} />
          </li>
        ))}
      </ul>
      <div>
        <Button size="sm" asChild>
          <Link href="/tokens?new=1">토큰 만들기</Link>
        </Button>
      </div>
    </section>
  );
}

export function ApiEndpoints({ section, origin }: { section: ApiSection; origin: string }) {
  return section.endpoints.map((ep) => <EndpointCard key={ep.id} endpoint={ep} origin={origin} />);
}

export function ApiErrors() {
  return (
    <section id="errors" className="mb-10 flex scroll-mt-28 flex-col gap-3">
      <h2 className="doc-heading text-base font-semibold">오류</h2>
      <p className="text-sm text-fg-muted">
        <RuleText text={'오류는 `{"detail": "설명"}` 형태의 JSON으로 옵니다.'} />
      </p>
      <StatusTable rows={ERROR_CODES} />
    </section>
  );
}

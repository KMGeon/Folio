"use client";

import { Badge, type BadgeVariant } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Heading } from "@astryxdesign/core/Heading";
import { FileText } from "lucide-react";

import { CodeBlock } from "@/components/app/code-block";
import { CopyButton } from "@/components/app/copy-button";
import { PageHeader } from "@/components/app/page-header";
import { LoadingState } from "@/components/app/states";
import {
  API_SECTIONS,
  ERROR_CODES,
  authRules,
  buildLlmsTxt,
  curlFor,
  memoryBaseUrl,
  type ApiEndpoint,
  type ApiParam,
  type ApiSection,
  type HttpMethod,
} from "@/lib/api-docs";
import { API_RESPONSES } from "@/lib/api-responses";
import { useSiteOrigin } from "@/lib/site-origin";

const METHOD_VARIANT: Record<HttpMethod, BadgeVariant> = {
  GET: "info",
  POST: "success",
  PUT: "warning",
  PATCH: "warning",
  DELETE: "error",
};

/** `code` spans inside a rule: text between backticks. */
function RuleText({ text }: { text: string }) {
  return (
    <>
      {text.split("`").map((part, i) =>
        i % 2 ? (
          <code key={i} className="rounded bg-raised px-1 py-0.5 font-mono text-[0.85em] text-fg">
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
  const detailed = Boolean(endpoint.query || endpoint.body || endpoint.example);
  return (
    <article
      id={endpoint.id}
      className="flex scroll-mt-28 flex-col gap-3 rounded-lg border border-line bg-surface p-4"
    >
      <div className="flex flex-wrap items-center gap-2">
        <Badge label={endpoint.method} variant={METHOD_VARIANT[endpoint.method]} />
        <code className="font-mono text-sm break-all text-fg">{endpoint.path}</code>
        {endpoint.adminOnly ? <Badge label="관리자 전용" variant="neutral" /> : null}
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

/**
 * Reference for the token API (memory at /memory, inbox at /mcp/inbox). Static: the same
 * source feeds /llms.txt. Addresses use the origin the page was opened on.
 */
export function ApiDocsView() {
  const origin = useSiteOrigin();
  if (!origin) return <LoadingState />;
  return <Docs origin={origin} />;
}

function Docs({ origin }: { origin: string }) {
  return (
    <>
      <PageHeader
        title="API 문서"
        description={`에이전트가 토큰으로 부르는 주소 모음입니다. 기본 주소는 ${memoryBaseUrl(origin)} 입니다.`}
        actions={
          <Button
            label="llms.txt 열기"
            size="sm"
            icon={<FileText aria-hidden />}
            href="/llms.txt"
            target="_blank"
          />
        }
      />

      <section className="mb-8 flex flex-col gap-3 rounded-lg border border-line bg-surface p-4">
        <Heading level={2}>AI 에이전트에게 알려 주기</Heading>
        <p className="text-sm text-fg-muted">
          {`${origin}/llms.txt 는 이 문서를 AI가 읽기 좋은 글로 바꾼 것입니다. 로그인한 사람만 열 수 있으니, 에이전트에게는 아래 버튼으로 복사해 붙여 넣어 주세요.`}
        </p>
        <div>
          <CopyButton text={buildLlmsTxt(origin)} label="llms.txt 내용 복사" />
        </div>
      </section>

      <Reference origin={origin} />
    </>
  );
}

function Reference({ origin }: { origin: string }) {
  return (
    <>
      <nav aria-label="목차" className="mb-8 flex flex-wrap gap-2">
        {[{ id: "auth", title: "인증" }, ...API_SECTIONS, { id: "errors", title: "오류" }].map((s) => (
          <a
            key={s.id}
            href={`#${s.id}`}
            className="rounded-full border border-line px-3 py-1 text-sm text-fg-muted transition-colors hover:bg-raised hover:text-fg"
          >
            {s.title}
          </a>
        ))}
      </nav>
      <ApiAuth origin={origin} />
      {API_SECTIONS.map((section) => (
        <section key={section.id} id={section.id} className="mb-10 flex scroll-mt-28 flex-col gap-3">
          <Heading level={2}>{section.title}</Heading>
          <ApiEndpoints section={section} origin={origin} />
        </section>
      ))}
      <ApiErrors />
    </>
  );
}

/* The pieces below also make up the public docs (/docs/api, /docs/api/<section>). */

export function ApiAuth({ origin }: { origin: string }) {
  return (
    <section id="auth" className="mb-10 flex scroll-mt-28 flex-col gap-3">
      <Heading level={2}>인증</Heading>
      <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm text-fg-muted">
        {authRules(origin).map((rule) => (
          <li key={rule}>
            <RuleText text={rule} />
          </li>
        ))}
      </ul>
      <div>
        <Button label="토큰 만들기" variant="primary" size="sm" href="/tokens?new=1" />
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
      <Heading level={2}>오류</Heading>
      <p className="text-sm text-fg-muted">
        <RuleText text={'오류는 `{"detail": "설명"}` 형태의 JSON으로 옵니다.'} />
      </p>
      <StatusTable rows={ERROR_CODES} />
    </section>
  );
}

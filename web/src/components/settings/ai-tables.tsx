"use client";

import type { ReactNode } from "react";

import { DataTable, type TableColumn } from "@/components/app/data-table";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { AiSettings as Ai, ProviderId } from "@/lib/api/ai";
import type { UsageRow } from "@/lib/api/memory";
import { formatNumber, formatRelative } from "@/lib/format";

import { CompanyName, nameOf } from "./ai-parts";
import { keyRows, workRows, type KeyRow, type KeyState, type PickedWork, type WorkRow, type WorkState } from "./ai-rows";

/** What the calls are counted over. */
export const CALL_DAYS = 7;

/** The two tables stand over each other, so their columns share one set of widths. */
const WIDTH = { second: 130, third: 200, calls: 96, state: 104, actions: 144 };

const None = ({ children }: { children: ReactNode }) => <span className="text-fg-faint">{children}</span>;
const Calls = ({ n }: { n: number | null }) => <span className="tabular-nums">{n === null ? "-" : formatNumber(n)}</span>;

const callColumn = <T extends { calls: number | null }>(): TableColumn<T> => ({
  key: "calls",
  header: `${CALL_DAYS}일 호출`,
  width: WIDTH.calls,
  align: "end",
  renderCell: (row) => <Calls n={row.calls} />,
});
/** "넣기" is as wide as "바꾸기", so the buttons stand in one line. */
const ACTION_WIDTH = "min-w-15";
const ACTIONS = { key: "actions", header: <span className="sr-only">할 일</span>, width: WIDTH.actions, align: "end" } as const;

/** A row where the columns do not fit: what it is and how it stands, then the rest and its buttons. */
function Narrow({ name, state, details, actions }: { name: ReactNode; state: ReactNode; details: ReactNode; actions: ReactNode }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1">
      <span className="min-w-0 truncate">{name}</span>
      <span className="justify-self-end">{state}</span>
      <span className="flex min-w-0 flex-wrap items-center gap-x-2.5 text-fg-muted">{details}</span>
      <span className="flex min-h-7 items-center justify-end">{actions}</span>
    </div>
  );
}

const WORK_STATE: Record<Exclude<WorkState, "indexing">, { label: string; variant: BadgeVariant }> = {
  on: { label: "켜짐", variant: "success" },
  stopped: { label: "멈춤", variant: "destructive" },
  off: { label: "꺼짐", variant: "destructive" },
  unused: { label: "안 씀", variant: "default" },
};

/** The work AI does, a row each: whose model does it, how often, and the button to change it. */
export function WorkTable({ ai, usage, onPick, onSetup }: { ai: Ai; usage?: UsageRow[]; onPick: (work: PickedWork) => void; onSetup: () => void }) {
  const company = (row: WorkRow) => (row.company ? <CompanyName provider={row.company} /> : <None>없음</None>);
  const model = (row: WorkRow) => (row.model ? <span title={row.model}>{row.model}</span> : <None>정하지 않음</None>);
  const state = (row: WorkRow) => {
    if (row.state === "indexing" && ai.switching) {
      const { done, total } = ai.switching;
      return <Badge variant="info">색인 {Math.floor((100 * done) / Math.max(total, 1))}%</Badge>;
    }
    const { label, variant } = WORK_STATE[row.state === "indexing" ? "on" : row.state];
    return <Badge variant={variant}>{label}</Badge>;
  };
  const rankers = ai.providers.filter((p) => p.rerank).map(nameOf).join(", ");
  const actions = (row: WorkRow) => {
    const { id } = row;
    if (id === "rerank") return <None>{row.model ? "자동" : `${rankers} 키 필요`}</None>;
    return (
      <Button
        variant="outline"
        size="sm"
        className={ACTION_WIDTH}
        aria-label={row.model ? `${row.name} 모델 바꾸기` : `${row.name} 회사 고르기`}
        onClick={() => (row.model ? onPick(id) : onSetup())}
      >
        {row.model ? "바꾸기" : "고르기"}
      </Button>
    );
  };
  const columns: TableColumn<WorkRow>[] = [
    {
      key: "name",
      header: "하는 일",
      renderCell: (row) => (
        <>
          <span className="font-semibold">{row.name}</span>
          {/* Where it would be cut short, the name alone says enough. */}
          <span className="ml-2.5 text-fg-muted max-xl:hidden">{row.about}</span>
        </>
      ),
    },
    { key: "company", header: "회사", width: WIDTH.second, renderCell: company },
    { key: "model", header: "모델", width: WIDTH.third, renderCell: model },
    callColumn(),
    { key: "state", header: "상태", width: WIDTH.state, renderCell: state },
    { ...ACTIONS, renderCell: actions },
  ];
  return (
    <DataTable
      isBare
      label="AI 모델"
      rows={workRows(ai, usage)}
      columns={columns}
      rowKey={(row) => row.id}
      renderNarrow={(row) => (
        <Narrow
          name={<span className="font-semibold">{row.name}</span>}
          state={state(row)}
          details={
            <>
              {company(row)}
              {row.model ? <span className="break-all">{row.model}</span> : null}
            </>
          }
          actions={actions(row)}
        />
      )}
    />
  );
}

export const KEY_STATE: Record<KeyState, { label: string; variant: BadgeVariant }> = {
  ok: { label: "정상", variant: "success" },
  no_credit: { label: "잔액 없음", variant: "destructive" },
  key_refused: { label: "키 거절", variant: "destructive" },
  rate_limited: { label: "한도 초과", variant: "warning" },
  unreachable: { label: "연결 안 됨", variant: "warning" },
  other: { label: "확인 실패", variant: "warning" },
  used: { label: "쓰는 중", variant: "success" },
  idle: { label: "안 씀", variant: "default" },
  none: { label: "키 없음", variant: "default" },
  broken: { label: "열 수 없음", variant: "destructive" },
};

/** Every company's key, a row each: where it is used, and the buttons to give, change and remove it. */
export function KeyTable({
  ai,
  usage,
  onEdit,
  onRemove,
}: {
  ai: Ai;
  usage?: UsageRow[];
  onEdit: (provider: ProviderId) => void;
  onRemove: (provider: ProviderId) => void;
}) {
  const keyText = ({ provider: { key } }: KeyRow) => (!key ? <None>없음</None> : key.source === "env" ? "환경 변수" : `····${key.hint}`);
  const works = (row: KeyRow) => {
    const text = row.works.length ? row.works.join(", ") : `${row.could.join(", ")}에 쓸 수 있음`;
    return (
      <span title={text} className={row.works.length ? undefined : "text-fg-faint"}>
        {text}
      </span>
    );
  };
  const state = (row: KeyRow) => {
    // A company at work without a key: that work has stopped.
    const variant = row.state === "none" && row.works.length ? "destructive" : KEY_STATE[row.state].variant;
    const { status } = row.provider;
    return (
      <Badge variant={variant} title={status ? `${formatRelative(status.at)} 받은 답` : undefined}>
        {KEY_STATE[row.state].label}
      </Badge>
    );
  };
  const actions = ({ provider }: KeyRow) => {
    if (!ai.can_save_keys) return null;
    const verb = provider.key ? "바꾸기" : "넣기";
    return (
      <span className="inline-flex items-center gap-1">
        {provider.key?.source === "saved" ? (
          <Button variant="ghost" size="sm" className="text-fg-muted" aria-label={`${nameOf(provider)} 키 지우기`} onClick={() => onRemove(provider.id)}>
            지우기
          </Button>
        ) : null}
        <Button variant="outline" size="sm" className={ACTION_WIDTH} aria-label={`${nameOf(provider)} 키 ${verb}`} onClick={() => onEdit(provider.id)}>
          {verb}
        </Button>
      </span>
    );
  };
  const columns: TableColumn<KeyRow>[] = [
    { key: "name", header: "회사", renderCell: (row) => <CompanyName provider={row.provider} className="font-semibold" /> },
    { key: "key", header: "키", width: WIDTH.second, renderCell: keyText },
    { key: "works", header: "쓰는 곳", width: WIDTH.third, renderCell: works },
    callColumn(),
    { key: "state", header: "상태", width: WIDTH.state, renderCell: state },
    { ...ACTIONS, renderCell: actions },
  ];
  return (
    <DataTable
      isBare
      label="API 키"
      rows={keyRows(ai, usage)}
      columns={columns}
      rowKey={(row) => row.provider.id}
      renderNarrow={(row) => (
        <Narrow
          name={<CompanyName provider={row.provider} className="font-semibold" />}
          state={state(row)}
          details={
            <>
              <span className="text-fg">{keyText(row)}</span>
              {works(row)}
            </>
          }
          actions={actions(row)}
        />
      )}
    />
  );
}

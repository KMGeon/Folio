import type { Sequence } from "@/lib/site/sequence";

const COLUMN = 156;
const ROW = 52;
const TOP = 64;

/** Who sends what to whom, top to bottom. Wider than a phone: it scrolls sideways there. */
export function SequenceDiagram({ sequence }: { sequence: Sequence }) {
  const { people, messages } = sequence;
  const width = people.length * COLUMN;
  const height = TOP + messages.length * ROW + 8;
  const x = (i: number) => COLUMN * (i + 0.5);
  const told = messages.map((m) => `${people[m.from]}에서 ${people[m.to]}(으)로: ${m.text}`).join(". ");
  return (
    <div className="overflow-x-auto bg-surface p-3 shadow-[inset_0_0_0_2px_#35624f]">
      <svg role="img" aria-label={told} viewBox={`0 0 ${width} ${height}`} width={width} height={height} className="mx-auto block text-fg">
        {people.map((name, i) => (
          <g key={name}>
            <line x1={x(i)} x2={x(i)} y1={36} y2={height} className="stroke-line-strong" />
            <rect x={x(i) - 66} y={4} width={132} height={32} strokeWidth={2} className="fill-moss stroke-olive" />
            <text x={x(i)} y={25} textAnchor="middle" fontSize={13} fontWeight={600} fill="currentColor">
              {name}
            </text>
          </g>
        ))}
        {messages.map((m, i) => {
          const y = TOP + i * ROW + 24;
          const way = m.to > m.from ? 1 : -1;
          const end = x(m.to) - way * 2;
          return (
            <g key={i}>
              <text
                x={(x(m.from) + x(m.to)) / 2}
                y={y - 9}
                textAnchor="middle"
                fontSize={12}
                fill="currentColor"
                strokeWidth={5}
                paintOrder="stroke"
                className="stroke-surface"
              >
                {m.text}
              </text>
              <line
                x1={x(m.from)}
                x2={end}
                y1={y}
                y2={y}
                stroke="currentColor"
                strokeWidth={1.5}
                strokeDasharray={m.dashed ? "5 4" : undefined}
              />
              <path d={`M${end} ${y}l${-way * 8} -4v8z`} fill="currentColor" />
            </g>
          );
        })}
      </svg>
    </div>
  );
}

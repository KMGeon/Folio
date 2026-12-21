import { Mail } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";

import { DomainDot } from "@/components/app/domain-tone";
import { SAMPLE_MEMORIES } from "@/lib/landing/samples";
import { cn } from "@/lib/utils";

/**
 * The scroll story at the top of the landing page. Every scene sits in the same
 * sticky stage; the story's scroll progress `--p` (set by `ScrollRoot`) fades each one
 * in and out through the `.scrub` CSS class, so nothing re-renders while
 * scrolling. All content is made up, like the sample memories.
 */

/**
 * Marks the tall element the story scrolls through. Lives here, not in the
 * client-only `scroll-progress`, because the server-rendered screen sets it.
 */
export const STORY_ATTR = "data-scroll-story";

/** Screens of scrolling: one per scene, the first one already on screen. */
export const STORY_SCENES = 5;

/** When a piece shows: fades in over p a→b, out over c→d (scroll progress 0..1). */
type Span = { a: number; b: number; c?: number; d?: number };

/** Scene `i` is centred at progress i / (scenes - 1). */
export function sceneSpan(i: number, stagger = 0): Span {
  const step = 1 / (STORY_SCENES - 1);
  const centre = i * step;
  const first = i === 0;
  const last = i === STORY_SCENES - 1;
  return {
    a: first ? -2 : centre - step * 0.55 + stagger,
    b: first ? -1 : centre - step * 0.2 + stagger,
    c: last ? 2 : centre + step * 0.25,
    d: last ? 3 : centre + step * 0.5,
  };
}

/** Inline variables for `.scrub`. */
export function scrub(span: Span, extra?: Record<string, string | number>): CSSProperties {
  return {
    "--a": span.a,
    "--b": span.b,
    "--c": span.c ?? 2,
    "--d": span.d ?? 3,
    ...extra,
  } as CSSProperties;
}

const EYEBROW = "text-[11px] font-medium tracking-[0.12em] text-fg-muted";

/** One scene: copy on the left, a picture on the right, both in the sticky stage. */
function Scene({
  index,
  eyebrow,
  title,
  body,
  children,
}: {
  index: number;
  eyebrow: string;
  title: ReactNode;
  body: string;
  children?: ReactNode;
}) {
  const span = sceneSpan(index);
  return (
    <section
      aria-label={eyebrow}
      className="pointer-events-none absolute inset-0 flex flex-col justify-center gap-4 lg:flex-row lg:items-center lg:justify-start"
    >
      <div className="scrub max-w-sm" style={scrub(span)}>
        <p className={EYEBROW}>{eyebrow}</p>
        <h2 className="mt-3 text-[22px] font-medium leading-[1.25] tracking-tight lg:mt-4 lg:text-[26px] xl:text-[32px]">
          {title}
        </h2>
        <p className="mt-3 text-[13px] leading-relaxed text-fg-muted lg:mt-4 lg:text-sm">{body}</p>
      </div>
      {children ? (
        // Phones: the picture sits under the copy, a little smaller. Wide screens: on the right.
        <div className="flex h-[min(52svh,380px)] items-center justify-center lg:absolute lg:inset-y-0 lg:right-0 lg:left-[46%] lg:h-auto">
          <div className="max-lg:scale-[0.74]">{children}</div>
        </div>
      ) : null}
    </section>
  );
}

/** Where each note card floats in the 메모 scene, and which agent wrote it. */
const NOTE_SPOTS = [
  { x: "-90px", y: "-120px", r: "-3deg", agent: "Claude Code" },
  { x: "70px", y: "-40px", r: "2deg", agent: "Codex" },
  { x: "-60px", y: "50px", r: "1.5deg", agent: "Antigravity" },
  { x: "90px", y: "135px", r: "-2deg", agent: "Hermes" },
];

function NotesPicture() {
  return (
    <div className="relative h-[420px] w-[340px]">
      {SAMPLE_MEMORIES.map((memory, i) => {
        const spot = NOTE_SPOTS[i];
        return (
          <div
            key={memory.text}
            className="scrub scrub-drift absolute top-1/2 left-1/2 w-64 rounded-xl border border-line bg-white/[0.06] px-4 py-3 backdrop-blur-md"
            style={scrub(sceneSpan(1, i * 0.018), {
              "--x": spot.x,
              "--y": spot.y,
              "--r": spot.r,
            })}
          >
            <div className="flex items-center gap-2 text-[11px] text-fg-muted">
              <DomainDot domain={memory.domain} className="size-1.5" />
              <span>메모</span>
              <span className="ml-auto font-mono">{spot.agent}</span>
            </div>
            <p className="mt-1.5 line-clamp-2 text-[13px] leading-snug">{memory.text}</p>
          </div>
        );
      })}
    </div>
  );
}

const PAGE_LINES = [
  "배포 전에는 테스트를 모두 돌린다",
  "실패가 하나라도 있으면 배포하지 않는다",
  "새 기능은 작은 단위로 나눠 올린다",
  "리뷰는 하루 안에 끝낸다",
];

function PagePicture() {
  const span = sceneSpan(2);
  return (
    <div className="scrub w-80 rounded-2xl border border-line bg-white/[0.06] p-5 backdrop-blur-md" style={scrub(span)}>
      <div className="flex items-center gap-2 text-[11px] text-fg-muted">
        <span>페이지</span>
        <span className="ml-auto flex gap-1">
          {["v1", "v2", "v3"].map((v, i) => (
            <span
              key={v}
              className="scrub rounded-full border border-line px-1.5 py-px font-mono"
              style={scrub({ a: span.a + 0.03 + i * 0.03, b: span.a + 0.06 + i * 0.03 }, { "--rise": "0px" })}
            >
              {v}
            </span>
          ))}
        </span>
      </div>
      <p className="mt-3 font-serif text-xl italic">작업 방식</p>
      <ul className="mt-3 space-y-2 text-[13px]">
        {PAGE_LINES.map((line, i) => (
          <li
            key={line}
            className="scrub flex items-start gap-2"
            style={scrub({ a: span.a + i * 0.02, b: span.b + i * 0.02 }, { "--rise": "10px" })}
          >
            <span aria-hidden className="mt-1.5 size-1 shrink-0 rounded-full bg-brand" />
            {line}
          </li>
        ))}
      </ul>
      <p className="mt-4 border-t border-line pt-3 text-[11px] text-fg-muted">드림이 메모 4개를 모아 정리함</p>
    </div>
  );
}

function BriefPicture() {
  const span = sceneSpan(3);
  return (
    <div className="scrub w-80 rounded-2xl border border-line bg-black/50 p-5 font-mono text-[12px] backdrop-blur-md" style={scrub(span)}>
      <p className="text-fg-muted">$ claude</p>
      <p className="mt-2 text-brand">● 세션 시작: 브리프를 넣었습니다</p>
      <div className="mt-4 space-y-1.5 text-fg-muted">
        <p>
          <span className="text-fg">USER</span> · 말투, 일하는 방식, 도구
        </p>
        <p>
          <span className="text-fg">MEMORY</span> · 지금 하는 일, 최근 결정
        </p>
      </div>
      <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-white/10">
        <div
          className="scrub-vars brief-meter h-full rounded-full bg-brand"
          style={scrub({ a: span.b - 0.02, b: span.b + 0.06 })}
        />
      </div>
      <p className="mt-2 flex justify-between text-[11px] text-fg-muted">
        <span>합쳐서</span>
        <span>4,000자 안</span>
      </p>
    </div>
  );
}

function InboxPicture() {
  const span = sceneSpan(4);
  return (
    <div className="scrub w-[340px]" style={scrub(span)}>
      <div className="flex items-center justify-between font-mono text-[12px]">
        <span className="rounded-full border border-line bg-white/[0.06] px-3 py-1.5">Claude Code</span>
        <span className="rounded-full border border-line bg-white/[0.06] px-3 py-1.5">Hermes</span>
      </div>
      <div className="relative mt-4 h-10">
        <div aria-hidden className="absolute top-1/2 right-6 left-6 border-t border-dashed border-line" />
        <span
          style={scrub({ a: span.b - 0.01, b: span.b + 0.04 })}
          className="scrub-vars letter absolute top-1/2 left-6 flex size-8 items-center justify-center rounded-full bg-brand text-black">
          <Mail aria-hidden className="size-4" />
        </span>
      </div>
      <div className="mt-4 space-y-2 text-[13px]">
        <p className="w-fit rounded-xl rounded-tl-sm border border-line bg-white/[0.06] px-3 py-2">
          배포 설정 바뀐 거 확인해 줄래?
        </p>
        <p
          className="scrub ml-auto w-fit rounded-xl rounded-tr-sm bg-brand/20 px-3 py-2"
          style={scrub({ a: span.b + 0.04, b: span.b + 0.07 }, { "--rise": "8px" })}
        >
          확인했어요. 그대로 두면 됩니다.
        </p>
      </div>
    </div>
  );
}

/** The scenes after the opening one, stacked in the sticky stage. */
export function StoryScenes() {
  return (
    <>
      <Scene
        index={1}
        eyebrow="01 · 메모"
        title={
          <>
            대화가 끝나도
            <br />
            기억은 남습니다.
          </>
        }
        body="에이전트와 나눈 대화에서 남길 만한 사실을 뽑아 메모로 적습니다. 원문은 지우지 않고 덧붙이기만 합니다."
      >
        <NotesPicture />
      </Scene>
      <Scene
        index={2}
        eyebrow="02 · 페이지"
        title={
          <>
            흩어진 메모는
            <br />
            주제별 페이지로.
          </>
        }
        body="드림이 비슷한 메모를 모아 한 페이지로 정리합니다. 고칠 때마다 버전이 남아 언제든 되돌릴 수 있습니다."
      >
        <PagePicture />
      </Scene>
      <Scene
        index={3}
        eyebrow="03 · 브리프"
        title={
          <>
            다음 세션은
            <br />
            <span className="text-brand">알고</span> 시작합니다.
          </>
        }
        body="꼭 필요한 것만 짧게 줄여 세션이 열릴 때 먼저 건넵니다. 같은 설명을 두 번 하지 않아도 됩니다."
      >
        <BriefPicture />
      </Scene>
      <Scene
        index={4}
        eyebrow="04 · 우편함"
        title={
          <>
            에이전트끼리
            <br />
            직접 주고받습니다.
          </>
        }
        body="복사해서 나르던 내용을 우편함으로 보냅니다. 답장이 오면 쉬던 세션이 깨어납니다."
      >
        <InboxPicture />
      </Scene>
    </>
  );
}

/** The chapter rail at the bottom of the spine; its line fills as the page scrolls. */
export function StoryRail() {
  const marks = ["메모", "페이지", "브리프", "우편함"];
  return (
    <div aria-hidden className="flex items-center gap-3 text-[11px] text-fg-muted sm:gap-4">
      {marks.map((mark, i) => (
        <span key={mark} className="scrub-vars rail-mark flex items-center gap-1.5" style={scrub(sceneSpan(i + 1))}>
          <span className="font-mono tabular-nums">{String(i + 1).padStart(2, "0")}</span>
          <span className="max-sm:hidden">{mark}</span>
        </span>
      ))}
      <span className="relative h-px flex-1 bg-white/10 sm:ml-2">
        <span className="rail-fill absolute inset-y-0 left-0 bg-brand" />
      </span>
    </div>
  );
}

/** "Scroll" hint under the opening scene; gone once the story starts moving. */
export function ScrollHint({ className }: { className?: string }) {
  return (
    <p className={cn("scrub flex items-center gap-2 text-[11px] tracking-[0.12em] text-fg-muted", className)} style={scrub({ a: -2, b: -1, c: 0.01, d: 0.05 })}>
      <span className="scroll-hint-dot" aria-hidden />
      스크롤해서 둘러보기
    </p>
  );
}

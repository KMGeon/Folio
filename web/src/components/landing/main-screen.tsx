import { ShieldCheck } from "lucide-react";

import { LoginForm } from "@/app/login/login-form";
import { Brand } from "@/components/app/brand";
import { DomainDot } from "@/components/app/domain-tone";
import { DOMAIN_LABELS } from "@/lib/format";
import { SAMPLE_MEMORIES, type SampleMemory } from "@/lib/landing/samples";
import { cn } from "@/lib/utils";

import { LandingSky } from "./landing-sky";
import { ScrollRoot } from "./scroll-progress";
import { STORY_SCENES, ScrollHint, StoryRail, StoryScenes, sceneSpan, scrub } from "./story";

/** Matches Tailwind's `lg`: the spine (and its 3D sky) only shows from here up. */
const WIDE = "(min-width: 1024px)";
/** Moves the galaxy's bright core to the right of the copy. */
const GALAXY_SHIFT = 0.24;

/** Latin eyebrow in the mono face. */
const EYEBROW = "font-mono text-[11px] uppercase tracking-[0.2em] text-fg-muted";
/**
 * Korean labels in the eyebrow's place. The mono stack has no Hangul, so Korean
 * would fall back to a sans face with mono-width spaces and look scattered;
 * Pretendard with light tracking keeps the same quiet rhythm.
 */
const LABEL = "text-[11px] font-medium tracking-[0.12em] text-fg-muted";

/**
 * The public main screen, shown at `/` and `/login`: a wide product spine on
 * the left, the sign-in form on the right. From 1024px up the spine is a scroll
 * story: it is `STORY_SCENES` screens tall, its stage sticks to the viewport and
 * the scenes (made-up examples only) change as the page scrolls, while the
 * sign-in column stays put. Uses no server data and calls no `/api/*`; the sky
 * behind the spine loads after the text is on screen. Below 1024px only the
 * sign-in column shows.
 */
export function MainScreen() {
  return (
    <ScrollRoot className="grid min-h-svh bg-body text-fg lg:grid-cols-[1.05fr_minmax(0,460px)]">
      <ProductSpine />
      <SignInPanel />
    </ScrollRoot>
  );
}

function Wordmark() {
  return (
    <div className="flex items-center gap-2.5">
      <span className="flex size-8 items-center justify-center">
        <Brand decorative className="size-6" />
      </span>
      <span className="font-serif text-xl italic leading-none">folio</span>
    </div>
  );
}

function ProductSpine() {
  const projects = new Set(SAMPLE_MEMORIES.map((m) => m.project)).size;

  return (
    <section
      className="on-space relative isolate hidden border-r border-line bg-space lg:block"
      style={{ height: `${STORY_SCENES * 100}svh` }}
    >
      <div className="sticky top-0 h-svh overflow-hidden">
        <LandingSky media={WIDE} shift={GALAXY_SHIFT} />
        {/* Darkens the lower left so the copy and the list stay readable over the sky. */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-linear-to-tr from-space via-space/55 to-transparent"
        />

        <div className="relative flex h-full flex-col p-12 xl:p-16">
          <Wordmark />

          <div className="relative flex flex-1 flex-col justify-center py-12">
            <div className="scrub max-w-md" style={scrub(sceneSpan(0))}>
              <p className={EYEBROW}>MEMORY&nbsp;·&nbsp;FOR AGENTS</p>
              <h1 className="mt-4 text-[26px] font-medium leading-[1.25] tracking-tight xl:text-[32px]">
                에이전트가 남긴 기억을{" "}
                <br />
                한곳에서 <span className="text-brand">읽습니다</span>.
              </h1>
              <p className="mt-4 text-sm leading-relaxed text-fg-muted">
                코딩 에이전트가 일하며 남긴 기억을 한곳에 모읍니다. 영역과 프로젝트별로 찾아 읽고,
                틀린 기억은 바로 고칩니다.
              </p>

              <div className="mt-9">
                <p id="sample-memories" className={LABEL}>
                  최근 기억 (예시)
                </p>
                <ol aria-labelledby="sample-memories" className="mt-3 space-y-px">
                  {SAMPLE_MEMORIES.map((memory, i) => (
                    <SampleRow key={memory.text} index={i + 1} memory={memory} />
                  ))}
                </ol>
              </div>

              <div className="mt-5 flex items-center gap-4 border-t border-line pt-4 text-xs">
                <span className="text-fg-muted">
                  기억 {SAMPLE_MEMORIES.length}개 · 프로젝트 {projects}개
                </span>
                <span className="ml-auto flex items-center gap-3 text-fg-muted">
                  {Object.entries(DOMAIN_LABELS).map(([domain, label]) => (
                    <span key={domain} className="flex items-center gap-1.5">
                      <DomainDot domain={domain} className="size-1.5" />
                      {label}
                    </span>
                  ))}
                </span>
              </div>
              <ScrollHint className="mt-8" />
            </div>
            <StoryScenes />
          </div>

          <div className="flex items-center gap-8">
            <p className={cn(LABEL, "shrink-0 text-fg-muted/70")}>에이전트를 위한 자체 호스팅 기억 저장소</p>
            <div className="flex-1">
              <StoryRail />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function SampleRow({ index, memory }: { index: number; memory: SampleMemory }) {
  return (
    <li className="flex items-center gap-3 rounded-md px-3 py-2.5 transition-colors hover:bg-raised/60">
      <span className="w-5 shrink-0 font-mono text-xs tabular-nums text-fg-muted/60">
        {String(index).padStart(2, "0")}
      </span>
      <DomainDot domain={memory.domain} className="size-1.5" />
      <div className="min-w-0 flex-1">
        <div className="truncate text-[13px] font-medium">{memory.text}</div>
        <div className="mt-0.5 truncate text-xs text-fg-muted">
          {memory.project} · {memory.category}
        </div>
      </div>
      <span className="shrink-0 text-xs tabular-nums text-fg-muted">{memory.when}</span>
    </li>
  );
}

function SignInPanel() {
  return (
    <section className="flex items-center justify-center p-4 sm:p-6 lg:sticky lg:top-0 lg:h-svh lg:self-start">
      <div className="w-full max-w-sm">
        {/* The spine (and its wordmark) is hidden on narrow screens, so the brand shows here. */}
        <div className="lg:hidden">
          <Wordmark />
        </div>

        <div className="mt-10 lg:mt-0">
          <p className={LABEL}>로그인</p>
          <h2 className="mt-2.5 text-2xl font-medium leading-[1.2] tracking-tight">
            <span className="font-serif italic">folio</span> 시작하기
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-fg-muted">
            등록된 Google 계정으로 로그인합니다.
          </p>
        </div>

        <div className="signin-glow mt-8">
          <LoginForm />
        </div>

        <div className="mt-3 flex items-start gap-2 text-xs leading-relaxed text-fg-muted">
          <ShieldCheck aria-hidden className="mt-px size-3.5 shrink-0 text-brand" />
          <span>기억은 내 서버에만 저장됩니다. 로그인하지 않으면 어떤 기억도 보이지 않습니다.</span>
        </div>

        <p className="mt-10 border-t border-line pt-6 text-center text-xs leading-relaxed text-fg-faint">
          가입은 열려 있지 않습니다. 계정이 필요하면 관리자에게 문의하세요.
        </p>
      </div>
    </section>
  );
}

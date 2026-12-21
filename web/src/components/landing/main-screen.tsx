import { ShieldCheck } from "lucide-react";
import { Fragment, type CSSProperties } from "react";

import { LoginForm } from "@/app/login/login-form";
import { Brand } from "@/components/app/brand";

import { AutoTour } from "./auto-tour";
import { LiveFeed } from "./live-feed";
import { NightLibrary } from "./night-library";
import { ScrollRoot } from "./scroll-progress";
import { STORY_ATTR, STORY_SCENES, ScrollHint, StoryRail, StoryScenes, sceneSpan, scrub } from "./story";

/** Delay for an `.intro` piece of the opening. */
const delay = (ms: number) => ({ "--d": `${ms}ms` }) as CSSProperties;

/** Latin eyebrow in the mono face. */
const EYEBROW = "font-mono text-[11px] uppercase tracking-[0.2em] text-fg-muted";
/**
 * Korean labels in the eyebrow's place. The mono stack has no Hangul, so Korean
 * would fall back to a sans face with mono-width spaces and look scattered;
 * Pretendard with light tracking keeps the same quiet rhythm.
 */
const LABEL = "text-[11px] font-medium tracking-[0.12em] text-fg-muted";

/**
 * The public main screen, shown at `/` and `/login`, dark all the way down,
 * over a moving night view of Seoul from a library window (`NightLibrary`). It opens
 * empty, then the pieces arrive one after another and a live feed starts
 * typing made-up memories. A scroll story follows: a stage
 * `STORY_SCENES` screens tall that sticks to the viewport while its scenes
 * change, and that plays by itself (`AutoTour`) until the visitor takes over.
 * The sign-in comes last; a link at the top jumps straight to it. Uses no
 * server data and calls no `/api/*`. On phones the story plays too, with each
 * picture under its copy instead of beside it.
 */
export function MainScreen() {
  return (
    <ScrollRoot className="on-space relative isolate min-h-svh bg-space text-fg">
      <NightLibrary />
      <ScrollStory />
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

function ScrollStory() {
  return (
    <section
      {...{ [STORY_ATTR]: "" }}
      className="relative"
      style={{ height: `${STORY_SCENES * 100}svh` }}
    >
      <div className="sticky top-0 h-svh overflow-hidden">
        <div className="relative flex h-full flex-col p-5 sm:p-8 lg:p-12 xl:p-16">
          <div className="flex items-center justify-between">
            <div className="intro" style={delay(200)}>
              <Wordmark />
            </div>
            <a
              href="#sign-in"
              className="intro rounded-full border border-line px-4 py-1.5 text-xs text-fg-muted transition-colors hover:border-fg-muted hover:text-fg"
              style={delay(1400)}
            >
              로그인
            </a>
          </div>

          <div className="relative flex flex-1 flex-col justify-center py-6 lg:py-12">
            <div className="scrub flex flex-col gap-6 lg:block" style={scrub(sceneSpan(0))}>
              <div className="max-w-md">
                <p className={`${EYEBROW} intro`} style={delay(500)}>
                  MEMORY&nbsp;·&nbsp;FOR AGENTS
                </p>
                <h1 className="mt-3 text-[26px] font-medium leading-[1.2] tracking-tight sm:text-[30px] lg:mt-4 xl:text-[40px]">
                  <Words from={700} text="에이전트가 남긴 기억을" />{" "}
                  <br />
                  <Words from={1000} text="한곳에서" />{" "}
                  <span className="intro inline-block text-brand" style={delay(1150)}>
                    읽습니다
                  </span>
                  <span className="intro inline-block" style={delay(1250)}>
                    .
                  </span>
                </h1>
                <p className="intro mt-4 text-[13px] leading-relaxed text-fg-muted lg:mt-5 lg:text-sm" style={delay(1500)}>
                  코딩 에이전트가 일하며 남긴 기억을 한곳에 모읍니다. 영역과 프로젝트별로 찾아 읽고,
                  틀린 기억은 바로 고칩니다.
                </p>
                <div className="intro mt-10 max-lg:hidden" style={delay(2200)}>
                  <ScrollHint />
                </div>
              </div>
              <div
                className="intro flex justify-center lg:absolute lg:inset-y-0 lg:right-0 lg:left-[46%] lg:items-center"
                style={delay(1900)}
              >
                <LiveFeed />
              </div>
            </div>
            <StoryScenes />
          </div>

          <div className="intro flex items-center gap-3 sm:gap-6" style={delay(2000)}>
            <div className="flex-1">
              <StoryRail />
            </div>
            <AutoTour />
          </div>
        </div>
      </div>
    </section>
  );
}

/** Words that arrive one by one in the opening; the spaces stay real text. */
function Words({ text, from }: { text: string; from: number }) {
  const words = text.split(" ");
  return words.map((word, i) => (
    <Fragment key={i}>
      <span className="intro inline-block" style={delay(from + i * 110)}>
        {word}
      </span>
      {i < words.length - 1 ? " " : null}
    </Fragment>
  ));
}

/** The last screen: a closing line and the sign-in card, on the same dark sky. */
function SignInPanel() {
  return (
    <section
      id="sign-in"
      className="relative flex min-h-svh flex-col p-4 sm:p-6 lg:grid lg:grid-cols-[1fr_minmax(0,420px)] lg:items-center lg:gap-16 lg:p-12 xl:p-16"
    >
      <div className="max-w-md pt-10 lg:pt-0">
        <p className={LABEL}>시작하기</p>
        <p className="mt-3 text-[22px] font-medium leading-[1.25] tracking-tight lg:mt-4 lg:text-[26px] xl:text-[32px]">
          에이전트는 잊어도,
          <br />
          <span className="font-serif italic">folio</span>는 기억합니다.
        </p>
        <p className="mt-3 text-[13px] leading-relaxed text-fg-muted lg:mt-4 lg:text-sm">
          에이전트를 위한 자체 호스팅 기억 저장소. 기억은 내 서버 한 대에만 저장됩니다.
        </p>
      </div>

      <div style={delay(300)} className="intro my-auto w-full max-w-sm self-center rounded-2xl border border-line bg-white/[0.04] p-7 backdrop-blur-md lg:max-w-none">
        <p className={LABEL}>로그인</p>
        <h2 className="mt-2.5 text-2xl font-medium leading-[1.2] tracking-tight">
          <span className="font-serif italic">folio</span> 시작하기
        </h2>
        <p className="mt-3 text-sm leading-relaxed text-fg-muted">등록된 Google 계정으로 로그인합니다.</p>

        <div className="mt-8">
          <LoginForm />
        </div>

        <div className="mt-3 flex items-start gap-2 text-xs leading-relaxed text-fg-muted">
          <ShieldCheck aria-hidden className="mt-px size-3.5 shrink-0 text-brand" />
          <span>기억은 내 서버에만 저장됩니다. 로그인하지 않으면 어떤 기억도 보이지 않습니다.</span>
        </div>

        <p className="mt-8 border-t border-line pt-5 text-center text-xs leading-relaxed text-fg-muted">
          가입은 열려 있지 않습니다. 계정이 필요하면 관리자에게 문의하세요.
        </p>
      </div>
    </section>
  );
}

import Link from "next/link";

import { SiteFooter } from "@/components/site/site-footer";
import { SiteHeader } from "@/components/site/site-header";
import { landingText, type LandingText } from "@/lib/i18n/landing";
import type { Locale } from "@/lib/i18n/locale";
import { GITHUB_URL, HERO_ACTION } from "@/lib/site/menu";
import { cn } from "@/lib/utils";

import { AgentFace } from "./agent-face";
import { AgentMarks } from "./agent-marks";
import { BenchmarkBars } from "./benchmark-bars";
import { Command } from "./command";
import { ForestStage } from "./forest-stage";
import { MemoryNetwork } from "./memory-network";
import { Heading, Lines, PHONE_PLATE, PHONE_WIDE, PixelLink, TextLink, WRAP } from "./parts";
import { Evening, PixelScene } from "./pixel-scene";
import { SendLink } from "./send-link";

/**
 * The public landing page: evening in front of the library tree (what Folio is), then the network
 * its memories travel (how it works), the inbox, the benchmark and the install, all under the
 * same sky.
 * Its colours are its own and do not follow the light/dark switch. Uses no server data
 * and calls no `/api/*`.
 */
export function LandingPage({ locale }: { locale: Locale }) {
  const text = landingText(locale);
  return (
    <div data-landing className="bg-forest text-[15px] leading-[1.7] text-paper">
      {/* Over the evening sky, so it has no ground of its own. A phone keeps it in reach all the way down, on the night of the sky's top. */}
      <div className="absolute inset-x-0 top-0 z-40 max-md:fixed max-md:bg-forest">
        <div className={WRAP}>
          <SiteHeader locale={locale} signInHref="/login" installHref="#install" onLanding />
        </div>
      </div>
      <main>
        <Hero text={text.hero} />
        <MemoryNetwork locale={locale} />
        <Inbox text={text.inbox} />
        <Benchmark text={text.benchmark} />
        <Install text={text.install} />
        <End text={text.end} />
      </main>
      <SiteFooter locale={locale} />
    </div>
  );
}

function Hero({ text }: { text: LandingText["hero"] }) {
  return (
    <section>
      <ForestStage className="h-svh min-h-[680px] cursor-crosshair">
        <div className={cn(WRAP, "pt-[92px] md:pt-[clamp(100px,14svh,150px)]")}>
          <AgentMarks label={text.agents} />
          <h1 className="mt-5 font-pixel text-[30px] leading-[1.24] font-bold [text-shadow:0_4px_#0b1f24] min-[360px]:text-[36px] md:text-[72px]">
            <Lines of={text.title} />
          </h1>
          <p className="mt-4 mb-6 font-pixel text-[18px] md:mt-5 md:mb-7 md:max-w-[min(34em,48vw)]">{text.lead}</p>
          <div id={HERO_ACTION} className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <PixelLink href="#install" className={PHONE_WIDE}>{text.install}</PixelLink>
            {/* On a plate: in a low window the sun stands right behind it, on a phone the tree. */}
            <span className="bg-[#0f2a30e6] px-4 py-2.5 max-md:contents">
              <TextLink href="#paths" className={PHONE_PLATE}>{text.more}</TextLink>
            </span>
          </div>
        </div>
      </ForestStage>
    </section>
  );
}

function Inbox({ text }: { text: LandingText["inbox"] }) {
  const letter = "flex w-fit max-w-full items-center gap-3 p-3 pr-4 md:gap-4 md:p-4 md:pr-6 text-[15px] leading-[1.6] shadow-[0_0_0_3px_#17302a,6px_6px_0_3px_#17302a40]";
  return (
    <section id="inbox" className="relative isolate max-md:scroll-mt-6">
      <PixelScene name="mail" scale={3} label={text.picture} className="absolute inset-0 -z-10 size-full" />
      <div className={cn(WRAP, "grid items-end gap-8 pt-14 pb-[240px] md:pb-[290px] md:grid-cols-2 md:gap-16 md:pt-[110px]")}>
        <div>
          <Heading lines={text.title} />
          <p className="mt-4 max-w-[30em]">{text.lead}</p>
        </div>
        <div className="grid gap-5 md:gap-6">
          <div className={cn(letter, "bg-paper text-ink")}>
            <AgentFace name="Claude Code" />
            <p>
              <span className="block font-bold text-[#a34a2a]">Claude Code</span>
              {text.ask}
            </p>
          </div>
          <div className={cn(letter, "ml-auto flex-row-reverse bg-[#dcf3b8] pr-3 pl-4 md:pr-4 md:pl-6 text-ink")}>
            <AgentFace name="Hermes" />
            <p>
              <span className="block font-bold text-[#356b08]">Hermes</span>
              {text.answer}
            </p>
          </div>
          <div className={cn(letter, "bg-[#d9e9fb] text-ink")}>
            <AgentFace name="Muse" />
            <p>
              <span className="block font-bold text-[#0b4bb3]">Muse</span>
              {text.approval}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

function Benchmark({ text }: { text: LandingText["benchmark"] }) {
  return (
    <section id="benchmark" className="relative isolate py-14 max-md:scroll-mt-6 md:py-[110px]">
      <Evening name="night" />
      <div className={WRAP}>
        <Heading lines={text.title} />
        <p className="mt-4 max-w-[40em]">{text.lead}</p>
        <BenchmarkBars tokens={text.tokens} />
        <p className="mt-8 max-w-[52em] text-[15px] text-[#c5d6cb]">
          {text.note}{" "}
          <Link href="/docs/benchmark" className="pixel-focus border-b border-current">
            {text.method}
          </Link>
        </p>
      </div>
    </section>
  );
}

const START_SERVER = `curl -fsSL ${GITHUB_URL}/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd folio
./setup.sh`;
const CONNECT_CLAUDE = `claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory`;

function Install({ text }: { text: LandingText["install"] }) {
  return (
    <section id="install" className="relative isolate pt-14 pb-[200px] max-md:scroll-mt-6 md:pt-[110px] md:pb-[300px]">
      <Evening />
      <div className={cn(WRAP, "grid gap-10 lg:grid-cols-[5fr_7fr] lg:gap-[72px]")}>
        <div>
          <Heading lines={text.title} />
          <p className="mt-4">{text.lead}</p>
          <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[15px]">
            <dt className="font-pixel font-bold">{text.plugin}</dt>
            <dd>Claude Code, Codex, Antigravity</dd>
            <dt className="font-pixel font-bold">{text.mcp}</dt>
            <dd>{text.mcpAgents}</dd>
          </dl>
          {text.languages ? <p className="mt-6 text-[15px] text-[#c5d6cb]">{text.languages}</p> : null}
        </div>
        <ol className="grid min-w-0 gap-7">
          <li className="min-w-0">
            <h3 className="font-pixel text-[24px] leading-7 font-bold">{text.server}</h3>
            <p className="mt-1 mb-2.5 text-[15px] text-[#c5d6cb]">{text.needs}</p>
            <Command label={text.server} text={text.command}>{START_SERVER}</Command>
          </li>
          <li className="min-w-0">
            <h3 className="mb-2.5 font-pixel text-[24px] leading-7 font-bold">{text.connect}</h3>
            <Command label={text.connect} text={text.command}>{CONNECT_CLAUDE}</Command>
            <p className="mt-3 text-[15px]">
              {text.rest}{" "}
              <Link href="/docs/quickstart" className="pixel-focus border-b border-current">
                {text.restLink}
              </Link>
            </p>
          </li>
          <li className="md:hidden">
            <SendLink text={text.send} />
          </li>
        </ol>
      </div>
    </section>
  );
}

function End({ text }: { text: LandingText["end"] }) {
  return (
    <section className="relative h-[600px] overflow-hidden text-center md:h-[860px]">
      <PixelScene name="end" scale={5} phoneScale={4} className="absolute inset-0 size-full" />
      <div className={cn(WRAP, "relative pt-14 md:pt-[110px]")}>
        <Heading lines={text.title} className="max-md:text-[24px] lg:text-[60px]" />
        <p className="mt-3.5 mb-7 font-pixel text-[18px]">{text.lead}</p>
        <div className="flex flex-wrap items-center justify-center gap-x-6 gap-y-3">
          <PixelLink href="/docs/quickstart" className={PHONE_WIDE}>
            {text.start}
          </PixelLink>
          <TextLink href={GITHUB_URL} className={PHONE_PLATE}>{text.github}</TextLink>
        </div>
      </div>
    </section>
  );
}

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
import { MemoryLayers } from "./memory-layers";
import { Heading, LEAD, Lines, PHONE_PLATE, PHONE_WIDE, PixelLink, TextLink, WRAP } from "./parts";
import { Evening, PixelScene } from "./pixel-scene";
import { SendLink } from "./send-link";

/**
 * The public landing page: evening in front of the library tree (what Folio is), then the layers
 * a memory is kept in (how it works), the inbox, the benchmark and the install, all under the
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
        <MemoryLayers text={text.layers} />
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
        <div className={cn(WRAP, "pt-[88px] max-md:flex max-md:flex-col max-md:items-center max-md:text-center md:pt-[clamp(100px,14svh,150px)]")}>
          <AgentMarks label={text.agents} />
          <h1 className="mt-5 font-pixel text-[30px] leading-[1.24] font-bold [text-shadow:0_4px_#0b1f24] min-[360px]:text-[36px] md:text-[72px]">
            <Lines of={text.title} />
          </h1>
          <p className="mt-4 mb-6 font-pixel text-[18px] leading-[1.6] md:mt-5 md:mb-7 md:max-w-[min(34em,48vw)]">{text.lead}</p>
          <div id={HERO_ACTION} className="flex flex-wrap items-center gap-3 max-md:w-full md:gap-x-6">
            <PixelLink href="#install" className={PHONE_WIDE}>{text.install}</PixelLink>
            {/* On a plate: in a low window the sun stands right behind it, on a phone the tree. */}
            <span className="bg-[#0f2a30e6] px-4 py-2.5 max-md:contents">
              <TextLink href="#layers" className={PHONE_PLATE}>{text.more}</TextLink>
            </span>
          </div>
        </div>
      </ForestStage>
    </section>
  );
}

const LETTER = "flex w-fit max-w-full items-center gap-3 p-3 pr-4 text-[15px] leading-[1.6] text-ink shadow-[0_0_0_3px_#17302a,6px_6px_0_3px_#17302a40] md:gap-4 md:p-4 md:pr-6";
const LETTERS = [
  { from: "Claude Code", says: "ask", name: "text-[#a34a2a]", paper: "bg-paper" },
  { from: "Hermes", says: "answer", name: "text-[#356b08]", paper: "ml-auto flex-row-reverse bg-[#dcf3b8] pr-3 pl-4 md:pr-4 md:pl-6" },
  { from: "Muse", says: "approval", name: "text-[#0b4bb3]", paper: "bg-[#d9e9fb]" },
] as const;

function Inbox({ text }: { text: LandingText["inbox"] }) {
  return (
    <section id="inbox" className="relative isolate">
      <PixelScene name="mail" scale={3} label={text.picture} className="absolute inset-0 -z-10 size-full" />
      <div className={cn(WRAP, "grid items-end gap-10 pt-20 pb-[250px] md:pb-[290px] md:grid-cols-2 md:gap-16 md:pt-[110px]")}>
        <div>
          <Heading lines={text.title} />
          <p className={cn(LEAD, "max-w-[30em]")}>{text.lead}</p>
        </div>
        {/* On a phone the letters are seen where they are read: in the inbox on a screen. */}
        <div className="mx-auto w-full max-w-[302px] max-md:bg-[#0b1f24] max-md:shadow-[0_0_0_4px_#17302a,0_0_0_7px_#fbf5e2,0_0_0_11px_#17302a] md:max-w-none">
          <div className="flex h-11 items-center justify-between border-b-2 border-[#35624f] px-4 md:hidden">
            <span className="font-pixel text-[18px] font-bold">{text.frame}</span>
            <span className="text-[#c5d6cb]">{text.example}</span>
          </div>
          <div className="grid gap-5 max-md:px-4 max-md:py-6 md:gap-6">
            {LETTERS.map(({ from, says, name, paper }) => (
              <div key={from} className={cn(LETTER, paper)}>
                <AgentFace name={from} className="max-md:size-12" />
                <p>
                  <span className={cn("block font-bold", name)}>{from}</span>
                  {text[says]}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function Benchmark({ text }: { text: LandingText["benchmark"] }) {
  return (
    <section id="benchmark" className="relative isolate py-20 md:py-[110px]">
      <Evening name="night" />
      <div className={WRAP}>
        <Heading lines={text.title} />
        <p className={cn(LEAD, "max-w-[40em]")}>{text.lead}</p>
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
    <section id="install" className="relative isolate pt-20 pb-[230px] md:pt-[110px] md:pb-[300px]">
      <Evening />
      <div className={cn(WRAP, "grid gap-10 lg:grid-cols-[5fr_7fr] lg:gap-[72px]")}>
        <div>
          <Heading lines={text.title} />
          <p className={LEAD}>{text.lead}</p>
          <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[15px]">
            <dt className="font-pixel font-bold">{text.plugin}</dt>
            <dd>Claude Code, Codex, Antigravity, Hermes</dd>
            <dt className="font-pixel font-bold">{text.mcp}</dt>
            <dd>{text.mcpAgents}</dd>
          </dl>
          {text.languages ? <p className="mt-6 text-[15px] text-[#c5d6cb]">{text.languages}</p> : null}
        </div>
        <ol className="grid min-w-0 gap-4 md:gap-7">
          <li className={INSTALL_STEP}>
            <Step n={1}>{text.server}</Step>
            <p className="mt-2 mb-2.5 text-[15px] text-[#c5d6cb]">{text.needs}</p>
            <Command label={text.server} text={text.command}>{START_SERVER}</Command>
          </li>
          <li className={INSTALL_STEP}>
            <Step n={2}>{text.connect}</Step>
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

const INSTALL_STEP = "min-w-0 max-md:bg-[#12343a] max-md:p-5 max-md:shadow-[inset_0_0_0_2px_#35624f]";

function Step({ n, children }: { n: number; children: string }) {
  return (
    <h3 className="mb-2.5 flex items-center gap-3 font-pixel text-[24px] leading-7 font-bold">
      <span aria-hidden className="pixel-corners flex size-9 shrink-0 items-center justify-center bg-olive text-[18px] text-ink md:hidden">
        {n}
      </span>
      {children}
    </h3>
  );
}

function End({ text }: { text: LandingText["end"] }) {
  return (
    <section className="relative h-[720px] overflow-hidden text-center md:h-[860px]">
      <PixelScene name="end" scale={5} phoneScale={4} className="absolute inset-0 size-full" />
      <div className={cn(WRAP, "relative pt-20 md:pt-[110px]")}>
        <Heading lines={text.title} className="lg:text-[60px]" />
        <p className="mt-5 mb-7 font-pixel text-[18px] leading-[1.6] md:mt-3.5">{text.lead}</p>
        <div className="flex flex-wrap items-center justify-center gap-3 md:gap-x-6">
          <PixelLink href="/docs/quickstart" className={PHONE_WIDE}>
            {text.start}
          </PixelLink>
          <TextLink href={GITHUB_URL} className={PHONE_PLATE}>{text.github}</TextLink>
        </div>
      </div>
    </section>
  );
}

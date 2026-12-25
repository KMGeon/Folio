import Link from "next/link";

import { landingText, type LandingText } from "@/lib/i18n/landing";
import type { Locale } from "@/lib/i18n/locale";
import { GITHUB_URL } from "@/lib/site/menu";
import { cn } from "@/lib/utils";

import { AgentMarks } from "./agent-marks";
import { BenchmarkBars } from "./benchmark-bars";
import { HeroScene } from "./hero-scene";
import { LandingHeader } from "./landing-header";
import { MemoryPaths } from "./memory-paths";
import { Heading, Lines, PixelLink, TextLink, WRAP } from "./parts";
import { PixelScene } from "./pixel-scene";
import { TreeLibrary } from "./tree-library";

/**
 * The public landing page: evening in front of the library tree (what Folio is), the paths a
 * memory takes and the library cut open (how it works), then daylight for the inbox, the
 * benchmark and the install.
 * Its colours are its own and do not follow the light/dark switch. Uses no server data
 * and calls no `/api/*`.
 */
export function LandingPage({ locale }: { locale: Locale }) {
  const text = landingText(locale);
  return (
    <div data-landing className="bg-forest text-[17px] leading-[1.7] text-paper">
      <LandingHeader locale={locale} text={text.nav} />
      <main>
        <Hero text={text.hero} />
        <MemoryPaths text={text.paths} />
        <TreeLibrary text={text.library} />
        <Inbox text={text.inbox} />
        <Benchmark text={text.benchmark} />
        <Install text={text.install} />
        <End text={text.end} />
      </main>
      <Footer text={text.footer} />
    </div>
  );
}

function Hero({ text }: { text: LandingText["hero"] }) {
  return (
    <HeroScene stored={text.stored} hint={text.hint}>
      <div className={cn(WRAP, "pt-[104px] md:pt-[clamp(100px,14svh,150px)]")}>
        <AgentMarks label={text.agents} />
        <h1 className="mt-5 font-pixel text-[40px] leading-[1.24] font-bold [text-shadow:0_4px_#0b1f24] md:text-[72px]">
          <Lines of={text.title} />
        </h1>
        <p className="mt-5 mb-7 text-[16px] md:max-w-[min(34em,48vw)] md:text-[19px]">{text.lead}</p>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-4">
          <PixelLink href="#install">{text.install}</PixelLink>
          {/* On a plate: in a low window the sun stands right behind it. On phones the tree does, so it is left out. */}
          <span className="bg-[#0f2a30e6] px-4 py-2.5 max-md:hidden">
            <TextLink href="#paths">{text.more}</TextLink>
          </span>
        </div>
      </div>
    </HeroScene>
  );
}

function Inbox({ text }: { text: LandingText["inbox"] }) {
  const letter = "w-fit max-w-[88%] px-4 py-3 text-[16px] leading-[1.55]";
  return (
    <section id="inbox" className="bg-[#8cc4ae] text-ink">
      <div className={cn(WRAP, "grid items-end gap-8 pt-20 pb-12 md:grid-cols-2 md:gap-16 md:pt-[110px]")}>
        <div>
          <Heading lines={text.title} />
          <p className="mt-4 max-w-[30em]">{text.lead}</p>
        </div>
        <div className="grid gap-3.5">
          <p className={cn(letter, "bg-paper")}>
            <span className="block text-sm font-semibold text-[#55695f]">Claude Code</span>
            {text.ask}
          </p>
          <p className={cn(letter, "ml-auto bg-ink text-paper")}>
            <span className="block text-sm font-semibold text-[#a9bfb2]">Hermes</span>
            {text.answer}
          </p>
        </div>
      </div>
      <PixelScene name="mail" scale={3} label={text.picture} className="h-[330px] w-full" />
    </section>
  );
}

function Benchmark({ text }: { text: LandingText["benchmark"] }) {
  return (
    <section id="benchmark" className="bg-paper py-20 text-ink md:py-[110px]">
      <div className={WRAP}>
        <Heading lines={text.title} />
        <p className="mt-4 max-w-[40em]">{text.lead}</p>
        <BenchmarkBars tokens={text.tokens} />
        <p className="mt-8 max-w-[52em] text-[15px] text-[#55695f]">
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
    <section id="install" className="bg-[#efe5c4] py-20 text-ink md:py-[110px]">
      <div className={cn(WRAP, "grid gap-10 lg:grid-cols-[5fr_7fr] lg:gap-[72px]")}>
        <div>
          <Heading lines={text.title} />
          <p className="mt-4">{text.lead}</p>
          <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[16px]">
            <dt className="font-pixel font-bold">{text.plugin}</dt>
            <dd>Claude Code, Antigravity</dd>
            <dt className="font-pixel font-bold">{text.mcp}</dt>
            <dd>{text.mcpAgents}</dd>
          </dl>
          {text.languages ? <p className="mt-6 text-[15px] text-[#55695f]">{text.languages}</p> : null}
        </div>
        <ol className="grid min-w-0 gap-7">
          <li className="min-w-0">
            <h3 className="font-pixel text-[20px] leading-7 font-bold">{text.server}</h3>
            <p className="mt-1 mb-2.5 text-[15px] text-[#55695f]">{text.needs}</p>
            <Command label={text.server}>{START_SERVER}</Command>
          </li>
          <li className="min-w-0">
            <h3 className="mb-2.5 font-pixel text-[20px] leading-7 font-bold">{text.connect}</h3>
            <Command label={text.connect}>{CONNECT_CLAUDE}</Command>
            <p className="mt-3 text-[15px]">
              {text.rest}{" "}
              <Link href="/docs/quickstart" className="pixel-focus border-b border-current">
                {text.restLink}
              </Link>
            </p>
          </li>
        </ol>
      </div>
    </section>
  );
}

/** A command that scrolls sideways when it is too long; focusable, so the arrow keys can scroll it. */
function Command({ label, children }: { label: string; children: string }) {
  return (
    <pre
      tabIndex={0}
      role="region"
      aria-label={label}
      className="pixel-focus overflow-x-auto bg-ink px-5 py-4 font-mono text-sm leading-6 text-[#d8ecc8]"
    >
      {children}
    </pre>
  );
}

function End({ text }: { text: LandingText["end"] }) {
  return (
    <section className="relative h-[640px] overflow-hidden bg-[#f9efca] text-center text-ink md:h-[860px]">
      <PixelScene name="end" scale={5} phoneScale={4} className="absolute inset-0 size-full" />
      <div className={cn(WRAP, "relative pt-[72px] md:pt-[110px]")}>
        <Heading lines={text.title} className="lg:text-[60px]" />
        <p className="mt-3.5 mb-7 text-[18px]">{text.lead}</p>
        <div className="flex flex-wrap items-center justify-center gap-x-6 gap-y-4">
          <PixelLink href="/docs/quickstart" tone="ink">
            {text.start}
          </PixelLink>
          <TextLink href={GITHUB_URL}>{text.github}</TextLink>
        </div>
      </div>
    </section>
  );
}

function Footer({ text }: { text: LandingText["footer"] }) {
  const links = [
    ["/docs", text.docs],
    ["/use-cases", text.useCases],
    ["/docs/security", text.security],
    ["/status", text.status],
    [GITHUB_URL, "GitHub"],
  ];
  return (
    <footer className="bg-[#173a2a] py-10 text-[15px]">
      <div className={cn(WRAP, "flex flex-wrap gap-x-7 gap-y-3")}>
        <p className="mr-auto">{text.license}</p>
        <nav aria-label={text.label}>
          <ul className="flex flex-wrap gap-x-7 gap-y-2">
            {links.map(([href, label]) => (
              <li key={href}>
                <Link href={href} className="pixel-focus hover:underline hover:underline-offset-4">
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </footer>
  );
}

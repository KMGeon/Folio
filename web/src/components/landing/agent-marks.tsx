import { AGENTS, type AgentId } from "./agents";
import { PixelScene } from "./pixel-scene";

const THREAD = <span className="pixel-thread w-[18px] md:w-[52px]" />;

function Mark({ of }: { of: AgentId }) {
  const { name, Mark: Logo } = AGENTS[of];
  return (
    <span title={name}>
      <Logo className="size-6 md:size-[30px]" />
    </span>
  );
}

/** The agents Folio works with, all threaded to one squirrel. */
export function AgentMarks({ label }: { label: string }) {
  return (
    <div role="img" aria-label={label} className="flex w-fit items-center gap-[7px] md:gap-3">
      <Mark of="codex" />
      {THREAD}
      <Mark of="claude" />
      {THREAD}
      <PixelScene name="keeper" scale={2} className="-mt-3.5 h-[44px] w-[68px]" />
      {THREAD}
      <Mark of="antigravity" />
      {THREAD}
      <Mark of="mcp" />
    </div>
  );
}
